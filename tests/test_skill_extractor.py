import json

import pytest

from app.schemas.resume import ResumeData
from app.services.skill_extractor import SkillExtractor, extract_skills
from app.services.skill_normalizer import SkillNormalizer


@pytest.fixture(scope="module")
def extractor():
    return SkillExtractor()


@pytest.mark.parametrize("text,expected", [
    ("Python Developer: Python, FastAPI, PostgreSQL and Docker.",
     ["Python", "FastAPI", "PostgreSQL", "Docker"]),
    ("Mechanical Engineer: Solid Works, Auto CAD, HVAC, FEA.",
     ["SOLIDWORKS", "AutoCAD", "HVAC", "Finite Element Analysis"]),
    ("Accountant: MS Excel, Financial Reporting, Auditing and IFRS.",
     ["Microsoft Excel", "Financial Reporting", "Auditing", "IFRS"]),
    ("Nurse: Patient Assessment, Wound Care, EHR and BLS.",
     ["Patient Assessment", "Wound Care", "Electronic Health Records", "Basic Life Support"]),
    ("Marketing Manager: SEO, Google Ads, Market Research and Leadership.",
     ["SEO", "Google Ads", "Market Research", "Leadership"]),
    ("HR: Recruitment, Payroll, Employee Relations.",
     ["Recruitment", "Payroll", "Employee Relations"]),
    ("Electrical Engineer: PLC, SCADA and Circuit Design.",
     ["PLC", "SCADA", "Circuit Design"]),
    ("Embedded Systems: STM32, FreeRTOS, UART, Embedded C.",
     ["STM32", "FreeRTOS", "UART", "Embedded C"]),
    ("Civil Engineer: Structural Design, BIM, ETABS.",
     ["Structural Design", "BIM", "ETABS"]),
    ("Automotive Engineer: Vehicle Diagnostics and CAN Bus.",
     ["Vehicle Diagnostics", "CAN Bus"]),
    ("Project Manager: Project Mgmt, Agile, Scrum and Risk Management.",
     ["Project Management", "Agile", "Scrum", "Risk Management"]),
    ("Farmer: Crop Management and Soil Analysis.", ["Crop Management", "Soil Analysis"]),
])
def test_multiple_professions_share_the_same_extractor(extractor, text, expected):
    assert [skill.normalized_name for skill in extractor.extract(text)] == expected


def test_categories_types_and_serialization(extractor):
    skills = extractor.extract("Wound Care, BLS, EHR, HIPAA, Leadership, Project Mgmt")
    assert {skill.skill_type for skill in skills} == {
        "technical", "certification", "tool", "industry_knowledge", "soft", "professional_competency",
    }
    resume = ResumeData(normalized_skills=skills)
    payload = json.loads(resume.model_dump_json())
    assert payload["normalized_skills"][0]["category"] == "Healthcare"


def test_deduplication_preserves_first_mention(extractor):
    matches = extractor.extract("JS, Python, JavaScript, Python 3, ReactJS, React.")
    assert [skill.normalized_name for skill in matches] == ["JavaScript", "Python", "React"]
    assert matches[0].original_name == "JS"


def test_boundaries_and_punctuation(extractor):
    matches = extractor.extract("C++, C#, JavaScript; PostgreSQL. Not JavaScripted or Pythonic.")
    assert [skill.normalized_name for skill in matches] == ["C++", "C#", "JavaScript", "PostgreSQL"]


def test_whitespace_and_longest_alias(extractor):
    matches = extractor.extract("Node.js; Solid   Works; Python\nProgramming.")
    assert [skill.normalized_name for skill in matches] == ["Node.js", "SOLIDWORKS", "Python"]
    assert matches[-1].original_name == "Python\nProgramming"


def test_ambiguous_terms_need_local_context(extractor):
    assert extractor.extract("Go to the next page. Grade C. I excel at work. Node in a diagram.") == []
    assert extractor.extract("I excel at leadership skills.")[0].normalized_name == "Leadership"
    assert all(skill.normalized_name != "Microsoft Excel"
               for skill in extractor.extract("I excel at leadership skills."))
    matches = extractor.extract("Programming languages: C, R, Go. JavaScript backend: Node.")
    assert [skill.normalized_name for skill in matches] == ["C", "R", "Go", "JavaScript", "Node.js"]
    assert extractor.extract("Programming\nGo to the next page.") == []


def test_unknowns_and_typos_are_not_fuzzy_matched_in_prose(extractor):
    assert extractor.extract("Unlisted expertise in PostgreSQ and Pythonic tools.") == []
    assert extractor.extract("") == []
    assert extractor.extract("  \n  ") == []


def test_new_domain_requires_no_extractor_changes(tmp_path):
    path = tmp_path / "taxonomy.json"
    path.write_text(json.dumps({"version": 1, "skills": [{
        "name": "Marine Navigation", "aliases": ["Ship Navigation"],
        "category": "Maritime", "skill_type": "technical",
    }]}))
    matches = extract_skills("Experienced in Ship Navigation.", normalizer=SkillNormalizer(path))
    assert len(matches) == 1
    assert matches[0].normalized_name == "Marine Navigation"
    assert matches[0].category == "Maritime"


def test_title_alone_does_not_imply_unmentioned_skills(extractor):
    assert extractor.extract("Experienced Nurse and Mechanical Engineer") == []
