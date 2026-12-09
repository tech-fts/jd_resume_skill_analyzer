"""Extract embedded text from local PDF and DOCX documents, without OCR or NLP."""

from pathlib import Path

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph
from pypdf import PdfReader


class FileExtractionError(ValueError):
    """A supported document could not be read."""


class UnsupportedFileTypeError(ValueError):
    """The document's extension is not supported."""


def extract_text(file_path: str | Path) -> str:
    """Read PDF pages or DOCX body paragraphs and tables in document order.

    Extensions are case insensitive. Blank documents and image-only PDFs
    return an empty string; OCR, headers, footers, and text boxes are outside
    this extractor's scope. PDF text follows the order supplied by pypdf,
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
            return _extract_pdf(path)
        return _extract_docx(path)
    except FileExtractionError:
        raise
    except Exception as exc:
        # The libraries expose several parse/ZIP/XML exception types. Present
        # one stable boundary while preserving the original cause for debugging.
        raise FileExtractionError(f"Could not extract text from {path.name}") from exc


def _extract_pdf(path: Path) -> str:
    with path.open("rb") as stream:
        reader = PdfReader(stream)
        if reader.is_encrypted:
            raise FileExtractionError("Encrypted PDFs are not supported")
        return "\n\n".join(
            text for page in reader.pages if (text := (page.extract_text() or "").strip())
        )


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
