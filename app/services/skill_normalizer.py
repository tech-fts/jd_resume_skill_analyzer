"""Occupation-independent matching against a validated, external JSON taxonomy."""

import json
import re
import unicodedata
from collections.abc import Iterable
from pathlib import Path

from pydantic import Field, model_validator
from rapidfuzz.fuzz import ratio

from app.schemas.common import NonEmptyText, SchemaModel
from app.schemas.skill import NormalizedSkill, SkillNormalizationResult, SkillType


DEFAULT_TAXONOMY_PATH = Path(__file__).resolve().parents[2] / "data/skills/skill_taxonomy.json"


def comparison_key(text: str) -> str:
    """Normalize typography, whitespace, and case without losing C++/C# syntax."""
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def term_pattern(term: str) -> str:
    """Match complete labels, allowing variable whitespace and retaining punctuation."""
    body = r"\s+".join(re.escape(part) for part in term.split())
    return rf"(?<![\w+#]){body}(?![\w+#])"


class SkillDefinition(SchemaModel):
    name: NonEmptyText
    category: NonEmptyText
    subcategory: NonEmptyText | None = None
    skill_type: SkillType
    aliases: list[NonEmptyText] = Field(default_factory=list)
    ambiguous_aliases: list[NonEmptyText] = Field(default_factory=list)
    context_terms: list[NonEmptyText] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_ambiguity_rules(self):
        labels = {comparison_key(term) for term in [self.name, *self.aliases]}
        if any(comparison_key(term) not in labels for term in self.ambiguous_aliases):
            raise ValueError("ambiguous_aliases must be canonical names or aliases")
        if self.ambiguous_aliases and not self.context_terms:
            raise ValueError("ambiguous aliases require context_terms")
        return self


class SkillTaxonomy(SchemaModel):
    version: int = Field(ge=1, strict=True)
    skills: list[SkillDefinition] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_canonical_names(self):
        names = [comparison_key(skill.name) for skill in self.skills]
        if len(names) != len(set(names)):
            raise ValueError("canonical skill names must be unique")
        return self


class SkillNormalizer:
    """Exact/alias matching, then optional conservative fuzzy label matching.

    Scores describe string similarity, not a probability of candidate proficiency.
    Unknown, ambiguous, and low-confidence labels return None.
    """

    def __init__(
        self,
        taxonomy_path: str | Path = DEFAULT_TAXONOMY_PATH,
        *,
        fuzzy_threshold: float = 90,
        ambiguity_margin: float = 5,
    ):
        if not 0 <= fuzzy_threshold <= 100 or not 0 <= ambiguity_margin <= 100:
            raise ValueError("threshold and margin must be between 0 and 100")
        with Path(taxonomy_path).open(encoding="utf-8") as stream:
            self.taxonomy = SkillTaxonomy.model_validate(json.load(stream))
        self.fuzzy_threshold = fuzzy_threshold
        self.ambiguity_margin = ambiguity_margin
        self._index: dict[str, list[tuple[SkillDefinition, str]]] = {}
        for skill in self.taxonomy.skills:
            for label in [skill.name, *skill.aliases]:
                key = comparison_key(label)
                entries = self._index.setdefault(key, [])
                if not any(entry[0].name == skill.name for entry in entries):
                    entries.append((skill, label))

    @staticmethod
    def _context_allows(skill: SkillDefinition, label: str, context: str | None) -> bool:
        if comparison_key(label) not in {comparison_key(a) for a in skill.ambiguous_aliases}:
            return True
        if not context:
            return False
        return any(re.search(term_pattern(term), context, re.IGNORECASE)
                   for term in skill.context_terms)

    @staticmethod
    def _result(original: str, skill: SkillDefinition, score: float, method: str) -> NormalizedSkill:
        return NormalizedSkill(
            original_name=original.strip(), normalized_name=skill.name,
            category=skill.category, subcategory=skill.subcategory,
            skill_type=skill.skill_type, confidence=score, match_method=method,
        )

    def normalize(
        self, name: str, *, category: str | None = None,
        context: str | None = None, allow_fuzzy: bool = True,
    ) -> NormalizedSkill | None:
        if not isinstance(name, str):
            raise TypeError("skill name must be a string")
        key = comparison_key(name)
        if not key:
            return None

        def eligible(skill, label):
            return ((category is None or comparison_key(skill.category) == comparison_key(category))
                    and self._context_allows(skill, label, context))

        exact_entries = self._index.get(key, [])
        matches = [(skill, label) for skill, label in exact_entries if eligible(skill, label)]
        if len(matches) == 1:
            skill, _ = matches[0]
            method = "exact" if key == comparison_key(skill.name) else "alias"
            return self._result(name, skill, 1.0, method)
        if exact_entries or not allow_fuzzy:
            return None

        # Short acronyms are too easy to confuse. Never use substring/partial
        # similarity; compare complete skill labels with the same token count.
        if sum(char.isalnum() for char in key) < 5:
            return None
        scores: dict[str, tuple[float, SkillDefinition]] = {}
        for candidate, entries in self._index.items():
            if len(candidate.split()) != len(key.split()):
                continue
            if sum(char.isalnum() for char in candidate) < 5:
                continue
            score = ratio(key, candidate)
            for skill, label in entries:
                if eligible(skill, label) and score > scores.get(skill.name, (-1,))[0]:
                    scores[skill.name] = (score, skill)
        ranked = sorted(scores.values(), key=lambda item: item[0], reverse=True)
        if not ranked or ranked[0][0] < self.fuzzy_threshold:
            return None
        if len(ranked) > 1 and ranked[0][0] - ranked[1][0] <= self.ambiguity_margin:
            return None
        score, skill = ranked[0]
        return self._result(name, skill, score / 100, "fuzzy")

    def normalize_many(
        self, names: Iterable[str], *, category: str | None = None,
        context: str | None = None, allow_fuzzy: bool = True,
    ) -> SkillNormalizationResult:
        """Normalize isolated labels, retaining first accepted mention order.

        Blank labels are ignored. Accepted results are deduplicated by canonical
        name, and unresolved labels by comparison key. Unknown/ambiguous labels
        are retained for review rather than assigned a guessed canonical name.
        Context and category apply to the whole batch; use normalize() when
        each label needs its own local context (as in the text extractor).
        """
        if isinstance(names, (str, bytes)):
            raise TypeError("skills must be an iterable of skill names, not one string")
        result = SkillNormalizationResult()
        accepted = set()
        unmatched = set()
        for name in names:
            match = self.normalize(name, category=category, context=context, allow_fuzzy=allow_fuzzy)
            key = comparison_key(name)
            if not key:
                continue
            if match is None:
                if key not in unmatched:
                    unmatched.add(key)
                    result.unmatched_skills.append(name.strip())
            elif comparison_key(match.normalized_name) not in accepted:
                accepted.add(comparison_key(match.normalized_name))
                result.normalized_skills.append(match)
        return result


def normalize_skill(name: str, *, taxonomy_path: str | Path = DEFAULT_TAXONOMY_PATH,
                    **options) -> NormalizedSkill | None:
    """Convenience API. Reuse SkillNormalizer for batches to avoid reloading JSON."""
    return SkillNormalizer(taxonomy_path).normalize(name, **options)


def normalize_skills(names: Iterable[str], *, taxonomy_path: str | Path = DEFAULT_TAXONOMY_PATH,
                     **options) -> SkillNormalizationResult:
    """Normalize a list of labels using the shared taxonomy and batch rules."""
    return SkillNormalizer(taxonomy_path).normalize_many(names, **options)
