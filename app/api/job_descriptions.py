"""Parse and store job descriptions using the same vocabulary as resumes."""

from fastapi import APIRouter, Depends, Request, UploadFile
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import check_text, database_session, record_output, upload_text
from app.api.records import add_record_routes
from app.core.security import require_owner
from app.repositories.job_repository import JobRepository
from app.schemas.api import SavedRecord, TextInput


router = APIRouter(prefix="/jobs", tags=["Jobs"])


def save_job(request, session, owner, text):
    job = request.app.state.job_parser.parse(check_text(request, text))
    return record_output(JobRepository(session, owner).create(job.model_dump(mode="json")))


@router.post("", response_model=SavedRecord, status_code=201)
def create_job(body: TextInput, request: Request, owner: str = Depends(require_owner),
               session: Session = Depends(database_session)):
    return save_job(request, session, owner, body.text)


@router.post("/upload", response_model=SavedRecord, status_code=201)
async def upload_job(request: Request, file: UploadFile, owner: str = Depends(require_owner),
                     session: Session = Depends(database_session)):
    text = await upload_text(request, file)
    return await run_in_threadpool(save_job, request, session, owner, text)


add_record_routes(router, JobRepository)
