"""Build real PDF/DOCX test files in memory (no fixtures on disk, no network)."""

import io
import zipfile

from docx import Document
from pypdf import PdfWriter

SAMPLE_RESUME_LINES = [
    "Juan Dela Cruz",
    "juan.delacruz@example.com | +63 917 123 4567 | linkedin.com/in/juandc",
    "SUMMARY",
    "Backend developer with 4 years of experience building Python APIs.",
    "EXPERIENCE",
    "Backend Developer | Acme Logistics | Mar 2021 - Present",
    "Built REST APIs with FastAPI and PostgreSQL; deployed with Docker.",
    "Junior Developer | Beta Corp | Jun 2019 - Feb 2021",
    "EDUCATION",
    "Bachelor of Science in Computer Science",
    "University of the Philippines, 2015 - 2019",
    "SKILLS",
    "Python, SQL, Docker, React, Git",
]
SECRET_MARKERS = ["Juan Dela Cruz", "juan.delacruz@example.com", "917 123 4567", "Acme Logistics"]

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(pages: list[list[str]]) -> bytes:
    """A minimal, valid PDF with real text objects (extractable by pypdf). Empty page = no text."""
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    kids, next_id = [], 4
    for lines in pages:
        page_id, content_id = next_id, next_id + 1
        next_id += 2
        ops = " ".join(f"({_pdf_escape(line)}) Tj T*" for line in lines)
        stream = f"BT /F1 11 Tf 50 750 Td 14 TL {ops} ET".encode("latin-1")
        objects[content_id] = (
            f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream"
        )
        objects[page_id] = (
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode()
        kids.append(page_id)
    refs = " ".join(f"{k} 0 R" for k in kids)
    objects[2] = f"<< /Type /Pages /Kids [{refs}] /Count {len(kids)} >>".encode()

    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode() + objects[number] + b"\nendobj\n"
    xref_at = len(out)
    size = max(objects) + 1
    out += f"xref\n0 {size}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{offsets[i]:010d} 00000 n \n".encode() for i in range(1, size))
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode()
    return bytes(out)


def sample_pdf() -> bytes:
    return make_pdf([SAMPLE_RESUME_LINES])


def blank_pdf(pages: int = 1) -> bytes:
    return make_pdf([[] for _ in range(pages)])


def encrypted_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(612, 792)
    writer.encrypt("secret-password", algorithm="RC4-128")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


def make_docx(paragraphs: list[str], table: list[list[str]] | None = None) -> bytes:
    document = Document()
    for text in paragraphs:
        document.add_paragraph(text)
    if table:
        grid = document.add_table(rows=len(table), cols=len(table[0]))
        for r, row in enumerate(table):
            for c, value in enumerate(row):
                grid.cell(r, c).text = value
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def sample_docx() -> bytes:
    return make_docx(SAMPLE_RESUME_LINES[:-1], table=[["Skills", "Python, SQL, Docker, React"]])


def _add_zip_entries(base: bytes, entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO(base)
    with zipfile.ZipFile(buffer, "a", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def macro_docx() -> bytes:
    return _add_zip_entries(sample_docx(), {"word/vbaProject.bin": b"\x00" * 64})


def zip_bomb_docx() -> bytes:
    """A 'docx' whose single entry decompresses ~1000x: rejected before parsing."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", b"0" * (8 * 1024 * 1024))
    return buffer.getvalue()


def plain_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("notes.txt", "not a word document")
    return buffer.getvalue()
