"""Skill coverage scoring; candidate experience/education scoring is separate."""

from app.schemas.analysis import SkillCoverage, SkillMatchResult, SkillScoreResult, SkillScoreWeights


def _coverage(matched: int, missing: int) -> SkillCoverage:
    total = matched + missing
    return SkillCoverage(matched_count=matched, total_count=total,
                         percentage=round(100 * matched / total, 2) if total else None)


class ScoringEngine:
    def __init__(self, weights: SkillScoreWeights | None = None):
        self.weights = SkillScoreWeights.model_validate(
            weights.model_dump() if weights is not None else {})

    def score(self, matches: SkillMatchResult) -> SkillScoreResult:
        matches = SkillMatchResult.model_validate(matches.model_dump())
        weights = SkillScoreWeights.model_validate(self.weights.model_dump())
        required = _coverage(len(matches.matched_required), len(matches.missing_required))
        preferred = _coverage(len(matches.matched_preferred), len(matches.missing_preferred))
        active_required = weights.required if required.total_count else 0
        active_preferred = weights.preferred if preferred.total_count else 0
        total_weight = active_required + active_preferred
        if not total_weight:
            reason = ("No required or preferred skill requirements were supplied."
                      if not required.total_count and not preferred.total_count
                      else "Available requirement groups have zero configured weight.")
            return SkillScoreResult(required=required, preferred=preferred,
                                    configured_weights=weights, unavailable_reason=reason)

        effective = SkillScoreWeights(required=active_required / total_weight,
                                      preferred=active_preferred / total_weight)
        # Use the original ratios, rather than rounded display percentages.
        overall = sum(100 * group.matched_count / group.total_count * weight
                      for group, weight in ((required, effective.required), (preferred, effective.preferred))
                      if group.total_count)
        return SkillScoreResult(required=required, preferred=preferred,
                                configured_weights=weights, effective_weights=effective,
                                overall_skill_score=round(overall, 2))


def score_skills(matches: SkillMatchResult, *, weights: SkillScoreWeights | None = None) -> SkillScoreResult:
    return ScoringEngine(weights).score(matches)
