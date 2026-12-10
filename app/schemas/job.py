"""Validated, occupation-independent output of job description parsing."""

from typing import Literal, Self

from pydantic import Field, HttpUrl, model_validator

from app.schemas.common import NonEmptyText, OptionalInfoModel, SchemaModel
from app.schemas.skill import NormalizedSkill
from app.utils.text_cleaner import comparison_key


RequirementLevel = Literal["required", "preferred", "unspecified", "not_required"]


class JobInfo(OptionalInfoModel):
    job_title: NonEmptyText | None = None
    company: NonEmptyText | None = None
    location: NonEmptyText | None = None
    employment_type: NonEmptyText | None = None
    work_mode: NonEmptyText | None = None


class JobSkillRequirement(NormalizedSkill):
    """The shared skill contract plus JD-specific priority and source evidence."""

    requirement_level: RequirementLevel = "unspecified"
    evidence: list[NonEmptyText] = Field(default_factory=list)


class SkillRequirementGroup(SchemaModel):
    """One requirement satisfied by any option; one option means a single skill."""

    options: list[NonEmptyText] = Field(min_length=1)
    requirement_level: RequirementLevel = "unspecified"
    evidence: list[NonEmptyText] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_options(self) -> Self:
        keys = [comparison_key(option) for option in self.options]
        if len(keys) != len(set(keys)):
            raise ValueError("requirement group options must be unique canonical names")
        return self


class ExperienceRequirement(SchemaModel):
    min_years: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    max_years: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    requirement_level: RequirementLevel = "unspecified"
    evidence: NonEmptyText

    @model_validator(mode="after")
    def validate_range(self) -> Self:
        if self.min_years is None and self.max_years is None:
            raise ValueError("at least one experience bound is required")
        if self.min_years is not None and self.max_years is not None:
            if self.min_years > self.max_years:
                raise ValueError("max_years must not be less than min_years")
        return self


class EducationRequirement(SchemaModel):
    requirement_level: RequirementLevel = "unspecified"
    evidence: NonEmptyText


class JobData(SchemaModel):
    job: JobInfo = Field(default_factory=JobInfo)
    summary: NonEmptyText | None = None
    responsibilities: list[NonEmptyText] = Field(default_factory=list)
    requirements: list[NonEmptyText] = Field(default_factory=list)
    preferred_qualifications: list[NonEmptyText] = Field(default_factory=list)
    education_requirements: list[NonEmptyText] = Field(default_factory=list)
    education_requirement_details: list[EducationRequirement] = Field(default_factory=list)
    experience_requirements: list[ExperienceRequirement] = Field(default_factory=list)
    normalized_skills: list[JobSkillRequirement] = Field(default_factory=list)
    skill_requirement_groups: list[SkillRequirementGroup] = Field(default_factory=list)
    parsing_notes: list[NonEmptyText] = Field(default_factory=list)
    certifications: list[NonEmptyText] = Field(default_factory=list)
    language_requirements: list[NonEmptyText] = Field(default_factory=list)
    links: list[HttpUrl] = Field(default_factory=list)

    @model_validator(mode="after")
    def known_group_options(self) -> Self:
        names = {comparison_key(skill.normalized_name) for skill in self.normalized_skills}
        if any(comparison_key(option) not in names
               for group in self.skill_requirement_groups for option in group.options):
            raise ValueError("requirement group options must reference normalized_skills")
        return self
