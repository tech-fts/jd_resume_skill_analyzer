"""Optional local OCR for PDF pages without embedded text."""

import shutil
from pathlib import Path


class PDFOCR:
    max_pages = 30

    def extract_page(self, path: Path, page_index: int) -> str:
        if not shutil.which("tesseract"):
            raise ValueError("OCR needs Tesseract. Install tesseract-ocr or disable OCR.")
        import pypdfium2 as pdfium
        import pytesseract

        with pdfium.PdfDocument(str(path)) as document:
            page = document[page_index]
            try:
                width, height = page.get_size()
                if width * height * 4 > 24_000_000:
                    raise ValueError("PDF page is too large for OCR.")
                bitmap = page.render(scale=2)
                try:
                    image = bitmap.to_pil()
                    try:
                        return pytesseract.image_to_string(image, lang="eng", timeout=30).strip()
                    finally:
                        image.close()
                finally:
                    bitmap.close()
            finally:
                page.close()
