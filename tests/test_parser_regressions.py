"""Cases found during the backend review."""

from unittest.mock import Mock

import pytest

from app.schemas.parsing import LLMResumeExtraction
from app.services.jd_parser import JDParser
from app.services.resume_parser import ResumeParser


@pytest.fixture(scope="module")
def parser():
    return ResumeParser()


@pytest.mark.parametrize("text,expected", [
    ("No experience with Python or Docker. SQL", ["SQL"]),
    ("Not familiar with Docker, but experienced with Python", ["Python"]),
    ("Python; I don't know Docker", ["Python"]),
    ("Python is not known. SQL", ["SQL"]),
    ("No problems using Python", ["Python"]),
    ("Not only Python but also SQL", ["Python", "SQL"]),
])
def test_negative_skill_statements(parser, text, expected):
    resume = parser.parse("Name: Jane Doe\nSkills: " + text)
    assert [skill.normalized_name for skill in resume.normalized_skills] == expected


def test_job_title_is_not_a_candidate_name(parser):
    report = parser.parse_with_report("Software Engineer\nJane Doe\nSkills: Python")
    assert report.resume.candidate.full_name == "Jane Doe"
    assert parser.parse("Software Engineer\nSkills: Python").candidate.full_name is None


def test_fallback_reviews_a_heuristic_name():
    llm = Mock()
    llm.extract.return_value = LLMResumeExtraction(
        resume={"candidate": {"full_name": "Jane Doe"}},
        evidence=[{"field": "candidate", "quote": "Jane Doe"}])
    report = ResumeParser(llm_extractor=llm, llm_mode="fallback").parse_with_report(
        "Jane Doe\nSkills: Python")
    assert report.llm_used
    llm.extract.assert_called_once()


def test_fallback_fills_a_missing_company():
    text = "Name: Jane Doe\nExperience\nDeveloper | 2020 - Present\n- Python at Acme"
    llm = Mock()
    llm.extract.return_value = LLMResumeExtraction(resume={"work_experience": [
        {"job_title": "Developer", "company": "Acme", "start_date": "2020", "is_current": True}]},
        evidence=[{"field": "work_experience", "quote": "Python at Acme"}])
    report = ResumeParser(llm_extractor=llm, llm_mode="fallback").parse_with_report(text)
    assert report.llm_used
    assert report.resume.work_experience[0].company == "Acme"


def test_negated_preference_is_not_scored():
    job = JDParser().parse("Requirements: Python is not preferred")
    assert job.normalized_skills[0].requirement_level == "unspecified"


def test_generic_skills_explain_why_priorities_are_unavailable():
    job = JDParser().parse("Skills: Python, SQL")
    assert all(skill.requirement_level == "unspecified" for skill in job.normalized_skills)
    assert any("excluded from weighted score" in note for note in job.parsing_notes)


def test_ambiguous_llm_record_match_stays_unresolved():
    text = "Name: Jane Doe\nExperience\nDeveloper | 2020 - Present\n- Python at Acme and Other"
    llm = Mock()
    llm.extract.return_value = LLMResumeExtraction(resume={"work_experience": [
        {"job_title": "Developer", "company": company, "start_date": "2020", "is_current": True}
        for company in ("Acme", "Other")]},
        evidence=[{"field": "work_experience", "quote": "Python at Acme and Other"}])
    report = ResumeParser(llm_extractor=llm, llm_mode="fallback").parse_with_report(text)
    assert report.resume.work_experience[0].company is None
    assert report.unresolved_fields == ["work_experience"]
