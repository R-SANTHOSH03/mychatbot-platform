"""File validation and text extraction for PDF, DOCX and TXT."""

import io
import zipfile
from dataclasses import dataclass

from app.core.config import settings

ALLOWED_EXTENSIONS = {"pdf": "pdf", "docx": "docx", "txt": "txt", "md": "txt"}
MAX_DOCX_UNCOMPRESSED = 200 * 1024 * 1024  # zip-bomb protection
UTF16_BOMS = (b"\xff\xfe", b"\xfe\xff")


class ProcessingError(Exception):
    """A user-facing error: the message is shown in the dashboard."""


@dataclass
class Section:
    text: str
    page_number: int | None = None


def detect_file_type(filename: str, data: bytes) -> tuple[str, str]:
    """Validates extension + real file content. Returns (file_type, extension)."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ProcessingError("Unsupported file type. Upload PDF, DOCX or TXT files.")
    if not data:
        raise ProcessingError("The file is empty.")

    file_type = ALLOWED_EXTENSIONS[ext]
    if file_type == "pdf" and not data[:1024].lstrip().startswith(b"%PDF-"):
        raise ProcessingError("This file is not a valid PDF.")
    if file_type == "docx":
        if not data.startswith(b"PK\x03\x04"):
            raise ProcessingError("This file is not a valid DOCX document.")
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as zf:
                if "word/document.xml" not in zf.namelist():
                    raise ProcessingError("This file is not a valid DOCX document.")
                if sum(i.file_size for i in zf.infolist()) > MAX_DOCX_UNCOMPRESSED:
                    raise ProcessingError("This DOCX file is too large when uncompressed.")
        except zipfile.BadZipFile:
            raise ProcessingError("This file is not a valid DOCX document.")
    if file_type == "txt" and b"\x00" in data[:8192] and not data.startswith(UTF16_BOMS):
        raise ProcessingError("This does not look like a plain text file.")
    return file_type, ext


def extract_sections(file_type: str, data: bytes) -> tuple[list[Section], int | None]:
    """Returns (sections, page_count). PDF sections keep their page number for citations."""
    if file_type == "pdf":
        return _extract_pdf(data)
    if file_type == "docx":
        return _extract_docx(data), None
    if file_type in ("txt", "text"):
        return [Section(_decode_text(data))], None
    raise ProcessingError(f"Unsupported file type: {file_type}")


def _extract_pdf(data: bytes) -> tuple[list[Section], int]:
    from pypdf import PdfReader

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                if not reader.decrypt(""):
                    raise ProcessingError("Password-protected PDFs are not supported.")
            except ProcessingError:
                raise
            except Exception:
                raise ProcessingError("Password-protected PDFs are not supported.")
        page_count = len(reader.pages)
    except ProcessingError:
        raise
    except Exception:
        raise ProcessingError("Could not open this PDF. It may be damaged.")

    if page_count > settings.MAX_PDF_PAGES:
        raise ProcessingError(f"PDF has {page_count} pages; the limit is {settings.MAX_PDF_PAGES}.")

    sections = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        if text.strip():
            sections.append(Section(text, i))
    if not sections:
        raise ProcessingError(
            "No text found in this PDF. Scanned/image-only PDFs are not supported yet (OCR is a later feature)."
        )
    return sections, page_count


def _extract_docx(data: bytes) -> list[Section]:
    import docx

    try:
        document = docx.Document(io.BytesIO(data))
    except Exception:
        raise ProcessingError("Could not open this DOCX file. It may be damaged.")

    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            cells = []
            for cell in row.cells:
                value = cell.text.strip()
                if value and (not cells or cells[-1] != value):  # merged cells repeat text
                    cells.append(value)
            if cells:
                parts.append(" | ".join(cells))
    return [Section("\n".join(parts))]


def _decode_text(data: bytes) -> str:
    if data.startswith(UTF16_BOMS):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")
