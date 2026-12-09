"""Shared factories for matching/scoring tests using the real skill taxonomy."""

import pytest

from app.schemas.job import JobData, JobSkillRequirement
from app.schemas.resume import ResumeData
from app.services.skill_normalizer import SkillNormalizer


@pytest.fixture(scope="session")
def canonical_skill():
    normalizer = SkillNormalizer()

    def make(label):
        result = normalizer.normalize(label, allow_fuzzy=False, context="programming statistics analysis backend")
        assert result is not None, f"Test label is absent from taxonomy: {label}"
        return result

    return make


@pytest.fixture
def resume_factory(canonical_skill):
    def make(labels=()):
        return ResumeData(normalized_skills=[canonical_skill(label) for label in labels])
    return make


@pytest.fixture
def job_factory(canonical_skill):
    def make(*, required=(), preferred=(), unspecified=(), not_required=(), groups=()):
        records = [JobSkillRequirement(
            **canonical_skill(label).model_dump(), requirement_level=level,
            evidence=[f"{level}: {label}"],
        ) for level, labels in (("required", required), ("preferred", preferred),
                                ("unspecified", unspecified), ("not_required", not_required))
                   for label in labels]
        return JobData(normalized_skills=records, skill_requirement_groups=list(groups))
    return make
