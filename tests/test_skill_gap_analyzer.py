"""Behavioral checks for explainable gap reports and analysis composition."""

from unittest.mock import Mock

import pytest
from pydantic import ValidationError

from app.schemas.analysis import SkillAnalysisResult, SkillGapReport
from app.services.analysis_service import analyze_skills
from app.services.jd_parser import JDParser
from app.services.skill_gap_analyzer import analyze_skill_gaps
from app.services.skill_matcher import match_skills


def option_names(records):
    return [[skill.normalized_name for skill in record.options] for record in records]


def test_gaps_retain_priorities_and_exclude_non_scoring_mentions(resume_factory, job_factory):
    analysis = analyze_skills(
        resume_factory(["Python", "Leadership"]),
        job_factory(required=["Python", "SQL"], preferred=["Docker"],
                    unspecified=["BLS"], not_required=["EHR"]),
    )
    assert option_names(analysis.skill_gaps.required) == [["SQL"]]
    assert option_names(analysis.skill_gaps.preferred) == [["Docker"]]
    assert analysis.skill_gaps.required[0].evidence == ["required: SQL"]
    assert analysis.scores.overall_coverage.missing_count == 2
    assert SkillAnalysisResult.model_validate_json(analysis.model_dump_json()) == analysis


@pytest.mark.parametrize("candidate,expected", [([], [["AutoCAD", "Revit"]]), (["Revit"], [])])
def test_alternatives_remain_one_gap(resume_factory, candidate, expected):
    result = analyze_skills(resume_factory(candidate), JDParser().parse("Required: AutoCAD or Revit"))
    assert option_names(result.skill_gaps.required) == expected
    assert result.scores.overall_coverage.missing_count == len(expected)


def test_gap_report_does_not_share_mutable_input(resume_factory, job_factory):
    matches = match_skills(resume_factory(), job_factory(required=["Python"]))
    before = matches.model_dump()
    gaps = analyze_skill_gaps(matches)
    gaps.required[0].options[0].normalized_name = "Changed"
    gaps.required[0].evidence.append("Changed")
    assert matches.model_dump() == before


def test_no_requirements_produces_empty_report(resume_factory, job_factory):
    assert analyze_skills(resume_factory(), job_factory()).skill_gaps == SkillGapReport()


def test_gap_report_rejects_satisfied_requirements(resume_factory, job_factory):
    matches = match_skills(resume_factory(["Python"]), job_factory(required=["Python"]))
    with pytest.raises(ValidationError, match="missing requirements"):
        SkillGapReport(required=matches.matched_required)


def test_gap_policy_can_be_injected(resume_factory, job_factory):
    analyzer = Mock()
    analyzer.analyze.return_value = SkillGapReport()
    result = analyze_skills(resume_factory(), job_factory(), gap_analyzer=analyzer)
    analyzer.analyze.assert_called_once_with(result.matches)
    assert result.skill_gaps == analyzer.analyze.return_value


def test_mutated_match_bucket_is_revalidated(resume_factory, job_factory):
    matches = match_skills(resume_factory(["Python"]), job_factory(required=["Python"]))
    matches.missing_required = matches.matched_required
    matches.matched_required = []
    with pytest.raises(ValidationError):
        analyze_skill_gaps(matches)
