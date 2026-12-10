"""Provider-independent extraction contracts and source-evidence validation."""

import re
from typing import Protocol

from app.schemas.parsing import LLMResumeExtraction
from app.services.skill_normalizer import term_pattern
from app.utils.text_cleaner import comparison_key


class LLMExtractionError(ValueError):
    """A model request or its extracted output could not be accepted."""


class LLMResumeExtractor(Protocol):
    def extract(self, text: str) -> LLMResumeExtraction: ...


def validate_extraction(extraction: LLMResumeExtraction, text: str) -> LLMResumeExtraction:
    """Check shape, quoted source presence, and directly mentioned skill labels.

    Quotes establish provenance, not semantic correctness. Human evaluation is
    still needed for facts such as who held a role and which dates belong to it.
    """
    extraction = LLMResumeExtraction.model_validate(extraction.model_dump())
    if extraction.resume.normalized_skills:
        raise LLMExtractionError("LLM output must not assign canonical skills or confidence scores")
    source = comparison_key(text)
    cited = set()
    for item in extraction.evidence:
        if comparison_key(item.quote) not in source:
            raise LLMExtractionError("LLM evidence contains a quote absent from the source")
        cited.add(item.field)
    data = extraction.resume.model_dump(exclude={"normalized_skills"})
    for field, value in data.items():
        populated = any(value.values()) if isinstance(value, dict) else bool(value)
        if populated and field not in cited:
            raise LLMExtractionError("LLM populated a field without source evidence")
    for label in extraction.resume.technical_skills:
        if not re.search(term_pattern(comparison_key(label)), source):
            raise LLMExtractionError("LLM skill label is not explicitly mentioned in the source")
    return extraction
