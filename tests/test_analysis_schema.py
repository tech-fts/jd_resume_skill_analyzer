import pytest
from pydantic import ValidationError

from app.schemas.analysis import SkillCoverage, SkillMatchResult, SkillRequirementMatch, SkillScoreResult, SkillScoreWeights
from app.schemas.job import JobData, SkillRequirementGroup


@pytest.mark.parametrize("weights", [
    {"required": 0, "preferred": 0}, {"required": 0.8, "preferred": 0.3},
    {"required": -0.1, "preferred": 1.1}, {"required": float("nan")},
])
def test_invalid_weights_rejected(weights):
    with pytest.raises(ValidationError):
        SkillScoreWeights(**weights)


@pytest.mark.parametrize("coverage", [
    {"matched_count": 2, "total_count": 1, "percentage": 100},
    {"matched_count": 1, "total_count": 2, "percentage": 25},
    {"matched_count": 1, "total_count": 2},
    {"matched_count": 0, "total_count": 0, "percentage": 0},
    {"matched_count": -1, "total_count": 2, "percentage": 0},
    {"matched_count": True, "total_count": 2, "percentage": 50},
])
def test_invalid_coverage_rejected(coverage):
    with pytest.raises(ValidationError):
        SkillCoverage(**coverage)


def test_invalid_match_buckets_and_evidence(canonical_skill):
    skill = canonical_skill("Wound Care")
    missing = SkillRequirementMatch(options=[skill])
    matched = SkillRequirementMatch(options=[skill], matched_skills=[skill])
    with pytest.raises(ValidationError):
        SkillMatchResult(matched_required=[missing])
    with pytest.raises(ValidationError):
        SkillMatchResult(missing_required=[matched])
    with pytest.raises(ValidationError):
        SkillRequirementMatch(options=[skill], matched_skills=[canonical_skill("Python")])
    with pytest.raises(ValidationError):
        SkillMatchResult(matched_required=[matched], matched_preferred=[matched])


def test_invalid_requirement_groups(job_factory):
    with pytest.raises(ValidationError):
        SkillRequirementGroup(options=[])
    with pytest.raises(ValidationError):
        SkillRequirementGroup(options=["AutoCAD", "autocad"])
    with pytest.raises(ValidationError, match="reference"):
        JobData(skill_requirement_groups=[SkillRequirementGroup(options=["Unlisted"])] )


def test_unavailable_score_requires_reason():
    with pytest.raises(ValidationError):
        SkillScoreResult(required=SkillCoverage(matched_count=0, total_count=0),
                         preferred=SkillCoverage(matched_count=0, total_count=0),
                         configured_weights=SkillScoreWeights())


@pytest.mark.parametrize("overrides", [
    {"missing_count": 0}, {"missing_count": True}, {"gap_percentage": 25},
    {"gap_percentage": float("nan")},
])
def test_coverage_rejects_inconsistent_gap_values(overrides):
    with pytest.raises(ValidationError):
        SkillCoverage(matched_count=1, total_count=2, percentage=50, **overrides)


def test_empty_coverage_rejects_defined_gap_percentage():
    with pytest.raises(ValidationError):
        SkillCoverage(matched_count=0, total_count=0, gap_percentage=0)


def test_score_rejects_inconsistent_overall_coverage(resume_factory, job_factory):
    from app.services.analysis_service import analyze_skills

    scores = analyze_skills(resume_factory(["Python"]), job_factory(required=["Python"])).scores
    data = scores.model_dump()
    data["overall_coverage"] = SkillCoverage.from_counts(0, 1).model_dump()
    with pytest.raises(ValidationError, match="overall_coverage"):
        SkillScoreResult.model_validate(data)
