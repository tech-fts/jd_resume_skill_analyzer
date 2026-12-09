import json

import pytest

from app.schemas.job import JobData
from app.schemas.skill import NormalizedSkill
from app.services.file_extractor import extract_text
from app.services.jd_parser import JDParser, parse_job_description
from app.services.skill_extractor import SkillExtractor
from app.services.skill_normalizer import SkillNormalizer


@pytest.fixture(scope="module")
def parser():
    return JDParser()


def skills_by_name(job):
    return {skill.normalized_name: skill for skill in job.normalized_skills}


def test_complete_job_description(parser):
    text = """Job Title: Registered Nurse
Company: Example Hospital
Location: Yangon
Employment Type: Full-time
Work Mode: On-site
Job Summary:
Deliver patient-centered care.
Responsibilities:
- Perform Patient Assessment and Wound Care.
Requirements:
- 2-5 years of nursing experience.
- EHR and BLS required.
- Bachelor's degree in Nursing.
Preferred Qualifications:
- Leadership and Project Mgmt.
- ACLS preferred.
Language Requirements:
- English and Burmese.
Apply: https://example.com/careers.
"""
    job = parser.parse(text)
    assert job.job.job_title == "Registered Nurse"
    assert job.job.company == "Example Hospital"
    assert job.job.location == "Yangon"
    assert job.job.employment_type == "Full-time"
    assert job.job.work_mode == "On-site"
    assert job.summary == "Deliver patient-centered care."
    assert job.responsibilities == ["Perform Patient Assessment and Wound Care."]
    skills = skills_by_name(job)
    assert skills["Electronic Health Records"].requirement_level == "required"
    assert skills["Basic Life Support"].skill_type == "certification"
    assert skills["Patient Assessment"].requirement_level == "unspecified"
    assert skills["Leadership"].requirement_level == "preferred"
    assert skills["Project Management"].requirement_level == "preferred"
    assert job.education_requirements == ["Bachelor's degree in Nursing."]
    assert "ACLS preferred." in job.certifications
    assert job.language_requirements[0] == "English and Burmese."
    assert str(job.links[0]) == "https://example.com/careers"
    experience = job.experience_requirements[0]
    assert (experience.min_years, experience.max_years) == (2, 5)
    assert experience.requirement_level == "required"
    assert JobData.model_validate_json(job.model_dump_json()) == job


@pytest.mark.parametrize("resume_text,jd_text,expected", [
    ("JS and Postgres", "Required: JavaScript and PostgreSQL",
     {"JavaScript", "PostgreSQL"}),
    ("Python, FastAPI and Postgre SQL", "Required: Python, FastAPI, PostgreSQL",
     {"Python", "FastAPI", "PostgreSQL"}),
    ("Solid Works and Auto CAD", "Required Skills: SOLIDWORKS and AutoCAD",
     {"SOLIDWORKS", "AutoCAD"}),
    ("MS Excel and Auditing", "Requirements: Microsoft Excel and Financial Auditing",
     {"Microsoft Excel", "Auditing"}),
    ("Wound Care, EHR and BLS", "Required: Wound Care, Electronic Health Records, Basic Life Support",
     {"Wound Care", "Electronic Health Records", "Basic Life Support"}),
    ("SEO and Google AdWords", "Required: Search Engine Optimization and Google Ads",
     {"SEO", "Google Ads"}),
])
def test_resume_and_jd_use_identical_canonical_names(resume_text, jd_text, expected):
    shared = SkillExtractor()
    resume_skills = shared.extract(resume_text)
    job = JDParser(shared).parse(jd_text)
    assert {skill.normalized_name for skill in resume_skills} == expected
    assert {skill.normalized_name for skill in job.normalized_skills} == expected
    for skill in job.normalized_skills:
        assert skill.requirement_level == "required"
        resume_skill = next(s for s in resume_skills if s.normalized_name == skill.normalized_name)
        assert skill.category == resume_skill.category
        assert skill.skill_type == resume_skill.skill_type


def test_custom_taxonomy_shared_between_both_inputs(tmp_path):
    path = tmp_path / "taxonomy.json"
    path.write_text(json.dumps({"version": 1, "skills": [{
        "name": "Marine Navigation", "aliases": ["Ship Navigation"],
        "category": "Maritime", "skill_type": "technical",
    }]}))
    shared = SkillExtractor(SkillNormalizer(path))
    assert shared.extract("Ship Navigation")[0].normalized_name == "Marine Navigation"
    job = JDParser(shared).parse("Required: Marine Navigation")
    assert job.normalized_skills[0].normalized_name == "Marine Navigation"
    assert job.normalized_skills[0].category == "Maritime"


@pytest.mark.parametrize("text,expected", [
    ("Skills: Python, Docker", {"Python": "unspecified", "Docker": "unspecified"}),
    ("Required: Python; Docker preferred", {"Python": "required", "Docker": "preferred"}),
    ("Requirements: Python required, Docker preferred", {"Python": "required", "Docker": "preferred"}),
    ("Skills: Python required and Docker preferred", {"Python": "required", "Docker": "preferred"}),
    ("Required: Python and Docker preferred", {"Python": "preferred", "Docker": "preferred"}),
    ("Requirements: Python not required; Docker mandatory", {"Python": "not_required", "Docker": "required"}),
    ("Optional Skills: Python", {"Python": "not_required"}),
    ("Requirements: No experience with Python is required", {"Python": "not_required"}),
    ("Requirements: Python required but Docker optional", {"Python": "required", "Docker": "not_required"}),
    ("Requirements: Python not needed", {"Python": "not_required"}),
    ("Requirements: Must not use Python", {"Python": "unspecified"}),
])
def test_requirement_scope_and_negation(parser, text, expected):
    assert {s.normalized_name: s.requirement_level for s in parser.parse(text).normalized_skills} == expected


def test_duplicate_skills_merge_evidence_and_priorities(parser):
    job = parser.parse("Preferred: ReactJS\nRequirements: React required\nResponsibilities: Use React.js.")
    assert len(job.normalized_skills) == 1
    skill = job.normalized_skills[0]
    assert skill.normalized_name == "React"
    assert skill.original_name == "ReactJS"
    assert skill.requirement_level == "required"
    assert skill.evidence == ["preferred: ReactJS", "required: React required", "responsibilities: Use React.js."]


def test_conflicting_requirement_remains_unspecified(parser):
    job = parser.parse("Required: Python\nNot Required: Python")
    skill = job.normalized_skills[0]
    assert skill.requirement_level == "unspecified"
    assert skill.evidence == ["required: Python", "not_required: Python"]


@pytest.mark.parametrize("phrase,minimum,maximum", [
    ("3+ years of experience", 3, None),
    ("at least 2 years of experience", 2, None),
    ("minimum of 1.5 years of experience", 1.5, None),
    ("3–5 years of experience", 3, 5),
    ("2 to 4 yrs experience", 2, 4),
    ("up to 5 years of experience", None, 5),
    ("at most 4 years of experience", None, 4),
])
def test_numeric_experience_formats(parser, phrase, minimum, maximum):
    requirement = parser.parse(f"Requirements: {phrase}").experience_requirements[0]
    assert requirement.min_years == minimum
    assert requirement.max_years == maximum
    assert requirement.evidence == phrase


@pytest.mark.parametrize("text", [
    "Requirements: No experience required.",
    "Requirements: 5-3 years of experience.",
    "Requirements: Established 20 years ago.",
])
def test_no_invented_experience_bounds(parser, text):
    job = parser.parse(text)
    assert job.experience_requirements == []
    assert job.requirements


def test_preferred_experience_is_not_required(parser):
    requirement = parser.parse("Preferred: At least 3 years of experience").experience_requirements[0]
    assert requirement.requirement_level == "preferred"


def test_heading_boundaries_and_benefits_do_not_add_requirements(parser):
    job = parser.parse("Requirements:\nPython\nBenefits:\nDocker training\nOther Details:\nSQL training")
    assert [skill.normalized_name for skill in job.normalized_skills] == ["Python"]


def test_unusual_formatting_and_partial_metadata(parser):
    job = parser.parse("\r\n## Mechanical Engineer\r\n**Location:**  Yangon\r\n"
                       "### Required Skills\r\n• Solid   Works\r\n1. Auto CAD\r\n")
    assert job.job.job_title == "Mechanical Engineer"
    assert job.job.location == "Yangon"
    assert job.job.company is None
    assert [skill.normalized_name for skill in job.normalized_skills] == ["SOLIDWORKS", "AutoCAD"]
    assert all(skill.requirement_level == "required" for skill in job.normalized_skills)


def test_explicit_title_overrides_title_heuristic(parser):
    job = parser.parse("Careers at Example\nJob Title: Nurse\nRequirements: Wound Care")
    assert job.job.job_title == "Nurse"


def test_unstructured_list_is_not_a_title(parser):
    job = parser.parse("Python, Docker")
    assert job.job.job_title is None
    assert len(job.normalized_skills) == 2
    assert all(skill.requirement_level == "unspecified" for skill in job.normalized_skills)


def test_unknown_skill_and_unknown_metadata_remain_partial(parser):
    job = parser.parse("Requirements: Advanced Unlisted Practice\nNo numeric experience information.")
    assert job.job.job_title is None
    assert job.normalized_skills == []
    assert "Advanced Unlisted Practice" in job.requirements


@pytest.mark.parametrize("text", ["", "  \r\n \t", "\x00"])
def test_empty_text_rejected(parser, text):
    with pytest.raises(ValueError, match="empty"):
        parser.parse(text)


def test_non_string_rejected(parser):
    with pytest.raises(TypeError, match="string"):
        parser.parse(None)


def test_injected_extractor_contract():
    class CustomExtractor:
        def extract(self, text):
            return [NormalizedSkill(
                original_name="Custom", normalized_name="Custom Practice",
                category="Custom Domain", skill_type="technical",
                confidence=1, match_method="alias",
            )]

    job = parse_job_description("Requirements: Custom", skill_extractor=CustomExtractor())
    assert job.normalized_skills[0].normalized_name == "Custom Practice"


def test_docx_to_validated_job_data(tmp_path):
    from docx import Document

    path = tmp_path / "job.docx"
    document = Document()
    document.add_paragraph("Job Title: Accountant")
    document.add_paragraph("Requirements:")
    document.add_paragraph("MS Excel and Financial Reporting")
    document.save(path)
    job = parse_job_description(extract_text(path))
    assert job.job.job_title == "Accountant"
    assert [skill.normalized_name for skill in job.normalized_skills] == ["Microsoft Excel", "Financial Reporting"]


def test_required_skill_is_not_downgraded_by_another_skills_plus_wording(parser):
    job = parser.parse("Requirements: Python required, Docker would be a plus")
    assert {s.normalized_name: s.requirement_level for s in job.normalized_skills} == {
        "Python": "required", "Docker": "preferred",
    }


def test_abbreviated_years_with_period(parser):
    job = parser.parse("Requirements: 3 yrs. experience with Python")
    assert job.experience_requirements[0].min_years == 3


@pytest.mark.parametrize("text,expected", [
    ("Required: AutoCAD or Revit", [["AutoCAD", "Revit"]]),
    ("Required: AutoCAD, Revit, or SOLIDWORKS", [["AutoCAD", "Revit", "SOLIDWORKS"]]),
    ("Preferred: EHR or Microsoft Excel", [["Electronic Health Records", "Microsoft Excel"]]),
])
def test_simple_alternative_groups(parser, text, expected):
    job = parser.parse(text)
    assert [group.options for group in job.skill_requirement_groups] == expected
    assert job.parsing_notes == []


@pytest.mark.parametrize("text", ["Required: AutoCAD or Revit and HVAC", "Required: AutoCAD or equivalent"])
def test_complex_or_unknown_alternatives_need_review(parser, text):
    job = parser.parse(text)
    assert job.parsing_notes
    assert all(group.requirement_level == "unspecified" for group in job.skill_requirement_groups)
