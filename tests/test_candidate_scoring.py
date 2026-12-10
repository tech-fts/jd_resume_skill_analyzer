from datetime import date

from app.schemas.resume import ResumeData
from app.services.analysis_service import analyze_candidate
from app.services.candidate_scoring import score_experience, score_education
from app.services.jd_parser import JDParser
from app.services.ranking_engine import rank_candidates


def test_overlapping_jobs_are_not_double_counted():
    resume = ResumeData(work_experience=[
        {"start_date": "2020-01-01", "end_date": "2022-01-01"},
        {"start_date": "2021-01-01", "end_date": "2023-01-01"}])
    job = JDParser().parse("Requirements: 4 years of experience")
    result = score_experience(resume, job, as_of=date(2025, 1, 1))
    assert result.score == 0
    assert result.checks[0].status == "not_met"


def test_partial_dates_and_missing_dates_stay_unknown():
    job = JDParser().parse("Requirements: 2 years of experience")
    for experiences in [[], [{"start_date": "2020", "end_date": "2022"}], [{"job_title": "Engineer"}]]:
        result = score_experience(ResumeData(work_experience=experiences), job, as_of=date(2025, 1, 1))
        assert result.score is None
        assert result.checks[0].status == "unknown"


def test_current_job_uses_fixed_as_of():
    resume = ResumeData(work_experience=[{"start_date": "2020-01-01", "is_current": True}])
    job = JDParser().parse("Requirements: 3 years of experience")
    assert score_experience(resume, job, as_of=date(2024, 1, 1)).score == 100
    assert score_experience(resume, job, as_of=date(2021, 1, 1)).score == 0


def test_exact_calendar_anniversary_meets_year_requirement():
    resume = ResumeData(work_experience=[{"start_date": "2021-01-01", "is_current": True}])
    job = JDParser().parse("Requirements: 3 years of experience")
    assert score_experience(resume, job, as_of=date(2024, 1, 1)).score == 100


def test_total_employment_does_not_prove_specific_experience():
    resume = ResumeData(work_experience=[{"start_date": "2010-01-01", "is_current": True}])
    job = JDParser().parse("Requirements: 3 years of experience with Python")
    assert score_experience(resume, job, as_of=date(2025, 1, 1)).score is None


def test_education_matches_degree_and_field():
    job = JDParser().parse("Education: Bachelor's degree in Computer Science")
    resume = ResumeData(education=[{"degree": "MSc", "field_of_study": "Computer Science"}])
    assert score_education(resume, job).score == 100
    resume.education[0].field_of_study = "Mechanical Engineering"
    assert score_education(resume, job).score == 0
    resume.education[0].field_of_study = None
    assert score_education(resume, job).score is None
    assert score_education(ResumeData(), job).score is None


def test_degree_equivalents_need_review():
    job = JDParser().parse("Education: Bachelor's degree or equivalent experience")
    assert score_education(ResumeData(), job).checks[0].status == "unknown"


def test_preferred_degree_is_not_a_required_education_check():
    job = JDParser().parse("Preferred Qualifications:\nBachelor's degree in Computer Science")
    result = score_education(ResumeData(), job)
    assert result.score is None
    assert result.checks == []


def test_required_field_with_trailing_priority_word():
    job = JDParser().parse("Requirements: Bachelor's degree in Computer Science required")
    resume = ResumeData(education=[{"degree": "BSc", "field_of_study": "Computer Science"}])
    assert score_education(resume, job).score == 100


def test_unavailable_dimensions_do_not_become_zero(resume_factory, job_factory):
    result = analyze_candidate(resume_factory(["Python"]), job_factory(required=["Python"]))
    assert result.overall_score == 100
    assert result.effective_weights == {"skills": 1}


def test_ranking_ties_and_unavailable_scores(resume_factory, job_factory):
    job = job_factory(required=["Python"])
    result = rank_candidates({"b": resume_factory(["Python"]), "a": resume_factory(["Python"]),
                              "c": resume_factory([])}, job)
    assert [(item.resume_id, item.rank) for item in result] == [("a", 1), ("b", 1), ("c", 3)]
    result = rank_candidates({"a": resume_factory([])}, job_factory())
    assert result[0].rank is None


def test_generic_job_skills_have_explicit_unweighted_coverage(resume_factory):
    job = JDParser().parse("Skills: Python, SQL, Docker")
    result = analyze_candidate(resume_factory(["Python", "SQL"]), job)
    assert result.overall_score == 66.67
    assert result.skill_score_basis == "unweighted_mentions"
    assert result.unweighted_skill_coverage.percentage == 66.67
    assert result.skills.scores.overall_skill_score is None
    assert result.skills.matches.missing_required == []


def test_complex_alternatives_do_not_get_a_fallback_score(resume_factory):
    job = JDParser().parse("Required: Python or SQL and Docker")
    result = analyze_candidate(resume_factory(["Python"]), job)
    assert result.overall_score is None
    assert result.skill_score_basis == "unavailable"
