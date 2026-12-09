import json

import pytest
from pydantic import ValidationError

from app.services.skill_normalizer import SkillNormalizer, normalize_skill


@pytest.fixture(scope="module")
def normalizer():
    return SkillNormalizer()


@pytest.mark.parametrize("label,expected", [
    ("JS", "JavaScript"), ("ReactJS", "React"), ("MS Excel", "Microsoft Excel"),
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
