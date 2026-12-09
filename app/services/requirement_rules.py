"""Requirement priority policy shared by parsing and matching."""

from collections.abc import Iterable

from app.schemas.job import RequirementLevel


def resolve_requirement_level(levels: Iterable[RequirementLevel]) -> RequirementLevel:
    explicit = set(levels) - {"unspecified"}
    if "not_required" in explicit and len(explicit) > 1:
        return "unspecified"
    return next((level for level in ("required", "preferred", "not_required")
                 if level in explicit), "unspecified")
