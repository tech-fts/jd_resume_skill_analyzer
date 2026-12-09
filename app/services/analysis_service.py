"""Compose matching and skill scoring without coupling their implementations."""

from typing import Protocol

from app.schemas.analysis import SkillAnalysisResult, SkillMatchResult, SkillScoreResult
from app.schemas.job import JobData
from app.schemas.resume import ResumeData
from app.services.scoring_engine import ScoringEngine
from app.services.skill_matcher import SkillMatcher


class Matcher(Protocol):
    def match(self, resume: ResumeData, job: JobData) -> SkillMatchResult: ...


class Scorer(Protocol):
    def score(self, matches: SkillMatchResult) -> SkillScoreResult: ...


def analyze_skills(resume: ResumeData, job: JobData, *, matcher: Matcher | None = None,
                   scorer: Scorer | None = None) -> SkillAnalysisResult:
    matches = (matcher if matcher is not None else SkillMatcher()).match(resume, job)
    scores = (scorer if scorer is not None else ScoringEngine()).score(matches)
    return SkillAnalysisResult(matches=matches, scores=scores)
