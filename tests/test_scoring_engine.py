import pytest

from app.schemas.analysis import SkillAnalysisResult, SkillScoreWeights
from app.services.analysis_service import analyze_skills
from app.services.jd_parser import JDParser
from app.services.scoring_engine import ScoringEngine, score_skills
from app.services.skill_matcher import match_skills


def test_nursing_coverage_and_weighted_score(resume_factory, job_factory):
    resume = resume_factory(["Patient Assessment", "Wound Care", "EHR", "Leadership", "Patient Education"])
    job = job_factory(required=["Patient Assessment", "Wound Care", "EHR", "Infection Control"],
                      preferred=["Leadership", "BLS"])
    analysis = analyze_skills(resume, job)
    assert analysis.scores.required.percentage == 75
    assert analysis.scores.preferred.percentage == 50
    assert analysis.scores.overall_skill_score == 70
    assert analysis.scores.effective_weights == SkillScoreWeights()
    assert SkillAnalysisResult.model_validate_json(analysis.model_dump_json()) == analysis


def test_eighty_and_fifty_percent_gives_seventy_four(resume_factory, job_factory):
    job = job_factory(required=["Auditing", "Financial Reporting", "Bookkeeping", "IFRS", "GAAP"],
                      preferred=["MS Excel", "QuickBooks"])
    resume = resume_factory(["Auditing", "Financial Reporting", "Bookkeeping", "IFRS", "MS Excel"])
    scores = score_skills(match_skills(resume, job))
    assert scores.required.percentage == 80
    assert scores.preferred.percentage == 50
    assert scores.overall_skill_score == 74


@pytest.mark.parametrize("required,preferred,effective", [
    (["Wound Care"], [], (1, 0)), ([], ["Leadership"], (0, 1)),
])
def test_absent_group_reweights_remaining_group(resume_factory, job_factory, required, preferred, effective):
    scores = analyze_skills(resume_factory(required + preferred),
                            job_factory(required=required, preferred=preferred)).scores
    assert scores.overall_skill_score == 100
    assert (scores.effective_weights.required, scores.effective_weights.preferred) == effective
    absent = scores.preferred if required else scores.required
    assert absent.percentage is None


def test_no_scorable_requirements_returns_unavailable(resume_factory, job_factory):
    scores = analyze_skills(resume_factory(["Leadership"]),
                            job_factory(unspecified=["Leadership"], not_required=["BLS"])).scores
    assert scores.overall_skill_score is None
    assert scores.required.percentage is None
    assert scores.preferred.percentage is None
    assert scores.effective_weights is None
    assert scores.unavailable_reason


def test_empty_candidate_has_zero_coverage(resume_factory, job_factory):
    scores = analyze_skills(resume_factory(), job_factory(required=["Wound Care"], preferred=["Leadership"])).scores
    assert scores.required.percentage == 0
    assert scores.preferred.percentage == 0
    assert scores.overall_skill_score == 0


def test_extra_skills_do_not_change_scores(resume_factory, job_factory):
    job = job_factory(required=["Wound Care", "Patient Assessment"])
    basic = analyze_skills(resume_factory(["Wound Care"]), job)
    extra = analyze_skills(resume_factory(["Wound Care", "Python", "Leadership", "SQL"]), job)
    assert basic.scores == extra.scores
    assert len(extra.matches.extra_skills) == 3


def test_configurable_weights(resume_factory, job_factory):
    matches = match_skills(resume_factory(["Wound Care"]),
                           job_factory(required=["Wound Care"], preferred=["Leadership"]))
    assert score_skills(matches, weights=SkillScoreWeights(required=0.6, preferred=0.4)).overall_skill_score == 60


def test_zero_weight_on_only_available_group_returns_unavailable(resume_factory, job_factory):
    matches = match_skills(resume_factory(["Wound Care"]), job_factory(required=["Wound Care"]))
    scores = score_skills(matches, weights=SkillScoreWeights(required=0, preferred=1))
    assert scores.overall_skill_score is None
    assert "zero" in scores.unavailable_reason


def test_round_only_after_weighting(resume_factory, job_factory):
    matches = match_skills(resume_factory(["Wound Care", "Leadership"]),
                           job_factory(required=["Wound Care", "Patient Assessment", "EHR"], preferred=["Leadership"]))
    scores = score_skills(matches, weights=SkillScoreWeights(required=0.5, preferred=0.5))
    assert scores.required.percentage == 33.33
    assert scores.overall_skill_score == 66.67


def test_alternative_does_not_penalize_missing_other_option(resume_factory):
    analysis = analyze_skills(resume_factory(["AutoCAD"]), JDParser().parse("Required: AutoCAD or Revit"))
    assert analysis.scores.required.total_count == 1
    assert analysis.scores.overall_skill_score == 100


def test_service_accepts_independent_matching_and_scoring_implementations(resume_factory, job_factory):
    from unittest.mock import Mock

    resume, job = resume_factory(), job_factory()
    result = match_skills(resume, job)
    scores = score_skills(result)
    matcher, scorer = Mock(), Mock()
    matcher.match.return_value = result
    scorer.score.return_value = scores
    assert analyze_skills(resume, job, matcher=matcher, scorer=scorer).scores == scores
    matcher.match.assert_called_once_with(resume, job)
    scorer.score.assert_called_once_with(result)


def test_score_does_not_mutate_matches_or_weights(resume_factory, job_factory):
    matches = match_skills(resume_factory(["Wound Care"]), job_factory(required=["Wound Care"]))
    weights = SkillScoreWeights()
    before = matches.model_dump(), weights.model_dump()
    ScoringEngine(weights).score(matches)
    assert (matches.model_dump(), weights.model_dump()) == before


@pytest.mark.parametrize("resume_text,jd_text", [
    ("Wound Care and EHR", "Required: Wound Care and Electronic Health Records"),
    ("Financial Reporting and MS Excel", "Required: Financial Reporting and Microsoft Excel"),
    ("Solid Works and Auto CAD", "Required: SOLIDWORKS and AutoCAD"),
    ("SEO and Google AdWords", "Required: Search Engine Optimization and Google Ads"),
    ("JS and Postgres", "Required: JavaScript and PostgreSQL"),
])
def test_docx_inputs_to_complete_skill_analysis(tmp_path, resume_text, jd_text):
    from docx import Document

    from app.schemas.resume import ResumeData
    from app.services.file_extractor import extract_text
    from app.services.skill_extractor import SkillExtractor

    paths = []
    for name, text in (("resume.docx", resume_text), ("job.docx", jd_text)):
        path = tmp_path / name
        document = Document()
        document.add_paragraph(text)
        document.save(path)
        paths.append(path)
    shared = SkillExtractor()
    # This builds the skills portion only; the full resume parser is still pending.
    resume = ResumeData(normalized_skills=shared.extract(extract_text(paths[0])))
    job = JDParser(shared).parse(extract_text(paths[1]))
    assert analyze_skills(resume, job).scores.overall_skill_score == 100


def test_overall_coverage_is_distinct_from_weighted_score(resume_factory, job_factory):
    scores = analyze_skills(
        resume_factory(["Python"]),
        job_factory(required=["Python"], preferred=["SQL", "Docker", "Leadership"]),
    ).scores
    assert scores.overall_skill_score == 80
    assert scores.overall_coverage.matched_count == 1
    assert scores.overall_coverage.total_count == 4
    assert scores.overall_coverage.percentage == 25
    assert scores.overall_coverage.missing_count == 3
    assert scores.overall_coverage.gap_percentage == 75


@pytest.mark.parametrize("candidate,required,matched,missing,percentage,gap", [
    ([], [], 0, 0, None, None),
    ([], ["Python"], 0, 1, 0, 100),
    (["Python"], ["Python"], 1, 0, 100, 0),
    (["Python"], ["Python", "SQL", "Docker"], 1, 2, 33.33, 66.67),
])
def test_coverage_and_gap_boundaries(resume_factory, job_factory, candidate, required,
                                     matched, missing, percentage, gap):
    scores = analyze_skills(resume_factory(candidate), job_factory(required=required)).scores
    coverage = scores.overall_coverage
    assert coverage.matched_count == matched
    assert coverage.missing_count == missing
    assert coverage.percentage == percentage
    assert coverage.gap_percentage == gap


def test_zero_weight_does_not_hide_skill_gaps(resume_factory, job_factory):
    result = analyze_skills(
        resume_factory(), job_factory(required=["Python"]),
        scorer=ScoringEngine(SkillScoreWeights(required=0, preferred=1)),
    )
    assert result.scores.overall_skill_score is None
    assert result.scores.overall_coverage.gap_percentage == 100
    assert len(result.skill_gaps.required) == 1
