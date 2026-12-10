"""Explainable checks for dated work and explicitly named degrees."""

import calendar
import re
from datetime import date

from app.schemas.candidate_analysis import DimensionScore, RequirementCheck
from app.schemas.job import JobData
from app.schemas.resume import ResumeData
from app.utils.text_cleaner import comparison_key


def _date_bounds(value: str) -> tuple[date, date]:
    parts = [int(part) for part in value.split("-")]
    year = parts[0]
    month = parts[1] if len(parts) > 1 else 1
    low = date(year, month, parts[2] if len(parts) == 3 else 1)
    high_month = month if len(parts) > 1 else 12
    high = date(year, high_month, parts[2] if len(parts) == 3 else calendar.monthrange(year, high_month)[1])
    return low, high


def _anniversary(start: date, year: int) -> date:
    return date(year, start.month, min(start.day, calendar.monthrange(year, start.month)[1]))


def _years(intervals: list[tuple[date, date]]) -> float:
    merged: list[list[date]] = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    years = 0.0
    for start, end in merged:
        complete = end.year - start.year
        if _anniversary(start, end.year) > end:
            complete -= 1
        anniversary = _anniversary(start, start.year + complete)
        remaining = (end - anniversary).days
        next_days = ((_anniversary(start, anniversary.year + 1) - anniversary).days
                     if anniversary.year < 9999 else 365)
        years += complete + remaining / next_days
    return years


def score_experience(resume: ResumeData, job: JobData, *, as_of: date) -> DimensionScore:
    requirements = [item for item in job.experience_requirements if item.requirement_level == "required"]
    if not requirements:
        return DimensionScore(notes=["No required numeric experience requirement was found."])
    lower, upper = [], []
    incomplete = not resume.work_experience
    for entry in resume.work_experience:
        if not entry.start_date or (not entry.end_date and not entry.is_current):
            incomplete = True
            continue
        start_low, start_high = _date_bounds(entry.start_date)
        end_low, end_high = (as_of, as_of) if entry.is_current else _date_bounds(entry.end_date)
        lower.append((start_high, min(end_low, as_of)))
        upper.append((start_low, min(end_high, as_of)))
    low_years, high_years = _years(lower), _years(upper)
    checks = []
    for item in requirements:
        specific = re.search(r"\b(?:experience\s+(?:with|in|using)|(?:nursing|teaching|engineering|management)\s+experience)\b",
                             item.evidence, re.I)
        if specific:
            status, note = "unknown", "This asks for specific experience; total employment alone cannot prove it."
        elif item.min_years is None:
            status, note = "unknown", "Only an upper experience bound is stated; no minimum was scored."
        elif low_years >= item.min_years:
            status, note = "met", "Dated employment meets the minimum."
        elif incomplete or high_years >= item.min_years:
            status, note = "unknown", "Missing dates or partial date precision prevent a firm result."
        else:
            status, note = "not_met", "Recorded employment is below the minimum."
        checks.append(RequirementCheck(requirement=item.evidence, status=status, note=note))
    return _dimension(checks, [f"Recorded experience spans {low_years:.2f} to {high_years:.2f} years as of {as_of}.",
                               "Overlapping jobs count once. Maximum years are not treated as a rejection rule."])


_DEGREES = [
    (4, r"\b(?:ph\.?d|doctorate|doctoral)\b"),
    (3, r"\b(?:master\w*|msc|ms|ma|mba|meng)\b"),
    (2, r"\b(?:bachelor\w*|bsc|bs|ba|beng)\b"),
    (1, r"\b(?:diploma|associate\w*)\b"),
]


def _degree_level(text: str) -> int | None:
    return next((level for level, pattern in _DEGREES if re.search(pattern, text, re.I)), None)


def score_education(resume: ResumeData, job: JobData) -> DimensionScore:
    checks = []
    # Keep the original flat contract usable for Python callers. Parsed jobs
    # carry section priorities so a preferred degree is not made mandatory.
    requirements = ([item.evidence for item in job.education_requirement_details if item.requirement_level == "required"]
                    if job.education_requirement_details else job.education_requirements)
    for requirement in dict.fromkeys(requirements):
        if re.search(r"\b(?:preferred|optional|not required|not preferred|a plus)\b", requirement, re.I):
            continue
        minimum = _degree_level(requirement)
        field_match = re.search(r"\bin\s+(.+?)(?:[.;]|$)", requirement, re.I)
        field = comparison_key(re.sub(r"\s+(?:is\s+)?(?:required|mandatory|essential)$", "", field_match[1], flags=re.I)) if field_match else None
        if minimum is None or re.search(r"\bor\b|\bequivalent\b", requirement, re.I):
            checks.append(RequirementCheck(requirement=requirement, status="unknown",
                                           note="Degree wording or alternatives need human review."))
            continue
        found = False
        unknown = not resume.education
        for entry in resume.education:
            level = _degree_level(entry.degree or "")
            if level is None:
                unknown = True
                continue
            if level < minimum:
                continue
            candidate_field = entry.field_of_study
            if field and not candidate_field:
                unknown = True
                continue
            if not field or field == comparison_key(candidate_field):
                found = True
        status = "met" if found else "unknown" if unknown else "not_met"
        checks.append(RequirementCheck(requirement=requirement, status=status,
            note="Compared stated degree levels and exact fields; equivalence and completion are not inferred."))
    return _dimension(checks, ["Only clear degree requirements are checked. Qualifications are not independently verified."])


def _dimension(checks: list[RequirementCheck], notes: list[str]) -> DimensionScore:
    # Unknown checks leave the whole dimension unavailable rather than improving
    # its score by quietly removing a difficult requirement from the denominator.
    score = None
    if checks and all(item.status != "unknown" for item in checks):
        score = round(100 * sum(item.status == "met" for item in checks) / len(checks), 2)
    return DimensionScore(score=score, checks=checks, notes=notes)
