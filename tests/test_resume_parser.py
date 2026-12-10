import json
from unittest.mock import Mock

import pytest
import spacy

from app.schemas.parsing import LLMResumeExtraction, ResumeParseResult
from app.schemas.resume import ResumeData
from app.services.analysis_service import analyze_skills
from app.services.jd_parser import JDParser
from app.services.llm_extractor import LLMExtractionError
from app.services.nlp_resume_extractor import SpacyResumeExtractor
from app.services.resume_dates import normalize_resume_date
from app.services.resume_parser import ResumeParser


@pytest.fixture(scope="module")
def parser():
    return ResumeParser()


def test_complete_resume_to_skill_analysis(parser):
    text = """Name: Aye Chan
Email: aye@example.com
Phone: +95 9 123 456 789
Location: Yangon
Title: Mechanical Engineer
Summary
Designs HVAC systems.
Work Experience
Mechanical Engineer at Example Engineering | June 2022 - Present
- Designed HVAC systems with Solid Works.
Engineer at Previous Ltd | 2020 - 2022
- Used AutoCAD.
Education
BEng in Mechanical Engineering | Example University | 2020
Certifications
Safety training
Projects
Factory ventilation redesign
Languages: Burmese, English
https://example.com/portfolio
"""
    report = parser.parse_with_report(text)
    resume = report.resume
    assert resume.candidate.full_name == "Aye Chan"
    assert resume.candidate.email == "aye@example.com"
    assert resume.candidate.phone == "+95 9 123 456 789"
    assert resume.candidate.location == "Yangon"
    assert resume.candidate.professional_title == "Mechanical Engineer"
    assert resume.candidate.summary == "Designs HVAC systems."
    assert len(resume.work_experience) == 2
    current, previous = resume.work_experience
    assert (current.job_title, current.company, current.start_date) == (
        "Mechanical Engineer", "Example Engineering", "2022-06")
    assert current.is_current and current.end_date is None
    assert current.responsibilities == ["Designed HVAC systems with Solid Works."]
    assert current.technologies == ["HVAC", "SOLIDWORKS"]
    assert (previous.start_date, previous.end_date) == ("2020", "2022")
    assert resume.education[0].institution == "Example University"
    assert resume.education[0].field_of_study == "Mechanical Engineering"
    assert resume.education[0].graduation_year == 2020
    assert resume.certifications == ["Safety training"]
    assert resume.projects == ["Factory ventilation redesign"]
    assert resume.languages == ["Burmese", "English"]
    assert str(resume.links[0]) == "https://example.com/portfolio"
    assert not report.llm_used
    assert report.unresolved_fields == []
    assert ResumeParseResult.model_validate_json(report.model_dump_json()) == report
    analysis = analyze_skills(resume, JDParser().parse("Required: HVAC, AutoCAD, Revit"))
    assert analysis.scores.overall_coverage.percentage == 66.67
    assert analysis.skill_gaps.required[0].options[0].normalized_name == "Revit"


def test_multiline_roles_and_dates(parser):
    resume = parser.parse("""Name: Jane Doe
Experience
Nurse
Example Hospital
Jan 2020 – Dec 2022
- Wound Care
Lead Nurse
Another Hospital
2023 to Current
- Patient Assessment
""")
    first, second = resume.work_experience
    assert (first.job_title, first.company) == ("Nurse", "Example Hospital")
    assert first.start_date == "2020-01" and first.end_date == "2022-12"
    assert first.responsibilities == ["Wound Care"]
    assert (second.job_title, second.company, second.is_current) == ("Lead Nurse", "Another Hospital", True)


def test_unknown_sections_stop_extraction(parser):
    resume = parser.parse("Name: Jane Doe\nLanguages: English, Burmese\nHobbies:\nGardening")
    assert resume.languages == ["English", "Burmese"]


def test_no_reference_contact_is_used_as_candidate(parser):
    resume = parser.parse("Skills: Python\nReferences:\nJane Doe\njane@example.com")
    assert resume.candidate.full_name is None
    assert resume.candidate.email is None


def test_entity_pipeline_is_used_for_candidate_name():
    nlp = spacy.blank("en")
    nlp.add_pipe("entity_ruler").add_patterns([{"label": "PERSON", "pattern": "Aye Chan"}])
    extractor = SpacyResumeExtractor(nlp=nlp)
    result = extractor.extract("Contact: Candidate Aye Chan\nSkills: Python")
    assert result.resume.candidate.full_name == "Aye Chan"
    assert not any("heuristic" in warning for warning in result.warnings)


@pytest.mark.parametrize("text", ["", " \n\t"])
def test_empty_text_rejected(parser, text):
    with pytest.raises(ValueError, match="empty"):
        parser.parse(text)


def test_non_string_rejected(parser):
    with pytest.raises(TypeError):
        parser.parse(None)


def test_unstructured_resume_preserves_unknowns_and_skills(parser):
    report = parser.parse_with_report("Skills: Python, JS, JavaScript, Leadership")
    assert report.resume.candidate.full_name is None
    assert report.resume.work_experience == []
    assert [s.normalized_name for s in report.resume.normalized_skills] == ["Python", "JavaScript", "Leadership"]
    assert report.resume.technical_skills == ["Python", "JS"]
    assert "candidate" in report.unresolved_fields


def test_invalid_dates_and_unparsed_sections_are_reported(parser):
    result = parser.parse_with_report("Name: Jane Doe\nExperience\nNurse at Hospital | 2024 - 2020\nEducation\nUnusual qualification")
    assert result.resume.work_experience == []
    assert result.resume.education == []
    assert result.unresolved_fields == ["work_experience", "education"]
    assert any("reversed dates" in warning for warning in result.warnings)


@pytest.mark.parametrize("raw,expected", [
    ("2020", "2020"), ("2020-02", "2020-02"), ("2020-02-29", "2020-02-29"),
    ("Jan 2020", "2020-01"), ("September 2021", "2021-09"),
])
def test_explicit_date_precision(raw, expected):
    assert normalize_resume_date(raw) == expected


@pytest.mark.parametrize("raw", ["yesterday", "Present", "03/04/2020", "2021-02-29", "2020-13", "0000"])
def test_ambiguous_or_invalid_dates_rejected(raw):
    with pytest.raises(ValueError):
        normalize_resume_date(raw)


def extracted_name(name="Jane Doe"):
    return LLMResumeExtraction(resume={"candidate": {"full_name": name}},
                               evidence=[{"field": "candidate", "quote": name}])


def test_llm_fallback_fills_unknown_name_and_normalizes_from_source():
    llm = Mock()
    llm.extract.return_value = extracted_name()
    parser = ResumeParser(llm_extractor=llm, llm_mode="fallback")
    text = "Candidate: Jane Doe\nSkills: Python"
    # The mock exercises orchestration, not the factual accuracy of an LLM.
    result = parser.parse_with_report(text)
    assert result.llm_used and result.resume.candidate.full_name == "Jane Doe"
    assert result.unresolved_fields == []
    assert result.resume.normalized_skills[0].normalized_name == "Python"
    llm.extract.assert_called_once_with(text)


def test_disabled_and_unnecessary_fallback_do_not_call_llm():
    llm = Mock()
    for mode in ("disabled", "fallback"):
        ResumeParser(llm_extractor=llm, llm_mode=mode).parse("Name: Jane Doe\nSkills: Python")
    llm.extract.assert_not_called()


def test_llm_fills_missing_candidate_fields_without_overwriting_local_facts():
    llm = Mock()
    llm.extract.return_value = LLMResumeExtraction(
        resume={"candidate": {"full_name": "Other Name", "location": "Yangon"}},
        evidence=[{"field": "candidate", "quote": "Other Name in Yangon"}],
    )
    result = ResumeParser(llm_extractor=llm, llm_mode="always").parse_with_report(
        "Name: Jane Doe\nSummary\nOther Name in Yangon")
    assert result.resume.candidate.full_name == "Jane Doe"
    assert result.resume.candidate.location == "Yangon"


def test_llm_fallback_structures_unparsed_experience_and_education():
    work = "I was a Nurse at Example Hospital from January 2020 until December 2022 doing Wound Care."
    education = "Studied nursing at Example College graduating in 2019."
    llm = Mock()
    llm.extract.return_value = LLMResumeExtraction(
        resume={"work_experience": [{"job_title": "Nurse", "company": "Example Hospital",
                                     "start_date": "2020-01", "end_date": "2022-12",
                                     "responsibilities": ["Wound Care"]}],
                "education": [{"institution": "Example College", "graduation_year": 2019}]},
        evidence=[{"field": "work_experience", "quote": work},
                  {"field": "education", "quote": education}],
    )
    report = ResumeParser(llm_extractor=llm, llm_mode="fallback").parse_with_report(
        f"Name: Jane Doe\nExperience\n{work}\nEducation\n{education}")
    assert report.llm_used
    # The institution is now known, but no degree was stated by either source.
    assert report.unresolved_fields == ["education"]
    assert report.resume.work_experience[0].company == "Example Hospital"
    assert report.resume.work_experience[0].start_date == "2020-01"
    assert report.resume.education[0].graduation_year == 2019


@pytest.mark.parametrize("error", [LLMExtractionError("timeout"), LLMExtractionError("bad output")])
def test_llm_failure_retains_local_results(error):
    llm = Mock()
    llm.extract.side_effect = error
    result = ResumeParser(llm_extractor=llm, llm_mode="always").parse_with_report("Name: Jane Doe\nSkills: Python")
    assert not result.llm_used
    assert result.resume.candidate.full_name == "Jane Doe"
    assert any("local results retained" in warning for warning in result.warnings)


def test_provider_independent_validation_rejects_unsupported_evidence():
    llm = Mock()
    llm.extract.return_value = extracted_name("Invented Name")
    result = ResumeParser(llm_extractor=llm, llm_mode="always").parse_with_report("Name: Jane Doe")
    assert not result.llm_used
    assert result.resume.candidate.full_name == "Jane Doe"


def test_dependencies_and_input_models_are_not_mutated():
    local = ResumeParseResult(resume=ResumeData(candidate={"full_name": "Jane Doe"}))
    before = local.model_dump()
    extractor = Mock()
    extractor.extract.return_value = local
    ResumeParser(nlp_extractor=extractor).parse("Name: Jane Doe\nSkills: Python")
    assert local.model_dump() == before


@pytest.mark.parametrize("mode", ["fallback", "always", "invalid"])
def test_invalid_or_incomplete_configuration_rejected(mode):
    with pytest.raises(ValueError):
        ResumeParser(llm_mode=mode)


def test_docx_resume_flows_through_parser_and_matcher(tmp_path, parser):
    from docx import Document
    from app.services.file_extractor import extract_text

    path = tmp_path / "resume.docx"
    document = Document()
    document.add_paragraph("Name: Jane Doe")
    document.add_paragraph("Skills: Python, SQL")
    document.save(path)
    resume = parser.parse(extract_text(path))
    analysis = analyze_skills(resume, JDParser().parse("Required: Python, SQL, Docker"))
    assert analysis.scores.overall_skill_score == 66.67


def test_backend_cli_outputs_parsing_and_analysis(tmp_path, capsys, monkeypatch):
    from run import main

    monkeypatch.setenv("RESUME_LLM_MODE", "disabled")
    monkeypatch.delenv("SPACY_MODEL", raising=False)
    resume, job = tmp_path / "resume.txt", tmp_path / "job.txt"
    resume.write_text("Name: Jane Doe\nSkills: Python", encoding="utf-8")
    job.write_text("Required: Python, SQL", encoding="utf-8")
    assert main(["--resume", str(resume), "--job", str(job)]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["parsing"]["resume"]["candidate"]["full_name"] == "Jane Doe"
    assert output["analysis"]["scores"]["overall_skill_score"] == 50
