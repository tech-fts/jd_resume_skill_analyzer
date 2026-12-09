import pytest

from app.schemas.analysis import SkillMatchResult
from app.schemas.job import JobData, SkillRequirementGroup
from app.schemas.resume import ResumeData
from app.services.jd_parser import JDParser
from app.services.skill_matcher import SkillMatcher, match_skills


def names(records):
    return [record.options[0].normalized_name for record in records]


@pytest.mark.parametrize("required,preferred,candidate,matched,missing", [
    (["Patient Assessment", "Wound Care"], ["Leadership"], ["Patient Assessment", "Leadership"],
     ["Patient Assessment"], ["Wound Care"]),
    (["Financial Reporting", "Auditing"], ["MS Excel"], ["Financial Reporting", "MS Excel"],
     ["Financial Reporting"], ["Auditing"]),
    (["SOLIDWORKS", "HVAC"], ["FEA"], ["Solid Works", "FEA"], ["SOLIDWORKS"], ["HVAC"]),
    (["SEO", "Market Research"], ["Google Ads"], ["SEO", "Google AdWords"], ["SEO"], ["Market Research"]),
    (["Lesson Planning", "Classroom Management"], ["Leadership"], ["Lesson Planning", "Leadership"],
     ["Lesson Planning"], ["Classroom Management"]),
    (["JavaScript", "PostgreSQL"], ["Docker"], ["JS", "Docker"], ["JavaScript"], ["PostgreSQL"]),
])
def test_matching_across_professions(resume_factory, job_factory, required, preferred, candidate, matched, missing):
    result = match_skills(resume_factory(candidate), job_factory(required=required, preferred=preferred))
    assert names(result.matched_required) == matched
    assert names(result.missing_required) == missing
    assert len(result.matched_preferred) == 1
    assert result.missing_preferred == []


def test_matched_missing_extra_and_non_scoring_mentions(resume_factory, job_factory):
    resume = resume_factory(["Wound Care", "Leadership", "Patient Education", "BLS", "EHR"])
    job = job_factory(required=["Wound Care", "Patient Assessment"], preferred=["Leadership", "ACLS"],
                      unspecified=["BLS"], not_required=["EHR"])
    result = match_skills(resume, job)
    assert names(result.matched_required) == ["Wound Care"]
    assert names(result.missing_required) == ["Patient Assessment"]
    assert names(result.matched_preferred) == ["Leadership"]
    assert names(result.missing_preferred) == ["Advanced Cardiovascular Life Support"]
    assert names(result.unspecified) == ["Basic Life Support"]
    assert names(result.not_required) == ["Electronic Health Records"]
    assert [skill.normalized_name for skill in result.extra_skills] == ["Patient Education"]


def test_duplicates_count_once_and_merge_evidence(resume_factory, job_factory):
    result = match_skills(resume_factory(["JS", "JavaScript", "JS"]),
                          job_factory(required=["JS", "JavaScript"], preferred=["JS"]))
    assert len(result.matched_required) == 1
    assert result.matched_preferred == []
    record = result.matched_required[0]
    assert record.matched_skills[0].original_name == "JS"
    assert len(record.evidence) == 3


def test_canonical_comparison_handles_case_without_alias_rematching(resume_factory, job_factory):
    resume = resume_factory(["Python", "C++", "C#"])
    resume.normalized_skills[0].normalized_name = "ＰＹＴＨＯＮ"
    result = match_skills(resume, job_factory(required=["Python", "C", "C++", "C#"]))
    assert names(result.matched_required) == ["Python", "C++", "C#"]
    assert names(result.missing_required) == ["C"]


def test_empty_resume_and_job(resume_factory, job_factory):
    result = match_skills(resume_factory(), job_factory(required=["Wound Care"], preferred=["Leadership"]))
    assert names(result.missing_required) == ["Wound Care"]
    assert names(result.missing_preferred) == ["Leadership"]
    result = match_skills(resume_factory(["Wound Care"]), JobData())
    assert [skill.normalized_name for skill in result.extra_skills] == ["Wound Care"]


def test_inputs_are_not_mutated(resume_factory, job_factory):
    resume = resume_factory(["JS", "JavaScript"])
    job = job_factory(required=["JS"], preferred=["JavaScript"])
    before = (resume.model_dump(), job.model_dump())
    result = SkillMatcher().match(resume, job)
    result.matched_required[0].options[0].normalized_name = "Changed output"
    assert (resume.model_dump(), job.model_dump()) == before


def test_conflicting_priorities_excluded_from_scoring(resume_factory, job_factory):
    result = match_skills(resume_factory(["Python"]), job_factory(required=["Python"], not_required=["Python"]))
    assert result.matched_required == []
    assert names(result.unspecified) == ["Python"]
    assert result.review_notes


def test_unresolved_resume_labels_require_normalization(job_factory):
    with pytest.raises(ValueError, match="normalize"):
        match_skills(ResumeData(technical_skills=["JS"]), job_factory(required=["JavaScript"]))


@pytest.mark.parametrize("candidate,matched", [(["AutoCAD"], True), (["Revit"], True),
                                                (["AutoCAD", "Revit"], True), ([], False)])
def test_alternative_counts_as_one_requirement(resume_factory, candidate, matched):
    job = JDParser().parse("Requirements: AutoCAD or Revit")
    result = match_skills(resume_factory(candidate), job)
    assert len(result.matched_required) == int(matched)
    assert len(result.missing_required) == int(not matched)
    record = (result.matched_required + result.missing_required)[0]
    assert [skill.normalized_name for skill in record.options] == ["AutoCAD", "Revit"]


def test_independent_requirement_is_retained_alongside_alternative(resume_factory):
    job = JDParser().parse("Required:\nAutoCAD or Revit\nAutoCAD\nHVAC")
    result = match_skills(resume_factory(["Revit", "HVAC"]), job)
    assert len(result.matched_required) == 2
    assert names(result.missing_required) == ["AutoCAD"]


def test_repeated_alternative_is_deduplicated(resume_factory, job_factory):
    job = job_factory(required=["AutoCAD", "Revit"], groups=[
        SkillRequirementGroup(options=["AutoCAD", "Revit"], requirement_level="required"),
        SkillRequirementGroup(options=["Revit", "AutoCAD"], requirement_level="preferred"),
    ])
    result = match_skills(resume_factory(["Revit"]), job)
    assert len(result.matched_required) == 1
    assert result.matched_preferred == []


def test_distinct_overlapping_requirements_can_share_evidence(resume_factory, job_factory):
    job = job_factory(required=["AutoCAD", "Revit", "SOLIDWORKS"], groups=[
        SkillRequirementGroup(options=["AutoCAD", "Revit"], requirement_level="required"),
        SkillRequirementGroup(options=["Revit", "SOLIDWORKS"], requirement_level="required"),
    ])
    assert len(match_skills(resume_factory(["Revit"]), job).matched_required) == 2


def test_match_result_round_trips_json(resume_factory, job_factory):
    result = match_skills(resume_factory(["Wound Care"]), job_factory(required=["Wound Care", "Patient Assessment"]))
    assert SkillMatchResult.model_validate_json(result.model_dump_json()) == result
