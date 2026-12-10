"""Normalize explicit resume dates without inventing missing date precision."""

import re

import dateparser

MONTH = r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?"
DATE = rf"(?:\d{{4}}-\d{{2}}-\d{{2}}|\d{{4}}-\d{{2}}|{MONTH}\s+\d{{4}}|\d{{4}})"
DATE_RANGE = re.compile(
    rf"(?P<start>{DATE})\s*(?:[-–—]|\bto\b)\s*(?P<end>Present|Current|Now|{DATE})(?!\w)",
    re.IGNORECASE,
)
CURRENT = {"present", "current", "now"}


def normalize_resume_date(value: str) -> str:
    value = value.strip()
    if re.fullmatch(r"\d{4}(?:-\d{2}(?:-\d{2})?)?", value):
        # Calendar validation is shared with WorkExperience, rather than duplicated here.
        from app.schemas.resume import WorkExperience

        return WorkExperience(start_date=value).start_date
    if not re.fullmatch(rf"{MONTH}\s+\d{{4}}", value, re.IGNORECASE):
        raise ValueError("expected an explicit year or month and year")
    parsed = dateparser.parse(value, languages=["en"], settings={"PREFER_DAY_OF_MONTH": "first"})
    if parsed is None:
        raise ValueError("unrecognized resume date")
    return parsed.strftime("%Y-%m")
