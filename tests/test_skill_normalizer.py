import json

import pytest
from pydantic import ValidationError

from app.schemas.resume import ResumeData
from app.schemas.skill import SkillNormalizationResult
from app.services.skill_normalizer import SkillNormalizer, normalize_skill, normalize_skills


@pytest.fixture(scope="module")
def normalizer():
    return SkillNormalizer()


@pytest.mark.parametrize("label,expected", [
    ("JS", "JavaScript"), ("Postgres", "PostgreSQL"),
    ("ReactJS", "React"), ("MS Excel", "Microsoft Excel"),
    ("Auto CAD", "AutoCAD"), ("Project Mgmt", "Project Management"),
    ("Solid Works", "SOLIDWORKS"), ("Postgre SQL", "PostgreSQL"),
    ("C plus plus", "C++"), ("EHR", "Electronic Health Records"),
    ("Search Engine Optimization", "SEO"),
])
def test_aliases_across_professions(normalizer, label, expected):
    match = normalizer.normalize(label)
    assert match.normalized_name == expected
    assert match.original_name == label
    assert match.match_method == "alias"
    assert match.confidence == 1


def test_case_whitespace_and_unicode_normalization(normalizer):
    match = normalizer.normalize("  ＰＹＴＨＯＮ  ")
    assert match.normalized_name == "Python"
    assert match.match_method == "exact"
    assert normalizer.normalize("MS    Excel").normalized_name == "Microsoft Excel"


@pytest.mark.parametrize("label,expected", [("PostgreSQ", "PostgreSQL"), ("Solidwork", "SOLIDWORKS")])
def test_fuzzy_matching_is_controlled(normalizer, label, expected):
    result = normalizer.normalize(label)
    assert result.normalized_name == expected
    assert result.match_method == "fuzzy"
    assert 0.90 <= result.confidence < 1
    assert normalizer.normalize(label, allow_fuzzy=False) is None


@pytest.mark.parametrize("label", ["", "  ", "unknown industry skill", "SQ", "Pyth", "Go", "R", "C", "Node", "Excel"])
def test_unknown_short_and_ambiguous_labels_are_not_forced(normalizer, label):
    assert normalizer.normalize(label) is None


def test_context_and_category_filters(normalizer):
    assert normalizer.normalize("Node", context="JavaScript backend").normalized_name == "Node.js"
    assert normalizer.normalize("Excel", context="Spreadsheet analysis").normalized_name == "Microsoft Excel"
    assert normalizer.normalize("Python", category="Healthcare") is None
    assert normalizer.normalize("Python", category="programming").normalized_name == "Python"


def write_taxonomy(tmp_path, skills):
    path = tmp_path / "taxonomy.json"
    path.write_text(json.dumps({"version": 1, "skills": skills}))
    return path


def definition(name, category="Custom Domain", **extra):
    return dict(name=name, category=category, skill_type="technical", **extra)


def test_alias_collision_requires_disambiguation(tmp_path):
    path = write_taxonomy(tmp_path, [
        definition("Alpha Practice", "Industry A", aliases=["AP"]),
        definition("Another Practice", "Industry B", aliases=["AP"]),
    ])
    normalizer = SkillNormalizer(path)
    assert normalizer.normalize("AP") is None
    assert normalizer.normalize("AP", category="Industry B").normalized_name == "Another Practice"


def test_fuzzy_tie_is_rejected(tmp_path):
    path = write_taxonomy(tmp_path, [definition("TestA"), definition("TestB")])
    normalizer = SkillNormalizer(path, fuzzy_threshold=75)
    assert normalizer.normalize("TestC") is None


def test_new_domain_is_configuration_only(tmp_path):
    path = write_taxonomy(tmp_path, [definition("Marine Navigation", "Maritime", aliases=["Ship Navigation"])])
    match = normalize_skill("Ship Navigation", taxonomy_path=path)
    assert match.normalized_name == "Marine Navigation"
    assert match.category == "Maritime"


@pytest.mark.parametrize("skills", [
    [],
    [definition("Python"), definition("PYTHON")],
    [definition("Python", skill_typo="technical")],
    [definition("Python", ambiguous_aliases=["Other"], context_terms=["code"])],
    [definition("Python", ambiguous_aliases=["Python"])],
])
def test_invalid_taxonomy_is_rejected(tmp_path, skills):
    with pytest.raises(ValidationError):
        SkillNormalizer(write_taxonomy(tmp_path, skills))


@pytest.mark.parametrize("options", [
    {"fuzzy_threshold": -1}, {"fuzzy_threshold": 101},
    {"ambiguity_margin": -1}, {"ambiguity_margin": float("nan")},
])
def test_invalid_matching_configuration(options):
    with pytest.raises(ValueError):
        SkillNormalizer(**options)


def test_taxonomy_missing_or_invalid_json(tmp_path):
    with pytest.raises(FileNotFoundError):
        SkillNormalizer(tmp_path / "missing.json")
    path = tmp_path / "broken.json"
    path.write_text("{broken")
    with pytest.raises(json.JSONDecodeError):
        SkillNormalizer(path)


def test_batch_normalizes_aliases_and_deduplicates(normalizer):
    result = normalizer.normalize_many(["JS", "Postgres", "JavaScript", "PostgreSQL", "js"])
    assert [skill.normalized_name for skill in result.normalized_skills] == ["JavaScript", "PostgreSQL"]
    assert [skill.original_name for skill in result.normalized_skills] == ["JS", "Postgres"]
    assert all(skill.match_method == "alias" for skill in result.normalized_skills)
    assert result.unmatched_skills == []


def test_batch_retains_unmatched_and_ambiguous_labels(normalizer):
    result = normalizer.normalize_many(["Unlisted Practice", "R", " unlisted   practice ", " ", ""])
    assert result.normalized_skills == []
    assert result.unmatched_skills == ["Unlisted Practice", "R"]


def test_batch_across_professions_and_skill_types(normalizer):
    result = normalizer.normalize_many(["JS", "Solid Works", "MS Excel", "EHR", "SEO", "Leadership"])
    assert [skill.normalized_name for skill in result.normalized_skills] == [
        "JavaScript", "SOLIDWORKS", "Microsoft Excel", "Electronic Health Records", "SEO", "Leadership",
    ]
    assert result.unmatched_skills == []
    assert result.normalized_skills[-1].skill_type == "soft"


def test_batch_honors_matching_options(normalizer):
    exact_only = normalizer.normalize_many(["PostgreSQ", "Postgres"], allow_fuzzy=False)
    assert [skill.normalized_name for skill in exact_only.normalized_skills] == ["PostgreSQL"]
    assert exact_only.unmatched_skills == ["PostgreSQ"]
    assert normalizer.normalize_many(["PostgreSQ"]).normalized_skills[0].match_method == "fuzzy"
    assert normalizer.normalize_many(["Node"], context="JavaScript backend").normalized_skills[0].normalized_name == "Node.js"
    assert normalizer.normalize_many(["JS"], category="Healthcare").unmatched_skills == ["JS"]


def test_batch_accepts_generator_and_serializes(normalizer):
    result = normalizer.normalize_many(name for name in ["JS", "Postgres", "Unlisted Practice"])
    assert SkillNormalizationResult.model_validate_json(result.model_dump_json()) == result
    resume = ResumeData(normalized_skills=result.normalized_skills)
    assert resume.normalized_skills[0].normalized_name == "JavaScript"


def test_batch_convenience_and_custom_taxonomy(tmp_path):
    path = write_taxonomy(tmp_path, [definition("Marine Navigation", "Maritime", aliases=["Ship Navigation"])])
    result = normalize_skills(["Ship Navigation", "Marine Navigation"], taxonomy_path=path)
    assert [skill.normalized_name for skill in result.normalized_skills] == ["Marine Navigation"]


def test_empty_batch_has_independent_defaults(normalizer):
    first = normalizer.normalize_many([])
    second = normalizer.normalize_many([])
    first.unmatched_skills.append("Unknown")
    assert second.unmatched_skills == []
    assert second.normalized_skills == []


@pytest.mark.parametrize("names", ["JS", b"JS", [None], [123]])
def test_invalid_batch_input_has_clear_error(normalizer, names):
    with pytest.raises(TypeError, match="skill"):
        normalizer.normalize_many(names)
