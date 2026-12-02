"""Upload validation, extraction and storage safety (no database)."""

import pytest

from app.core.exceptions import (
    PayloadTooLargeError,
    UnprocessableError,
    UnsupportedMediaTypeError,
)
from app.modules.resumes.files import extract_text, sanitize_filename, validate_upload
from app.modules.resumes.models import ExtractionStatus, ResumeFormat
from app.modules.resumes.storage import InvalidStorageKeyError, LocalResumeStorage
from tests.resume_files import (
    DOCX_MIME,
    PDF_MIME,
    blank_pdf,
    encrypted_pdf,
    macro_docx,
    plain_zip,
    sample_docx,
    sample_pdf,
    zip_bomb_docx,
)

LIMIT = 5 * 1024 * 1024


def validate(name, mime, data, max_pages=30):
    return validate_upload(name, mime, data, max_bytes=LIMIT, max_pages=max_pages)


def test_valid_pdf_and_docx() -> None:
    pdf = validate("CV.PDF", PDF_MIME, sample_pdf())
    assert (pdf.file_format, pdf.page_count, pdf.content_type) == (ResumeFormat.PDF, 1, PDF_MIME)
    docx = validate("cv.docx", f"{DOCX_MIME}; charset=binary", sample_docx())
    assert docx.file_format is ResumeFormat.DOCX
    assert len(pdf.sha256) == 64


@pytest.mark.parametrize("make", [sample_pdf, sample_docx])
def test_text_extraction(make) -> None:
    name, mime = ("a.pdf", PDF_MIME) if make is sample_pdf else ("a.docx", DOCX_MIME)
    result = extract_text(validate(name, mime, make()))
    assert result.status is ExtractionStatus.SUCCEEDED
    assert "Juan Dela Cruz" in result.text and "Bachelor of Science" in result.text


def test_docx_tables_are_extracted() -> None:
    text = extract_text(validate("a.docx", DOCX_MIME, sample_docx())).text
    assert "Skills | Python, SQL, Docker, React" in text


def test_scanned_pdf_without_text_is_accepted_with_no_text_status() -> None:
    result = extract_text(validate("scan.pdf", PDF_MIME, blank_pdf()))
    assert (result.status, result.error_code, result.text) == (
        ExtractionStatus.NO_TEXT,
        "no_text_layer",
        "",
    )


UPE, UMT, BIG = UnprocessableError, UnsupportedMediaTypeError, PayloadTooLargeError
OCTET, WORD97 = "application/octet-stream", "application/msword"


@pytest.mark.parametrize(
    ("name", "mime", "data", "error", "code"),
    [
        ("cv.pdf", PDF_MIME, b"", UPE, "empty_file"),
        ("cv.pdf", PDF_MIME, b"%PDF-" + b"0" * LIMIT, BIG, "file_too_large"),
        ("cv.doc", WORD97, b"\xd0\xcf\x11\xe0", UMT, "unsupported_file_type"),
        ("cv.txt", "text/plain", b"hello", UMT, "unsupported_file_type"),
        ("cv", PDF_MIME, sample_pdf(), UMT, "unsupported_file_type"),
        (None, PDF_MIME, sample_pdf(), UMT, "unsupported_file_type"),
        ("cv.pdf.exe", PDF_MIME, sample_pdf(), UMT, "unsupported_file_type"),
        ("cv.pdf", "text/html", sample_pdf(), UMT, "mime_type_mismatch"),
        ("cv.pdf", OCTET, sample_pdf(), UMT, "mime_type_mismatch"),
        ("cv.docx", PDF_MIME, sample_docx(), UMT, "mime_type_mismatch"),
        ("cv.pdf", PDF_MIME, b"MZ\x90\x00 this is an exe", UPE, "invalid_file_content"),
        ("cv.pdf", PDF_MIME, sample_docx(), UPE, "invalid_file_content"),
        ("cv.docx", DOCX_MIME, sample_pdf(), UPE, "invalid_file_content"),
        ("cv.docx", DOCX_MIME, plain_zip(), UPE, "invalid_file_content"),
        ("cv.pdf", PDF_MIME, b"%PDF-1.4\n garbage without objects", UPE, "malformed_file"),
        ("cv.docx", DOCX_MIME, b"PK\x03\x04 not really a zip", UPE, "malformed_file"),
        ("cv.pdf", PDF_MIME, encrypted_pdf(), UPE, "encrypted_pdf"),
        ("cv.docx", DOCX_MIME, macro_docx(), UPE, "macro_enabled_document"),
        ("cv.docx", DOCX_MIME, zip_bomb_docx(), UPE, "malformed_file"),
    ],
)
def test_rejections(name, mime, data, error, code) -> None:
    with pytest.raises(error) as exc_info:
        validate(name, mime, data)
    assert exc_info.value.code == code


def test_too_many_pages() -> None:
    with pytest.raises(UnprocessableError) as exc_info:
        validate("long.pdf", PDF_MIME, blank_pdf(pages=4), max_pages=3)
    assert exc_info.value.code == "too_many_pages"


def test_error_messages_never_echo_filename_or_content() -> None:
    secret_name = "Juan Dela Cruz - private.pdf"
    with pytest.raises(UnsupportedMediaTypeError) as exc_info:
        validate(secret_name, "text/html", sample_pdf())
    assert "Juan" not in exc_info.value.detail
    with pytest.raises(UnprocessableError) as exc_info:
        validate("x.pdf", PDF_MIME, b"%PDF-1.4 SECRET-CONTENT-123")
    assert "SECRET" not in exc_info.value.detail


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd.pdf", "passwd.pdf"),
        ("C:\\Users\\me\\cv.docx", "cv.docx"),
        ("na\x00me\u202e.pdf", "name.pdf"),  # control and bidi-override characters removed
        ("", "resume.pdf"),
        ("x" * 300 + ".pdf", "x" * 120),
    ],
)
def test_display_filenames_are_sanitised(raw, expected) -> None:
    assert sanitize_filename(raw, "pdf") == expected


# --- storage ---------------------------------------------------------------------------------


def test_storage_uses_generated_names_and_rejects_traversal(tmp_path) -> None:
    storage = LocalResumeStorage(tmp_path / "store")
    key = storage.save(b"%PDF-data", "pdf")
    assert len(key) == 36 and key.endswith(".pdf")
    assert storage.read(key) == b"%PDF-data"
    assert storage.list_keys() == [key]
    assert not list((tmp_path / "store").glob(".upload-*"))  # no temp files left behind
    for bad in ("../secret.pdf", "..\\x.pdf", "/etc/passwd", "a" * 32 + ".exe", "notakey"):
        with pytest.raises(InvalidStorageKeyError):
            storage.read(bad)
    with pytest.raises(InvalidStorageKeyError):
        storage.save(b"x", "exe")
    storage.delete(key)
    storage.delete(key)  # idempotent
    assert storage.list_keys() == []


def test_orphan_listing_respects_age(tmp_path) -> None:
    storage = LocalResumeStorage(tmp_path)
    storage.save(b"%PDF-", "pdf")
    assert storage.list_keys(older_than_seconds=3600) == []  # too new to sweep
