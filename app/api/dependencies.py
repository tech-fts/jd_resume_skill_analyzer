"""Shared request helpers; parsing and storage stay outside route bodies."""

from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import HTTPException, Request, UploadFile
from starlette.concurrency import run_in_threadpool

from app.schemas.api import SavedAnalysis, SavedRecord
from app.services.file_extractor import extract_text
from app.services.ocr_extractor import PDFOCR


def database_session(request: Request):
    with request.app.state.sessions() as session:
        yield session


def record_output(record):
    fields = {"id": record.id, "created_at": record.created_at, "data": record.data}
    if hasattr(record, "resume_id"):
        return SavedAnalysis(**fields, resume_id=record.resume_id, job_id=record.job_id)
    return SavedRecord(**fields)


def check_text(request: Request, text: str) -> str:
    if len(text) > request.app.state.settings.max_text_chars:
        raise HTTPException(413, "Document text is too long.")
    if not text.strip():
        raise HTTPException(422, "Document has no readable text. Enable OCR for scanned PDFs.")
    return text


async def upload_text(request: Request, file: UploadFile) -> str:
    try:
        suffix = Path(file.filename or "").suffix.casefold()
        if suffix not in {".pdf", ".docx", ".txt"}:
            raise HTTPException(415, "Use a PDF, DOCX, or UTF-8 TXT file.")
        with TemporaryDirectory(prefix="resume-upload-") as directory:
            path = Path(directory) / ("document" + suffix)
            size = 0
            with path.open("wb") as stream:
                while chunk := await file.read(64 * 1024):
                    size += len(chunk)
                    if size > request.app.state.settings.max_upload_bytes:
                        raise HTTPException(413, "File is too large.")
                    stream.write(chunk)
            def read():
                if suffix == ".txt":
                    return path.read_text(encoding="utf-8")
                ocr = PDFOCR() if request.app.state.settings.ocr_enabled else None
                return extract_text(path, ocr=ocr)
            return check_text(request, await run_in_threadpool(read))
    finally:
        await file.close()
