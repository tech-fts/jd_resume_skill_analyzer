"""Compose matching, scoring, and gap reporting through independent interfaces."""

from typing import Protocol
from datetime import date

from app.schemas.analysis import SkillAnalysisResult, SkillCoverage, SkillGapReport, SkillMatchResult, SkillScoreResult
from app.schemas.job import JobData
from app.schemas.resume import ResumeData
from app.services.scoring_engine import ScoringEngine
from app.services.skill_gap_analyzer import SkillGapAnalyzer
from app.services.skill_matcher import SkillMatcher
from app.schemas.candidate_analysis import CandidateAnalysis
from app.services.candidate_scoring import score_education, score_experience


class Matcher(Protocol):
    def match(self, resume: ResumeData, job: JobData) -> SkillMatchResult: ...


class Scorer(Protocol):
    def score(self, matches: SkillMatchResult) -> SkillScoreResult: ...


class GapAnalyzer(Protocol):
    def analyze(self, matches: SkillMatchResult) -> SkillGapReport: ...


def analyze_skills(resume: ResumeData, job: JobData, *, matcher: Matcher | None = None,
                   scorer: Scorer | None = None,
                   gap_analyzer: GapAnalyzer | None = None) -> SkillAnalysisResult:
    matches = (matcher if matcher is not None else SkillMatcher()).match(resume, job)
    scores = (scorer if scorer is not None else ScoringEngine()).score(matches)
    gaps = (gap_analyzer if gap_analyzer is not None else SkillGapAnalyzer()).analyze(matches)
    return SkillAnalysisResult(matches=matches, scores=scores, skill_gaps=gaps)


def analyze_candidate(resume: ResumeData, job: JobData, *, as_of: date | None = None) -> CandidateAnalysis:
    """Use 70/20/10 weights for available skill, experience, and education scores."""
    skills = analyze_skills(resume, job)
    skill_score = skills.scores.overall_skill_score
    basis = "weighted_requirements" if skill_score is not None else "unavailable"
    mentions = None
    notes = ["Scores describe recorded evidence, not a hiring decision."]
    if (skill_score is None and skills.matches.unspecified
            and all(len(item.options) == 1 for item in skills.matches.unspecified)
            and not any(note.startswith(("Review alternative", "Conflicting priorities"))
                        for note in skills.matches.review_notes)):
        mentions = SkillCoverage.from_counts(sum(item.is_matched for item in skills.matches.unspecified),
                                              len(skills.matches.unspecified))
        skill_score = mentions.percentage
        basis = "unweighted_mentions"
        notes.append("No required or preferred skill priorities were stated. Skill score uses unweighted mention coverage.")
    experience = score_experience(resume, job, as_of=as_of or date.today())
    education = score_education(resume, job)
    values = {"skills": skill_score,
              "experience": experience.score, "education": education.score}
    weights = {"skills": 0.7, "experience": 0.2, "education": 0.1}
    active = {key: weight for key, weight in weights.items() if values[key] is not None}
    total = sum(active.values())
    effective = {key: weight / total for key, weight in active.items()} if total else {}
    overall = round(sum(values[key] * weight for key, weight in effective.items()), 2) if effective else None
    for key, value in values.items():
        if value is None:
            notes.append(f"{key.capitalize()} score unavailable; excluded from the overall score.")
    return CandidateAnalysis(skills=skills, experience=experience, education=education,
                             skill_score_basis=basis, unweighted_skill_coverage=mentions,
                             overall_score=overall, effective_weights=effective, notes=notes)
