"""Extract PDF/DOCX text, with optional OCR for PDF pages without text."""

from pathlib import Path
from typing import Protocol

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader


class FileExtractionError(ValueError):
    """A supported document could not be read."""


class UnsupportedFileTypeError(ValueError):
    """The document's extension is not supported."""


class PageOCR(Protocol):
    max_pages: int

    def extract_page(self, path: Path, page_index: int) -> str: ...


def extract_text(file_path: str | Path, *, ocr: PageOCR | None = None) -> str:
    """Read PDF pages or DOCX body paragraphs and tables in document order.

    Extensions are case insensitive. Blank documents and image-only PDFs
    return an empty string unless an OCR service supplies text. DOCX headers,
    footers, and text boxes are outside scope. PDF text follows pypdf's order,
    which may differ from visual reading order for complex layouts.

    Raises FileNotFoundError for missing paths, IsADirectoryError for
    directories, UnsupportedFileTypeError for other extensions, and
    FileExtractionError for unreadable or encrypted documents.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Document does not exist: {path}")
    if not path.is_file():
        raise IsADirectoryError(f"Expected a document file: {path}")

    extension = path.suffix.lower()
    if extension not in {".pdf", ".docx"}:
        raise UnsupportedFileTypeError(
            f"Unsupported file type '{extension or '(none)'}'; expected .pdf or .docx"
        )

    try:
        if extension == ".pdf":
            return _extract_pdf(path, ocr=ocr)
        return _extract_docx(path)
    except FileExtractionError:
        raise
    except Exception as exc:
        # The libraries expose several parse/ZIP/XML exception types. Present
        # one stable boundary while preserving the original cause for debugging.
        raise FileExtractionError(f"Could not extract text from {path.name}") from exc


def _extract_pdf(path: Path, *, ocr: PageOCR | None = None) -> str:
    with path.open("rb") as stream:
        reader = PdfReader(stream)
        if reader.is_encrypted:
            raise FileExtractionError("Encrypted PDFs are not supported")
        if len(reader.pages) > (ocr.max_pages if ocr else 100):
            raise FileExtractionError("PDF exceeds the page limit (30 with OCR, 100 without OCR).")
        pages = []
        for index, page in enumerate(reader.pages):
            text = (page.extract_text() or "").strip()
            if not text and ocr is not None:
                try:
                    text = ocr.extract_page(path, index)
                except (ValueError, RuntimeError) as exc:
                    raise FileExtractionError(str(exc)) from exc
            if text:
                pages.append(text)
        return "\n\n".join(pages)


def _extract_docx(path: Path) -> str:
    document = Document(path)

    def body_text(container):
        for block in container.iter_inner_content():
            if isinstance(block, Paragraph):
                if text := block.text.strip():
                    yield text
            elif isinstance(block, Table):
                for row in block.rows:
                    cells = []
                    seen = set()
                    for cell in row.cells:
                        # Merged cells can appear repeatedly within a row.
                        if cell._tc not in seen:
                            seen.add(cell._tc)
                            cells.append("\n".join(body_text(cell)))
                    if any(cells):
                        yield "\t".join(cells)

    return "\n".join(body_text(document))
