"""Schema tests; raw-text parser tests belong in test_resume_parser.py."""

import json

import pytest
from pydantic import ValidationError

from app.schemas.resume import (
    CandidateInfo,
    Education,
    NormalizedSkill,
    ResumeData,
    WorkExperience,
)


def test_complete_resume_validates_and_round_trips_json():
    resume = ResumeData(
        candidate={
            "full_name": " Aye Chan ",
            "email": "aye@example.com",
            "phone": "+95 9 123 456 789",
            "location": "Yangon",
            "professional_title": "Mechanical Engineer",
            "summary": "Designs HVAC systems.",
        },
        technical_skills=["HVAC", "FEA"],
        normalized_skills=[{
            "original_name": "Solid Works",
            "normalized_name": "SOLIDWORKS",
            "category": "Engineering",
            "subcategory": "Mechanical",
            "skill_type": "tool",
            "confidence": 1.0,
            "match_method": "alias",
        }],
        work_experience=[{
            "job_title": "Mechanical Engineer",
            "company": "Example Engineering",
            "start_date": "2022-06",
            "is_current": True,
            "responsibilities": ["Designed ventilation systems"],
            "technologies": ["SOLIDWORKS"],
        }],
        education=[{
            "degree": "BEng",
            "institution": "Example University",
            "graduation_year": 2022,
            "field_of_study": "Mechanical Engineering",
        }],
        certifications=["Safety training"],
        projects=["Factory ventilation redesign"],
        languages=["Burmese", "English"],
        links=["https://example.com/portfolio"],
    )

    payload = json.loads(resume.model_dump_json())
    assert payload["candidate"]["full_name"] == "Aye Chan"
    assert payload["work_experience"][0]["end_date"] is None
    assert payload["normalized_skills"][0]["skill_type"] == "tool"
    assert ResumeData.model_validate_json(resume.model_dump_json()) == resume


def test_empty_resume_represents_unknown_information():
    resume = ResumeData()
    assert resume.candidate.full_name is None
    assert resume.work_experience == []
    assert resume.technical_skills == []
    assert resume.normalized_skills == []
    assert resume.model_dump(mode="json")["candidate"]["email"] is None


def test_partial_candidate_and_blank_values():
    candidate = CandidateInfo(full_name="   ", location=" Mandalay ", email="")
    assert candidate.full_name is None
    assert candidate.email is None
    assert candidate.location == "Mandalay"


def test_lists_are_not_shared_between_resumes():
    first, second = ResumeData(), ResumeData()
    first.technical_skills.append("Auditing")
    first.candidate.full_name = "Alice"
    assert second.technical_skills == []
    assert second.candidate.full_name is None


def test_multiple_experiences_without_software_technologies():
    resume = ResumeData(work_experience=[
        {"job_title": "Accountant", "start_date": "2020", "end_date": "2022"},
        {"job_title": "Finance Manager", "start_date": "2023", "is_current": True},
    ])
    assert len(resume.work_experience) == 2
    assert resume.work_experience[0].technologies == []


@pytest.mark.parametrize("value", ["2020", "2020-02", "2020-02-29"])
def test_dates_preserve_precision(value):
    assert WorkExperience(start_date=value).start_date == value


@pytest.mark.parametrize("value", ["Jan 2020", "Present", "2020-13", "2021-02-29", "0000"])
def test_dates_require_normalized_calendar_values(value):
    with pytest.raises(ValidationError):
        WorkExperience(start_date=value)


@pytest.mark.parametrize("start,end", [
    ("2023", "2022"), ("2023-04", "2023-03"), ("2023-04-02", "2023-04-01"),
])
def test_reversed_dates_rejected(start, end):
    with pytest.raises(ValidationError, match="precede"):
        WorkExperience(start_date=start, end_date=end)


@pytest.mark.parametrize("start,end", [("2023", "2023-01"), ("2023-12", "2023")])
def test_overlapping_partial_dates_do_not_invent_precision(start, end):
    assert WorkExperience(start_date=start, end_date=end)


def test_current_job_cannot_have_end_date():
    with pytest.raises(ValidationError, match="ongoing"):
        WorkExperience(is_current=True, end_date="2024")


@pytest.mark.parametrize("confidence", [-0.01, 1.01, float("nan"), float("inf")])
def test_invalid_skill_confidence(confidence):
    with pytest.raises(ValidationError):
        NormalizedSkill(
            original_name="Excel", normalized_name="Microsoft Excel",
            category="Data & Analytics", skill_type="tool",
            confidence=confidence, match_method="alias",
        )


@pytest.mark.parametrize("skill_type", [
    "technical", "soft", "tool", "industry_knowledge", "certification",
    "professional_competency",
])
def test_skill_types_and_new_categories_are_supported(skill_type):
    skill = NormalizedSkill(
        original_name="Example", normalized_name="Example",
        category="New industry category", skill_type=skill_type,
        confidence=0.95, match_method="exact",
    )
    assert skill.skill_type == skill_type


@pytest.mark.parametrize("payload", [
    {"technical_skills": "Python"},
    {"technical_skills": [""]},
    {"candidate": {"full_name": 123}},
    {"candidate": {"email": "not-an-email"}},
    {"candidate": {"full_nmae": "Alice"}},
    {"links": ["javascript:alert(1)"]},
    {"links": ["not a URL"]},
    {"unexpected_field": "value"},
])
def test_malformed_payloads_are_rejected(payload):
    with pytest.raises(ValidationError):
        ResumeData.model_validate(payload)


@pytest.mark.parametrize("year", [0, 10000, "2020", True])
def test_graduation_year_requires_integer_year(year):
    with pytest.raises(ValidationError):
        Education(graduation_year=year)
