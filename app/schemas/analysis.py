"""Validated, explainable outputs of skill comparison and skill-only scoring."""

from math import isclose
from typing import Self

from pydantic import Field, model_validator

from app.schemas.common import NonEmptyText, SchemaModel
from app.schemas.skill import NormalizedSkill
from app.utils.text_cleaner import comparison_key


class SkillRequirementMatch(SchemaModel):
    """One JD requirement, with candidate evidence for any satisfied options."""

    options: list[NormalizedSkill] = Field(min_length=1)
    matched_skills: list[NormalizedSkill] = Field(default_factory=list)
    evidence: list[NonEmptyText] = Field(default_factory=list)

    @property
    def is_matched(self) -> bool:
        return bool(self.matched_skills)

    @model_validator(mode="after")
    def valid_matches(self) -> Self:
        options = [comparison_key(skill.normalized_name) for skill in self.options]
        matches = [comparison_key(skill.normalized_name) for skill in self.matched_skills]
        if len(options) != len(set(options)) or len(matches) != len(set(matches)):
            raise ValueError("skills within a requirement must be unique")
        if not set(matches) <= set(options):
            raise ValueError("matched skills must be options of the requirement")
        return self


class SkillMatchResult(SchemaModel):
    matched_required: list[SkillRequirementMatch] = Field(default_factory=list)
    missing_required: list[SkillRequirementMatch] = Field(default_factory=list)
    matched_preferred: list[SkillRequirementMatch] = Field(default_factory=list)
    missing_preferred: list[SkillRequirementMatch] = Field(default_factory=list)
    unspecified: list[SkillRequirementMatch] = Field(default_factory=list)
    not_required: list[SkillRequirementMatch] = Field(default_factory=list)
    extra_skills: list[NormalizedSkill] = Field(default_factory=list)
    review_notes: list[NonEmptyText] = Field(default_factory=list)

    @model_validator(mode="after")
    def correct_match_buckets(self) -> Self:
        for group in (self.matched_required, self.matched_preferred):
            if any(not match.is_matched for match in group):
                raise ValueError("matched requirements need candidate skill evidence")
        for group in (self.missing_required, self.missing_preferred):
            if any(match.is_matched for match in group):
                raise ValueError("missing requirements cannot contain matched skills")
        identities = []
        for group in (self.matched_required, self.missing_required, self.matched_preferred,
                      self.missing_preferred, self.unspecified, self.not_required):
            identities.extend(frozenset(comparison_key(s.normalized_name) for s in match.options)
                              for match in group)
        if len(identities) != len(set(identities)):
            raise ValueError("requirements must be unique across match buckets")
        return self


class SkillScoreWeights(SchemaModel):
    required: float = Field(default=0.8, ge=0, le=1, allow_inf_nan=False)
    preferred: float = Field(default=0.2, ge=0, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def sum_to_one(self) -> Self:
        if not isclose(self.required + self.preferred, 1, abs_tol=1e-9):
            raise ValueError("required and preferred weights must sum to 1")
        return self


class SkillCoverage(SchemaModel):
    matched_count: int = Field(ge=0, strict=True)
    total_count: int = Field(ge=0, strict=True)
    percentage: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)

    @model_validator(mode="after")
    def valid_coverage(self) -> Self:
        if self.matched_count > self.total_count:
            raise ValueError("matched_count cannot exceed total_count")
        expected = round(100 * self.matched_count / self.total_count, 2) if self.total_count else None
        if (expected is None) != (self.percentage is None):
            raise ValueError("percentage is unavailable only when total_count is zero")
        if expected is not None and not isclose(expected, self.percentage, abs_tol=1e-9):
            raise ValueError("percentage must reflect the matched/total ratio rounded to two decimals")
        return self


class SkillScoreResult(SchemaModel):
    required: SkillCoverage
    preferred: SkillCoverage
    configured_weights: SkillScoreWeights
    effective_weights: SkillScoreWeights | None = None
    overall_skill_score: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    unavailable_reason: NonEmptyText | None = None

    @model_validator(mode="after")
    def consistent_availability(self) -> Self:
        if self.overall_skill_score is None:
            if self.unavailable_reason is None or self.effective_weights is not None:
                raise ValueError("an unavailable score needs a reason and no effective weights")
        elif self.effective_weights is None or self.unavailable_reason is not None:
            raise ValueError("an available score needs effective weights and no unavailable reason")
        return self


class SkillAnalysisResult(SchemaModel):
    matches: SkillMatchResult
    scores: SkillScoreResult
