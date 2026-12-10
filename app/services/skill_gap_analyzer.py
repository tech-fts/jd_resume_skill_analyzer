"""Report unmet requirements without redoing matching or calculating scores."""

from app.schemas.analysis import SkillGapReport, SkillMatchResult


class SkillGapAnalyzer:
    def analyze(self, matches: SkillMatchResult) -> SkillGapReport:
        matches = SkillMatchResult.model_validate(matches.model_dump())
        return SkillGapReport(required=matches.missing_required, preferred=matches.missing_preferred)


def analyze_skill_gaps(matches: SkillMatchResult) -> SkillGapReport:
    return SkillGapAnalyzer().analyze(matches)
