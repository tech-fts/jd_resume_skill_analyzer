"""Integration tests using real documents generated in temporary directories."""

import pytest
from docx import Document
from pypdf import PdfWriter
from reportlab.pdfgen import canvas

from app.services.file_extractor import (
    FileExtractionError,
    UnsupportedFileTypeError,
    extract_text,
)


def test_pdf_extracts_text_from_every_page_in_order(tmp_path):
    path = tmp_path / "resume.PDF"
    pdf = canvas.Canvas(str(path))
    pdf.drawString(72, 720, "Candidate: Alice Smith")
    pdf.showPage()
    pdf.drawString(72, 720, "Skills: Python, SQL")
    pdf.save()

    text = extract_text(str(path))

    assert "Candidate: Alice Smith" in text
    assert "Skills: Python, SQL" in text
    assert text.index("Alice Smith") < text.index("Python")


def test_docx_preserves_unicode_paragraph_and_table_order(tmp_path):
    path = tmp_path / "resume.DOCX"
    document = Document()
    document.add_paragraph("Zoë — résumé")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Skill"
    table.cell(0, 1).text = "Experience"
    table.cell(1, 0).text = "Python"
    table.cell(1, 1).text = "3 years"
    document.add_paragraph("Education: Computer Science")
    document.save(path)

    assert extract_text(path) == (
        "Zoë — résumé\nSkill\tExperience\nPython\t3 years\n"
        "Education: Computer Science"
    )


def test_docx_merged_cell_is_not_duplicated(tmp_path):
    path = tmp_path / "merged.docx"
    document = Document()
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).merge(table.cell(0, 1)).text = "Python"
    document.save(path)

    assert extract_text(path) == "Python"


def test_docx_nested_table(tmp_path):
    path = tmp_path / "nested.docx"
    document = Document()
    cell = document.add_table(rows=1, cols=1).cell(0, 0)
    cell.text = "Skills"
    cell.add_table(rows=1, cols=1).cell(0, 0).text = "SQL"
    document.save(path)

    assert extract_text(path) == "Skills\nSQL"


@pytest.mark.parametrize("suffix", [".pdf", ".docx"])
def test_empty_document_returns_empty_text(tmp_path, suffix):
    path = tmp_path / f"empty{suffix}"
    if suffix == ".pdf":
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer.write(path)
    else:
        Document().save(path)

    assert extract_text(path) == ""


def test_image_only_pdf_returns_empty_text(tmp_path):
    from PIL import Image
    from reportlab.lib.utils import ImageReader

    path = tmp_path / "scan.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.drawImage(ImageReader(Image.new("RGB", (40, 40), "black")), 72, 720)
    pdf.save()

    assert extract_text(path) == ""


def test_encrypted_pdf_has_clear_error(tmp_path):
    path = tmp_path / "protected.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.encrypt("secret")
    writer.write(path)

    with pytest.raises(FileExtractionError, match="Encrypted"):
        extract_text(path)


@pytest.mark.parametrize("suffix", [".pdf", ".docx"])
@pytest.mark.parametrize("content", [b"", b"This is not a valid document"])
def test_invalid_documents_raise_extraction_error(tmp_path, suffix, content):
    path = tmp_path / f"broken{suffix}"
    path.write_bytes(content)

    with pytest.raises(FileExtractionError) as error:
        extract_text(path)
    assert error.value.__cause__ is not None


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        extract_text(tmp_path / "missing.pdf")


def test_directory(tmp_path):
    with pytest.raises(IsADirectoryError):
        extract_text(tmp_path)


@pytest.mark.parametrize("name", ["resume.txt", "resume.doc", "resume"])
def test_unsupported_file_type(tmp_path, name):
    path = tmp_path / name
    path.write_text("Python")

    with pytest.raises(UnsupportedFileTypeError, match="expected .pdf or .docx"):
        extract_text(path)
