"""Extraction reports keep provenance separate from the existing resume contract."""

from typing import Literal

from pydantic import Field

from app.schemas.common import NonEmptyText, SchemaModel
from app.schemas.resume import ResumeData


ResumeField = Literal[
    "candidate", "technical_skills", "work_experience", "education",
    "certifications", "projects", "languages", "links",
]
LLMMode = Literal["disabled", "fallback", "always"]


class ExtractionEvidence(SchemaModel):
    field: ResumeField
    quote: NonEmptyText


class LLMResumeExtraction(SchemaModel):
    resume: ResumeData
    evidence: list[ExtractionEvidence] = Field(default_factory=list)


class ResumeParseResult(SchemaModel):
    resume: ResumeData
    llm_used: bool = False
    warnings: list[NonEmptyText] = Field(default_factory=list)
    evidence: list[ExtractionEvidence] = Field(default_factory=list)
    unresolved_fields: list[ResumeField] = Field(default_factory=list)
