"""Small extraction interfaces shared by parser implementations and consumers."""

from typing import Protocol

from app.schemas.parsing import ResumeField, ResumeParseResult
from app.schemas.resume import ResumeData
from app.schemas.skill import NormalizedSkill


class NLPResumeExtractor(Protocol):
    def extract(self, text: str) -> ResumeParseResult: ...


class SkillExtractionService(Protocol):
    def extract(self, text: str) -> list[NormalizedSkill]: ...


def unresolved_fields(resume: ResumeData, fields: list[ResumeField]) -> list[ResumeField]:
    missing = []
    for field in fields:
        if field == "candidate":
            unresolved = resume.candidate.full_name is None
        elif field == "work_experience":
            unresolved = not resume.work_experience or any(
                not all((entry.job_title, entry.company, entry.start_date)) for entry in resume.work_experience)
        elif field == "education":
            unresolved = not resume.education or any(
                not entry.degree or not entry.institution for entry in resume.education)
        else:
            unresolved = not getattr(resume, field)
        if unresolved:
            missing.append(field)
    return missing
