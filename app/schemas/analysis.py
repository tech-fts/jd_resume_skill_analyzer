"""Validated, explainable outputs of skill comparison and skill-only scoring."""

from math import isclose
from typing import Self

from pydantic import Field, model_validator

from app.schemas.common import NonEmptyText, SchemaModel
from app.schemas.skill import NormalizedSkill
from app.utils.text_cleaner import comparison_key


def _percentage(part: int, total: int) -> float | None:
    """Use one rounding policy for every displayed coverage percentage."""
    return round(100 * part / total, 2) if total else None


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
    missing_count: int | None = Field(default=None, ge=0, strict=True)
    gap_percentage: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)

    @classmethod
    def from_counts(cls, matched: int, total: int) -> Self:
        """Build coverage from counts without repeating percentage arithmetic."""
        return cls(matched_count=matched, total_count=total,
                   percentage=_percentage(matched, total))

    @model_validator(mode="after")
    def valid_coverage(self) -> Self:
        if self.matched_count > self.total_count:
            raise ValueError("matched_count cannot exceed total_count")
        expected = _percentage(self.matched_count, self.total_count)
        if (expected is None) != (self.percentage is None):
            raise ValueError("percentage is unavailable only when total_count is zero")
        if expected is not None and not isclose(expected, self.percentage, abs_tol=1e-9):
            raise ValueError("percentage must reflect the matched/total ratio rounded to two decimals")
        missing = self.total_count - self.matched_count
        gap = _percentage(missing, self.total_count)
        if self.missing_count is not None and self.missing_count != missing:
            raise ValueError("missing_count must equal total_count minus matched_count")
        if self.gap_percentage is not None and (
            gap is None or not isclose(self.gap_percentage, gap, abs_tol=1e-9)
        ):
            raise ValueError("gap_percentage must reflect the missing/total ratio")
        self.missing_count = missing
        self.gap_percentage = gap
        return self


class SkillScoreResult(SchemaModel):
    required: SkillCoverage
    preferred: SkillCoverage
    configured_weights: SkillScoreWeights
    effective_weights: SkillScoreWeights | None = None
    overall_skill_score: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    unavailable_reason: NonEmptyText | None = None
    overall_coverage: SkillCoverage | None = None

    @model_validator(mode="after")
    def consistent_availability(self) -> Self:
        coverage = SkillCoverage.from_counts(
            self.required.matched_count + self.preferred.matched_count,
            self.required.total_count + self.preferred.total_count,
        )
        if self.overall_coverage is not None and self.overall_coverage != coverage:
            raise ValueError("overall_coverage must combine required and preferred counts")
        self.overall_coverage = coverage
        if self.overall_skill_score is None:
            if self.unavailable_reason is None or self.effective_weights is not None:
                raise ValueError("an unavailable score needs a reason and no effective weights")
        elif self.effective_weights is None or self.unavailable_reason is not None:
            raise ValueError("an available score needs effective weights and no unavailable reason")
        return self


class SkillGapReport(SchemaModel):
    """Unmet requirements by priority; each options list is satisfied by any option."""

    required: list[SkillRequirementMatch] = Field(default_factory=list)
    preferred: list[SkillRequirementMatch] = Field(default_factory=list)

    @model_validator(mode="after")
    def only_unmet_requirements(self) -> Self:
        # Reuse the match contract's uniqueness and missing-evidence rules.
        SkillMatchResult(missing_required=self.required, missing_preferred=self.preferred)
        return self


class SkillAnalysisResult(SchemaModel):
    matches: SkillMatchResult
    scores: SkillScoreResult
    skill_gaps: SkillGapReport = Field(default_factory=SkillGapReport)
