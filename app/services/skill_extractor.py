"""Find taxonomy labels in text without assuming the candidate's occupation."""

import re

from app.schemas.skill import NormalizedSkill
from app.services.skill_normalizer import SkillNormalizer, comparison_key, term_pattern


class SkillExtractor:
    """Extract explicit mentions; no inference of proficiency or work experience.

    Fuzzy matching is reserved for isolated labels passed to the normalizer;
    fuzzy matching arbitrary prose would introduce many accidental matches.
    """

    def __init__(self, normalizer: SkillNormalizer | None = None):
        self.normalizer = normalizer if normalizer is not None else SkillNormalizer()
        labels = {label for skill in self.normalizer.taxonomy.skills
                  for label in [skill.name, *skill.aliases]}
        # Longest alternatives first: prefer Node.js over Node at one position.
        ordered = sorted(labels, key=lambda label: (-len(label), label.casefold()))
        self._pattern = re.compile("|".join(term_pattern(label) for label in ordered), re.IGNORECASE)

    def extract(self, text: str) -> list[NormalizedSkill]:
        results = []
        seen = set()
        for match in self._pattern.finditer(text):
            # Restrict ambiguous-term evidence to the same line, within 120
            # characters, so unrelated resume sections do not resolve ambiguity.
            left = max(text.rfind("\n", 0, match.start()) + 1, match.start() - 120)
            newline = text.find("\n", match.end())
            right = min(len(text) if newline < 0 else newline, match.end() + 120)
            skill = self.normalizer.normalize(
                match.group(), context=text[left:right], allow_fuzzy=False,
            )
            if skill is not None and comparison_key(skill.normalized_name) not in seen:
                seen.add(comparison_key(skill.normalized_name))
                results.append(skill)
        return results


def extract_skills(text: str, *, normalizer: SkillNormalizer | None = None) -> list[NormalizedSkill]:
    """Return deduplicated, validated matches in first-mention order."""
    return SkillExtractor(normalizer).extract(text)
