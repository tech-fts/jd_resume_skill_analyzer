"""One skill representation for resumes, jobs, and taxonomy matching."""

from typing import Literal

from pydantic import Field

from app.schemas.common import NonEmptyText, SchemaModel


SkillType = Literal[
    "technical", "soft", "tool", "industry_knowledge", "certification",
    "professional_competency",
]


class NormalizedSkill(SchemaModel):
    """An accepted taxonomy match; unmatched text must not be forced into one."""

    original_name: NonEmptyText
    normalized_name: NonEmptyText
    category: NonEmptyText
    subcategory: NonEmptyText | None = None
    skill_type: SkillType
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    match_method: Literal["exact", "alias", "fuzzy"]


class SkillNormalizationResult(SchemaModel):
    """Accepted canonical skills and nonblank labels that could not be resolved."""

    normalized_skills: list[NormalizedSkill] = Field(default_factory=list)
    unmatched_skills: list[NonEmptyText] = Field(default_factory=list)
