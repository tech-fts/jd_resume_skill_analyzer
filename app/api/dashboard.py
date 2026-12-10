"""Backend summary counts; no frontend."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import database_session
from app.core.security import require_owner
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.candidate_repository import CandidateRepository
from app.repositories.job_repository import JobRepository


router = APIRouter(tags=["Summary"])


@router.get("/dashboard")
def summary(owner: str = Depends(require_owner), session: Session = Depends(database_session)) -> dict[str, int]:
    return {"resumes": CandidateRepository(session, owner).count(),
            "jobs": JobRepository(session, owner).count(),
            "analyses": AnalysisRepository(session, owner).count()}
