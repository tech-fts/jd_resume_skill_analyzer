"""Rule-based JD parsing using the same skill service as resume processing."""

import re

from pydantic import HttpUrl, TypeAdapter, ValidationError

from app.schemas.job import (
    EducationRequirement, ExperienceRequirement, JobData, JobInfo, JobSkillRequirement,
    RequirementLevel, SkillRequirementGroup,
)
from app.schemas.skill import NormalizedSkill
from app.services.extraction_contracts import SkillExtractionService
from app.services.requirement_rules import resolve_requirement_level as _resolve_levels
from app.services.skill_extractor import SkillExtractor
from app.services.skill_normalizer import comparison_key
from app.utils.text_cleaner import clean_text


_SECTION_GROUPS = {
    "required": ("requirements", "required", "required skills", "essential skills",
                 "qualifications", "minimum qualifications", "required qualifications",
                 "must have", "must-have", "what you bring", "about you"),
    "preferred": ("preferred", "preferred skills", "preferred qualifications",
                  "desired skills", "desirable", "nice to have", "nice-to-have", "bonus skills"),
    "not_required": ("not required", "optional skills"),
    "responsibilities": ("responsibilities", "key responsibilities", "duties",
                         "what you will do", "what you'll do"),
    "education": ("education", "education requirements", "educational qualifications"),
    "experience": ("experience", "experience requirements", "work experience"),
    "certifications": ("certifications", "licenses", "licences", "certifications and licenses"),
    "languages": ("languages", "language requirements"),
    "skills": ("skills", "technical skills", "key skills", "competencies"),
    "summary": ("summary", "job summary", "overview", "about the role", "job description"),
    "other": ("benefits", "what we offer", "salary", "compensation", "about us",
              "about the company", "equal opportunity"),
}
_SECTIONS = {name: section for section, names in _SECTION_GROUPS.items() for name in names}
_METADATA = {
    "job title": "job_title", "title": "job_title", "position": "job_title", "role": "job_title",
    "company": "company", "employer": "company", "location": "location",
    "employment type": "employment_type", "job type": "employment_type",
    "work mode": "work_mode", "work arrangement": "work_mode", "workplace type": "work_mode",
}
_BULLET = re.compile(r"^(?:[-*•▪]|\d+[.)])\s+")
_PREFERRED = re.compile(r"\b(?:preferred|desirable|nice[- ]to[- ]have|bonus|a plus)\b", re.I)
_REQUIRED = re.compile(r"\b(?:must|required|mandatory|essential|shall|needed)\b", re.I)
_NOT_REQUIRED = re.compile(
    r"\b(?:not\s+(?:required|necessary|mandatory|essential|needed)|optional|"
    r"no\s+[^.;]{0,70}?\s+(?:required|necessary))\b", re.I,
)
_LEVEL_CUE = re.compile(f"(?:{_PREFERRED.pattern}|{_REQUIRED.pattern}|{_NOT_REQUIRED.pattern})", re.I)
_YEARS = re.compile(
    r"(?<![\w.\-])(?:(?P<qualifier>at least|minimum(?: of)?|up to|at most|maximum(?: of)?)\s+)?"
    r"(?P<low>\d+(?:\.\d+)?)\s*(?:(?:[-–—]|to)\s*(?P<high>\d+(?:\.\d+)?))?"
    r"\s*\+?\s*(?:years?|yrs?)\b", re.I,
)
_EDUCATION = re.compile(r"\b(?:bachelors?|masters?|doctorate|ph\.?d|degree|diploma|BSc|MSc|BEng|MBA)\b", re.I)
_URL = re.compile(r"https?://[^\s<>\"\[\]]+", re.I)
_URL_ADAPTER = TypeAdapter(HttpUrl)


def _strip_formatting(line: str) -> str:
    line = re.sub(r"^#{1,6}\s+", "", line).replace("**", "").strip()
    return _BULLET.sub("", line).strip()


def _document_entries(text: str) -> tuple[JobInfo, list[tuple[str, str]]]:
    """Separate metadata from section content; no industry-specific role rules."""
    metadata = {}
    fallback_title = None
    entries = []
    section = "summary"
    for index, original in enumerate(text.splitlines()):
        if not original:
            continue
        line = _strip_formatting(original)
        if not line:
            continue
        heading, separator, inline = line.partition(":")
        key = comparison_key(heading.strip())
        if separator and key in _METADATA:
            if inline.strip():
                metadata.setdefault(_METADATA[key], inline.strip())
            continue
        if key in _SECTIONS:
            section = _SECTIONS[key]
            if inline.strip():
                entries.append((section, inline.strip()))
            continue
        if (separator and not inline.strip()) or original.startswith("#"):
            # Unknown headings end the previous section's requirement scope.
            # A first Markdown heading can still be the job title.
            if index != 0:
                section = "other"
                continue
        if (index == 0 and not _BULLET.match(original) and not separator
                and len(line.split()) <= 12 and not line.endswith((".", "!", "?"))
                and not re.search(r"[,;]", line)
                and not re.search(r"\b(?:we|you|our|must|should|experience|required|preferred)\b", line, re.I)):
            fallback_title = line
            continue
        entries.append((section, line))
    if fallback_title is not None:
        metadata.setdefault("job_title", fallback_title)
    return JobInfo(**metadata), entries


def _clauses(text: str) -> list[str]:
    clauses = []
    for sentence in re.split(
        r";\s*|(?<!\byrs\.)(?<!\byr\.)(?<=[.!?])\s+|\s+(?:but|however|whereas)\s+",
        text, flags=re.I,
    ):
        # Split mixed priorities when separate items carry their own cues.
        # Keep 'Python, SQL and Docker required' together to retain its scope.
        parts = re.split(r",\s*|\s+and\s+", sentence, flags=re.I)
        if sum(bool(_LEVEL_CUE.search(part)) for part in parts) >= 2:
            clauses.extend(part.strip() for part in parts if part.strip())
        elif sentence.strip():
            clauses.append(sentence.strip())
    return clauses


def _requirement_level(text: str, section: str) -> RequirementLevel:
    if re.search(r"\bnot\s+(?:preferred|desirable|a plus)\b", text, re.I):
        return "unspecified"
    if re.search(r"\b(?:must|should|shall)\s+not\b", text, re.I):
        return "unspecified"  # Prohibition is not a positive skill requirement.
    if _NOT_REQUIRED.search(text):
        return "not_required"
    if _PREFERRED.search(text):
        return "preferred"
    if _REQUIRED.search(text):
        return "required"
    return section if section in {"required", "preferred", "not_required"} else "unspecified"


def _simple_alternatives(text: str, skills: list[NormalizedSkill]) -> bool:
    """Recognize a plain 'A or B'/'A, B, or C' list, not arbitrary Boolean prose."""
    if len(skills) < 2:
        return False
    spans = []
    for skill in skills:
        match = re.search(re.escape(skill.original_name), text, re.I)
        if match is None:
            return False
        spans.append(match.span())
    spans.sort()
    connectors = [text[left[1]:right[0]] for left, right in zip(spans, spans[1:])]
    return (any(re.search(r"\bor\b", connector, re.I) for connector in connectors)
            and all(re.fullmatch(r"\s*(?:,\s*(?:or\s*)?|or\s*)", connector, re.I)
                    for connector in connectors))


def _experience(text: str, level: RequirementLevel) -> list[ExperienceRequirement]:
    if not re.search(r"\bexperience\b", text, re.I):
        return []
    results = []
    for match in _YEARS.finditer(text):
        low = float(match["low"])
        high = float(match["high"]) if match["high"] is not None else None
        if (match["qualifier"] or "").lower() in {"up to", "at most", "maximum", "maximum of"}:
            low, high = None, low
        if low is not None and high is not None and low > high:
            continue  # Preserve the source requirement; do not invent a corrected range.
        results.append(ExperienceRequirement(
            min_years=low, max_years=high, requirement_level=level, evidence=text,
        ))
    return results


def _links(text: str) -> list[HttpUrl]:
    result = []
    for match in _URL.finditer(text):
        try:
            url = _URL_ADAPTER.validate_python(match.group().rstrip(".,;:!?)"))
        except ValidationError:
            continue
        if url not in result:
            result.append(url)
    return result


class JDParser:
    """Orchestrate cleanup, section rules, shared skill extraction, and validation.

    Pass a shared extractor to use the identical loaded taxonomy for resumes
    and JDs, or inject another implementation of the small extract() contract.
    No file access, database writes, model downloads, or scoring happens here.
    """

    def __init__(self, skill_extractor: SkillExtractionService | None = None):
        self.skill_extractor = skill_extractor if skill_extractor is not None else SkillExtractor()

    def parse(self, raw_text: str) -> JobData:
        text = clean_text(raw_text)
        if not text:
            raise ValueError("job description text must not be empty")
        job, entries = _document_entries(text)
        output = JobData(job=job, links=_links(text))
        summaries = []
        clause_groups = []
        has_alternatives = False
        collected: dict[str, tuple[NormalizedSkill, set[RequirementLevel], list[str]]] = {}
        section_fields = {
            "responsibilities": output.responsibilities,
            "required": output.requirements,
            "preferred": output.preferred_qualifications,
            "education": output.education_requirements,
            "certifications": output.certifications,
            "languages": output.language_requirements,
            "summary": summaries,
        }
        for section, body in entries:
            target = section_fields.get(section)
            if target is not None and body not in target:
                target.append(body)
            if section == "other":
                continue
            for clause in _clauses(body):
                level = _requirement_level(clause, section)
                skills = self.skill_extractor.extract(clause)
                contextual_evidence = f"{section}: {clause}"
                if skills and level == "unspecified" and section == "skills":
                    output.parsing_notes.append("Skill priority is not stated; excluded from weighted score: " + clause)
                if skills:
                    has_or = bool(re.search(r"\bor\b", clause, re.I))
                    has_alternatives = has_alternatives or has_or
                    if has_or and _simple_alternatives(clause, skills):
                        clause_groups.append(SkillRequirementGroup(
                            options=[skill.normalized_name for skill in skills],
                            requirement_level=level, evidence=[contextual_evidence],
                        ))
                    else:
                        if has_or:
                            level = "unspecified"
                            output.parsing_notes.append("Review alternative requirement: " + clause)
                        clause_groups.extend(SkillRequirementGroup(
                            options=[skill.normalized_name], requirement_level=level,
                            evidence=[contextual_evidence],
                        ) for skill in skills)
                for skill in skills:
                    key = comparison_key(skill.normalized_name)
                    if key not in collected:
                        collected[key] = (skill, set(), [])
                    _, levels, evidence = collected[key]
                    levels.add(level)
                    if contextual_evidence not in evidence:
                        evidence.append(contextual_evidence)
                if _EDUCATION.search(clause) and clause not in output.education_requirements:
                    output.education_requirements.append(clause)
                if _EDUCATION.search(clause):
                    education_level = level
                    if (section == "education" and level == "unspecified"
                            and not _LEVEL_CUE.search(clause)
                            and not re.search(r"\bnot\b", clause, re.I)):
                        education_level = "required"
                    output.education_requirement_details.append(EducationRequirement(
                        requirement_level=education_level, evidence=clause))
                if any(skill.skill_type == "certification" for skill in skills) and clause not in output.certifications:
                    output.certifications.append(clause)
                for requirement in _experience(clause, level):
                    if requirement not in output.experience_requirements:
                        output.experience_requirements.append(requirement)

        output.summary = "\n".join(summaries) or None
        output.normalized_skills = [
            JobSkillRequirement(**skill.model_dump(), requirement_level=_resolve_levels(levels), evidence=evidence)
            for skill, levels, evidence in collected.values()
        ]
        for skill, levels, _ in collected.values():
            if len(levels - {"unspecified"}) > 1 and _resolve_levels(levels) == "unspecified":
                output.parsing_notes.append("Conflicting priorities: " + skill.normalized_name)
        # Without OR expressions, the original flat contract stays authoritative.
        # With OR expressions, retain singleton clauses too, so 'A or B' plus a
        # separate mandatory 'A' does not lose that independent requirement.
        if has_alternatives:
            output.skill_requirement_groups = clause_groups
        # Validate the completed object, including values populated after creation.
        return JobData.model_validate(output.model_dump())


def parse_job_description(text: str, *, skill_extractor: SkillExtractionService | None = None) -> JobData:
    """Parse extracted text; reuse JDParser for a batch of job descriptions."""
    return JDParser(skill_extractor).parse(text)
