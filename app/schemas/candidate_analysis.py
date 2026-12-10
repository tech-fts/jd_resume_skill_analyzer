"""Candidate checks keep unknown information visible."""

from typing import Literal

from pydantic import Field

from app.schemas.analysis import SkillAnalysisResult, SkillCoverage
from app.schemas.common import NonEmptyText, SchemaModel


class RequirementCheck(SchemaModel):
    requirement: NonEmptyText
    status: Literal["met", "not_met", "unknown"]
    note: NonEmptyText


class DimensionScore(SchemaModel):
    score: float | None = Field(default=None, ge=0, le=100)
    checks: list[RequirementCheck] = Field(default_factory=list)
    notes: list[NonEmptyText] = Field(default_factory=list)


class CandidateAnalysis(SchemaModel):
    skills: SkillAnalysisResult
    skill_score_basis: Literal["weighted_requirements", "unweighted_mentions", "unavailable"] = "unavailable"
    unweighted_skill_coverage: SkillCoverage | None = None
    experience: DimensionScore
    education: DimensionScore
    overall_score: float | None = Field(default=None, ge=0, le=100)
    effective_weights: dict[str, float] = Field(default_factory=dict)
    notes: list[NonEmptyText] = Field(default_factory=list)


class RankedCandidate(SchemaModel):
    rank: int | None = None
    resume_id: NonEmptyText
    full_name: NonEmptyText | None = None
    analysis: CandidateAnalysis
