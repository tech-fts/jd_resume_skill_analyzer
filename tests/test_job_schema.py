import pytest
from pydantic import ValidationError

from app.schemas.job import ExperienceRequirement, JobData, JobInfo, JobSkillRequirement
from app.schemas.resume import NormalizedSkill as ResumeSkill
from app.schemas.skill import NormalizedSkill


def test_shared_skill_model_preserves_resume_import():
    assert ResumeSkill is NormalizedSkill
    assert issubclass(JobSkillRequirement, NormalizedSkill)


def test_job_json_round_trip():
    job = JobData(
        job={"job_title": " Nurse ", "company": "Example Hospital"},
        normalized_skills=[{
            "original_name": "EHR", "normalized_name": "Electronic Health Records",
            "category": "Healthcare", "skill_type": "tool", "confidence": 1,
            "match_method": "alias", "requirement_level": "required",
            "evidence": ["EHR required"],
        }],
        experience_requirements=[{"min_years": 2, "evidence": "2+ years of experience"}],
    )
    assert job.job.job_title == "Nurse"
    assert JobData.model_validate_json(job.model_dump_json()) == job


def test_partial_job_and_independent_defaults():
    first, second = JobData(), JobData()
    first.requirements.append("Wound Care")
    assert second.requirements == []
    assert second.job.job_title is None
    assert JobInfo(company="  ").company is None


@pytest.mark.parametrize("payload", [
    {"min_years": -1}, {"max_years": -1}, {},
    {"min_years": 5, "max_years": 3}, {"min_years": float("inf")},
    {"min_years": 2, "requirement_level": "maybe"},
])
def test_invalid_experience_requirements(payload):
    with pytest.raises(ValidationError):
        ExperienceRequirement(evidence="Source text", **payload)


@pytest.mark.parametrize("payload", [
    {"job": {"job_titel": "Nurse"}}, {"requirements": [""]},
    {"links": ["javascript:alert(1)"]}, {"unknown": "field"},
])
def test_invalid_job_data(payload):
    with pytest.raises(ValidationError):
        JobData.model_validate(payload)
