"""Saved reports and multi-candidate ranking."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import database_session, record_output
from app.api.records import add_record_routes
from app.core.security import require_owner
from app.repositories.analysis_repository import AnalysisRepository
from app.repositories.candidate_repository import CandidateRepository
from app.repositories.job_repository import JobRepository
from app.schemas.api import AnalysisInput, RankingInput, SavedAnalysis
from app.schemas.candidate_analysis import RankedCandidate
from app.schemas.job import JobData
from app.schemas.parsing import ResumeParseResult
from app.services.analysis_service import analyze_candidate
from app.services.ranking_engine import rank_candidates


router = APIRouter(prefix="/analyses", tags=["Analysis"])


def load_job(session, owner, identifier):
    record = JobRepository(session, owner).get(identifier)
    if record is None:
        raise HTTPException(404, "Job not found.")
    return JobData.model_validate(record.data)


def load_resume(session, owner, identifier):
    record = CandidateRepository(session, owner).get(identifier)
    if record is None:
        raise HTTPException(404, "Resume not found.")
    return ResumeParseResult.model_validate(record.data).resume


@router.post("", response_model=SavedAnalysis, status_code=201)
def create_analysis(body: AnalysisInput, owner: str = Depends(require_owner),
                    session: Session = Depends(database_session)):
    job = load_job(session, owner, body.job_id)
    resume = load_resume(session, owner, body.resume_id)
    result = analyze_candidate(resume, job, as_of=body.as_of)
    record = AnalysisRepository(session, owner).create(result.model_dump(mode="json"),
                                                     resume_id=body.resume_id, job_id=body.job_id)
    return record_output(record)


@router.post("/rank", response_model=list[RankedCandidate])
def rank_resumes(body: RankingInput, owner: str = Depends(require_owner),
                 session: Session = Depends(database_session)):
    job = load_job(session, owner, body.job_id)
    resumes = {identifier: load_resume(session, owner, identifier) for identifier in body.resume_ids}
    return rank_candidates(resumes, job, as_of=body.as_of)


add_record_routes(router, AnalysisRepository, SavedAnalysis)
