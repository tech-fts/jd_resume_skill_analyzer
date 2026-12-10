"""Small extraction interfaces shared by parser implementations and consumers."""

from typing import Protocol

from app.schemas.parsing import ResumeParseResult
from app.schemas.skill import NormalizedSkill


class NLPResumeExtractor(Protocol):
    def extract(self, text: str) -> ResumeParseResult: ...


class SkillExtractionService(Protocol):
    def extract(self, text: str) -> list[NormalizedSkill]: ...
