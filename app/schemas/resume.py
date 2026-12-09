"""Validated resume output, independent of occupation and parsing strategy."""

import re
from datetime import date
from typing import Self

from pydantic import (
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)


from app.schemas.common import NonEmptyText as NonEmptyText, OptionalInfoModel
from app.schemas.common import SchemaModel as ResumeModel
from app.schemas.skill import NormalizedSkill as NormalizedSkill, SkillType as SkillType


class CandidateInfo(OptionalInfoModel):
    full_name: NonEmptyText | None = None
    email: NonEmptyText | None = None
    phone: NonEmptyText | None = None
    location: NonEmptyText | None = None
    professional_title: NonEmptyText | None = None
    summary: NonEmptyText | None = None

    @field_validator("email")
    @classmethod
    def validate_email_shape(cls, value: str | None) -> str | None:
        # Basic shape validation only; no DNS lookup or deliverability claim.
        if value is not None and not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("email must have the form name@example.com")
        return value


class WorkExperience(ResumeModel):
    job_title: NonEmptyText | None = None
    company: NonEmptyText | None = None
    start_date: NonEmptyText | None = None
    end_date: NonEmptyText | None = None
    is_current: bool = False
    responsibilities: list[NonEmptyText] = Field(default_factory=list)
    technologies: list[NonEmptyText] = Field(default_factory=list)

    @field_validator("start_date", "end_date")
    @classmethod
    def validate_partial_date(cls, value: str | None) -> str | None:
        """Preserve source precision: YYYY, YYYY-MM, or YYYY-MM-DD."""
        if value is None:
            return None
        if not re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", value):
            raise ValueError("date must use YYYY, YYYY-MM, or YYYY-MM-DD")
        padded = value + {4: "-01-01", 7: "-01", 10: ""}[len(value)]
        date.fromisoformat(padded)
        return value

    @model_validator(mode="after")
    def validate_date_order(self) -> Self:
        if self.is_current and self.end_date is not None:
            raise ValueError("an ongoing job cannot have an end_date")
        if self.start_date and self.end_date:
            # Compare only shared precision. '2023' and '2023-01' overlap;
            # inventing a January 1 start would imply knowledge we do not have.
            precision = min(len(self.start_date), len(self.end_date))
            if self.start_date[:precision] > self.end_date[:precision]:
                raise ValueError("end_date must not precede start_date")
        return self


class Education(ResumeModel):
    degree: NonEmptyText | None = None
    institution: NonEmptyText | None = None
    graduation_year: int | None = Field(default=None, ge=1, le=9999, strict=True)
    field_of_study: NonEmptyText | None = None


class ResumeData(ResumeModel):
    candidate: CandidateInfo = Field(default_factory=CandidateInfo)
    # Extracted technical skill labels, across all professions.
    technical_skills: list[NonEmptyText] = Field(default_factory=list)
    # Enriched taxonomy matches, including nontechnical skills and tools.
    normalized_skills: list[NormalizedSkill] = Field(default_factory=list)
    work_experience: list[WorkExperience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[NonEmptyText] = Field(default_factory=list)
    projects: list[NonEmptyText] = Field(default_factory=list)
    languages: list[NonEmptyText] = Field(default_factory=list)
    links: list[HttpUrl] = Field(default_factory=list)
