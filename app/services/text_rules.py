"""Small text rules shared by resume parsing and scoring."""

import re


def skill_text(text: str) -> str:
    """Keep positive skill clauses; do not count explicit denials as skills."""
    clauses = re.split(r"\n|;|(?<=[.!?])\s+|\b(?:but|however|whereas)\b|,\s*(?=no\b|not\b|without\b)",
                       text, flags=re.I)
    denial = re.compile(
        r"\b(?:no\s+(?:\w+\s+){0,2}(?:experience|knowledge|skills?|proficiency)|"
        r"not\s+(?:familiar|experienced|proficient|skilled)|"
        r"(?:do not|don't|cannot|can't)\s+(?:know|use|work)|"
        r"without\s+(?:experience|knowledge)|lack(?:ing)?\s+(?:experience|knowledge)|"
        r"not\s+(?:known|a skill))", re.I)
    return "\n".join(clause for clause in clauses if not denial.search(clause))
