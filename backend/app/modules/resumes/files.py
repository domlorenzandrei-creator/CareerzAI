"""Upload validation and text extraction for PDF and DOCX (local only, no OCR, no network).

Validation layers, in order (each failure is a clear API error with a fixed message; file
content and filenames are never echoed back or logged):
  1. size (empty / too large)          → 422 empty_file / 413 file_too_large
  2. extension allow-list (.pdf .docx) → 415 unsupported_file_type
  3. declared MIME type must match     → 415 mime_type_mismatch
  4. content signature must match      → 422 invalid_file_content (e.g. a renamed .exe)
  5. structural parse + safety limits  → 422 malformed_file / encrypted_pdf / too_many_pages /
                                          macro_enabled_document / (zip bomb) malformed_file
"""

import hashlib
import io
import logging
import re
import unicodedata
import zipfile
from dataclasses import dataclass

from app.core.exceptions import (
    PayloadTooLargeError,
    UnprocessableError,
    UnsupportedMediaTypeError,
)
from app.modules.resumes.models import ExtractionStatus, ResumeFormat

logger = logging.getLogger(__name__)
# Third-party parser warnings can quote document internals; keep them out of our logs.
logging.getLogger("pypdf").setLevel(logging.ERROR)

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
_FORMATS = {
    "pdf": (ResumeFormat.PDF, PDF_MIME),
    "docx": (ResumeFormat.DOCX, DOCX_MIME),
}

MAX_TEXT_CHARS = 100_000
# DOCX is a ZIP: bound what we are willing to decompress (zip-bomb protection).
DOCX_MAX_ENTRIES = 1_000
DOCX_MAX_UNCOMPRESSED_BYTES = 50 * 1024 * 1024
DOCX_MAX_RATIO = 200


@dataclass(frozen=True)
class ValidatedFile:
    file_format: ResumeFormat
    content_type: str
    data: bytes
    display_name: str
    sha256: str
    page_count: int | None


@dataclass(frozen=True)
class ExtractedText:
    status: ExtractionStatus
    text: str
    error_code: str | None = None


def _malformed() -> UnprocessableError:
    return UnprocessableError(
        "The file could not be read. Please upload a valid, unprotected PDF or DOCX file.",
        code="malformed_file",
    )


def sanitize_filename(name: str | None, fallback_ext: str) -> str:
    """Display-only name: basename, printable characters, bounded length. Never a path."""
    base = re.split(r"[\\/]", name or "")[-1]
    base = "".join(ch for ch in base if unicodedata.category(ch)[0] not in ("C",)).strip()
    base = base[:120].strip(". ")
    return base or f"resume.{fallback_ext}"


def _extension(filename: str | None) -> str:
    match = re.search(r"\.([A-Za-z0-9]{1,10})$", (filename or "").strip())
    return match.group(1).lower() if match else ""


def _base_mime(content_type: str | None) -> str:
    return (content_type or "").split(";")[0].strip().lower()


def validate_upload(
    filename: str | None, content_type: str | None, data: bytes, *, max_bytes: int, max_pages: int
) -> ValidatedFile:
    if not data:
        raise UnprocessableError("The uploaded file is empty.", code="empty_file")
    if len(data) > max_bytes:
        raise PayloadTooLargeError(
            f"The file is larger than the {max_bytes // (1024 * 1024)} MB limit."
        )
    ext = _extension(filename)
    if ext not in _FORMATS:
        raise UnsupportedMediaTypeError("Only PDF (.pdf) and Word (.docx) files are supported.")
    file_format, expected_mime = _FORMATS[ext]
    if _base_mime(content_type) != expected_mime:
        raise UnsupportedMediaTypeError(
            f"The file's declared type doesn't match a .{ext} file (expected {expected_mime}).",
            code="mime_type_mismatch",
        )
    if file_format is ResumeFormat.PDF:
        page_count = _check_pdf(data, max_pages)
    else:
        _check_docx(data)
        page_count = None
    return ValidatedFile(
        file_format=file_format,
        content_type=expected_mime,
        data=data,
        display_name=sanitize_filename(filename, ext),
        sha256=hashlib.sha256(data).hexdigest(),
        page_count=page_count,
    )


# --- PDF -------------------------------------------------------------------------------------


def _open_pdf(data: bytes):
    from pypdf import PdfReader

    return PdfReader(io.BytesIO(data), strict=False)


def _check_pdf(data: bytes, max_pages: int) -> int:
    if b"%PDF-" not in data[:1024]:
        raise UnprocessableError(
            "The file content is not a PDF document.", code="invalid_file_content"
        )
    try:
        reader = _open_pdf(data)
        if reader.is_encrypted and not _try_empty_password(reader):
            raise UnprocessableError(
                "Password-protected PDFs aren't supported. Please upload an unprotected copy.",
                code="encrypted_pdf",
            )
        pages = len(reader.pages)
    except UnprocessableError:
        raise
    except Exception as exc:  # pypdf raises many types on malformed input
        logger.info("PDF rejected as malformed (%s)", type(exc).__name__)
        raise _malformed() from None
    if pages == 0:
        raise _malformed()
    if pages > max_pages:
        raise UnprocessableError(
            f"Resumes may have at most {max_pages} pages.", code="too_many_pages"
        )
    return pages


def _try_empty_password(reader) -> bool:
    """Some PDFs are 'encrypted' only to set permissions and open with an empty password."""
    try:
        return bool(reader.decrypt(""))
    except Exception:  # e.g. AES without the optional crypto backend
        return False


def _extract_pdf(data: bytes) -> str:
    reader = _open_pdf(data)
    if reader.is_encrypted:
        _try_empty_password(reader)
    parts = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception as exc:  # one bad page shouldn't lose the rest
            logger.info("Skipped an unreadable PDF page (%s)", type(exc).__name__)
    return "\n".join(parts)


# --- DOCX ------------------------------------------------------------------------------------


def _check_docx(data: bytes) -> None:
    if not data.startswith(b"PK\x03\x04"):
        raise UnprocessableError(
            "The file content is not a Word (.docx) document.", code="invalid_file_content"
        )
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            infos = archive.infolist()
            names = {info.filename for info in infos}
    except zipfile.BadZipFile:
        raise _malformed() from None
    if "[Content_Types].xml" not in names or "word/document.xml" not in names:
        raise UnprocessableError(
            "The file content is not a Word (.docx) document.", code="invalid_file_content"
        )
    if any(name.lower().endswith("vbaproject.bin") for name in names):
        raise UnprocessableError(
            "Macro-enabled documents aren't accepted. Please save as a plain .docx.",
            code="macro_enabled_document",
        )
    total = sum(info.file_size for info in infos)
    ratio_ok = all(
        info.compress_size == 0 or info.file_size / info.compress_size <= DOCX_MAX_RATIO
        for info in infos
    )
    if len(infos) > DOCX_MAX_ENTRIES or total > DOCX_MAX_UNCOMPRESSED_BYTES or not ratio_ok:
        logger.info("DOCX rejected by archive safety limits")
        raise _malformed()


def _extract_docx(data: bytes) -> str:
    from docx import Document  # python-docx parses XML with resolve_entities=False (no XXE)

    document = Document(io.BytesIO(data))
    lines = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            cells = []
            for cell in row.cells:
                if cell.text not in cells:  # merged cells repeat their text
                    cells.append(cell.text)
            lines.append(" | ".join(cells))
    return "\n".join(lines)


# --- extraction ------------------------------------------------------------------------------


def _normalise(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.replace("\r", "\n").split("\n")]
    cleaned = "\n".join(line for line in lines if line)
    return cleaned[:MAX_TEXT_CHARS]


def extract_text(file: ValidatedFile) -> ExtractedText:
    """Never raises for content problems: failures become a status + error code."""
    try:
        raw = (
            _extract_pdf(file.data)
            if file.file_format is ResumeFormat.PDF
            else _extract_docx(file.data)
        )
    except Exception as exc:
        logger.info("Resume text extraction failed (%s)", type(exc).__name__)
        return ExtractedText(ExtractionStatus.FAILED, "", "extraction_failed")
    text = _normalise(raw)
    if not text:
        return ExtractedText(ExtractionStatus.NO_TEXT, "", "no_text_layer")
    return ExtractedText(ExtractionStatus.SUCCEEDED, text)
