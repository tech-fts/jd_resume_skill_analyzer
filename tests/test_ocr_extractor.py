from unittest.mock import Mock

import pytest
from pypdf import PdfWriter

from app.services.file_extractor import FileExtractionError, extract_text
from app.services.ocr_extractor import PDFOCR


def test_ocr_runs_only_on_pages_without_text(tmp_path):
    from reportlab.pdfgen import canvas

    path = tmp_path / "mixed.pdf"
    pdf = canvas.Canvas(str(path))
    pdf.drawString(50, 700, "Name: Jane Doe")
    pdf.showPage()
    pdf.showPage()
    pdf.save()
    ocr = Mock(max_pages=30)
    ocr.extract_page.return_value = "Skills: Python"
    text = extract_text(path, ocr=ocr)
    assert text == "Name: Jane Doe\n\nSkills: Python"
    ocr.extract_page.assert_called_once_with(path, 1)


def test_ocr_missing_engine_has_clear_error(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.ocr_extractor.shutil.which", lambda _: None)
    path = tmp_path / "scan.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=600, height=800)
    writer.write(path)
    with pytest.raises(FileExtractionError, match="Tesseract"):
        extract_text(path, ocr=PDFOCR())
    assert extract_text(path) == ""


def test_ocr_page_limit(tmp_path):
    path = tmp_path / "too-many.pdf"
    writer = PdfWriter()
    for _ in range(31):
        writer.add_blank_page(width=100, height=100)
    writer.write(path)
    with pytest.raises(FileExtractionError, match="page limit"):
        extract_text(path, ocr=PDFOCR())


def test_pdfium_renders_a_page_for_the_ocr_engine(tmp_path, monkeypatch):
    path = tmp_path / "scan.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=600, height=800)
    writer.write(path)
    monkeypatch.setattr("app.services.ocr_extractor.shutil.which", lambda _: "/test/tesseract")
    captured = []

    def read_image(image, *, lang, timeout):
        captured.append((image.size, lang, timeout))
        return "Name: Jane Doe\n"

    monkeypatch.setattr("pytesseract.image_to_string", read_image)
    assert extract_text(path, ocr=PDFOCR()) == "Name: Jane Doe"
    assert captured == [((1200, 1600), "eng", 30)]
