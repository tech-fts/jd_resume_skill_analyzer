"""Rank candidates with the same job and scoring rules."""

from datetime import date

from app.schemas.candidate_analysis import RankedCandidate
from app.schemas.job import JobData
from app.schemas.resume import ResumeData
from app.services.analysis_service import analyze_candidate


def rank_candidates(resumes: dict[str, ResumeData], job: JobData, *, as_of: date | None = None) -> list[RankedCandidate]:
    results = [RankedCandidate(resume_id=identifier, full_name=resume.candidate.full_name,
                              analysis=analyze_candidate(resume, job, as_of=as_of))
               for identifier, resume in resumes.items()]
    results.sort(key=lambda item: (item.analysis.overall_score is None,
                                  -(item.analysis.overall_score or 0), item.resume_id))
    last_score, last_rank = None, None
    for position, item in enumerate(results, 1):
        score = item.analysis.overall_score
        if score is not None:
            item.rank = last_rank if score == last_score else position
            last_score, last_rank = score, item.rank
    return results
