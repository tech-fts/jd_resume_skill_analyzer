"""Local spaCy/rule extraction; unknown facts remain absent, not guessed."""

import re

import spacy
from pydantic import HttpUrl, TypeAdapter, ValidationError
from spacy.language import Language

from app.schemas.parsing import ResumeParseResult
from app.schemas.resume import CandidateInfo, Education, ResumeData, WorkExperience
from app.services.resume_dates import CURRENT, DATE_RANGE, normalize_resume_date
from app.services.extraction_contracts import unresolved_fields
from app.utils.text_cleaner import clean_text


_HEADINGS = {
    "summary": "summary", "profile": "summary", "professional summary": "summary",
    "experience": "experience", "work experience": "experience", "employment": "experience",
    "employment history": "experience", "professional experience": "experience",
    "education": "education", "academic background": "education",
    "skills": "skills", "technical skills": "skills", "key skills": "skills",
    "certifications": "certifications", "certificates": "certifications", "licenses": "certifications",
    "projects": "projects", "languages": "languages", "interests": "other",
    "references": "other", "achievements": "other", "awards": "other",
    "contact": "header", "contact information": "header",
}
_EMAIL = re.compile(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}")
_URL = re.compile(r"https?://[^\s<>]+")
_BULLET = re.compile(r"^(?:[-*•▪]|\d+[.)])\s+")
_DEGREE = re.compile(r"\b(?:BSc|MSc|BEng|MEng|BA|BS|MS|MA|MBA|Ph\.?D|bachelor\w*|master\w*|doctorate|diploma|degree)\b", re.I)
_INSTITUTION = re.compile(r"\b(?:university|college|institute|school|polytechnic)\b", re.I)
_LABELS = {"name": "full_name", "full name": "full_name", "location": "location",
           "title": "professional_title", "professional title": "professional_title"}
_ROLE_WORDS = re.compile(
    r"\b(?:engineer|developer|manager|analyst|designer|nurse|accountant|teacher|"
    r"consultant|specialist|technician|director|officer|intern|student|resume|cv|"
    r"curriculum|vitae|contact|profile|portfolio)\b", re.I)


def _sections(text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for raw in text.splitlines():
        line = re.sub(r"^#{1,6}\s+", "", raw).replace("**", "").strip()
        title, separator, content = line.partition(":")
        key = title.casefold().strip()
        if key in _HEADINGS:
            current = _HEADINGS[key]
            sections.setdefault(current, [])
            if separator and content.strip():
                sections[current].append(content.strip())
        elif separator and not content.strip():
            current = "other"  # Unknown headings stop the previous section's scope.
        elif _URL.fullmatch(line) and current != "header":
            continue  # Links are collected independently, not as languages or qualifications.
        elif line:
            sections.setdefault(current, []).append(line if current == "experience" else _BULLET.sub("", line))
    return sections


def _role_header(text: str) -> tuple[str | None, str | None]:
    parts = re.split(r"\s+at\s+|\s*\|\s*|\s+[-–—]\s+|\n", text.strip(" |,;-–—"), maxsplit=1)
    role = parts[0] or None
    company = (parts[1].strip() or None) if len(parts) > 1 else None
    return role, company


def _experiences(lines: list[str], warnings: list[str]) -> list[WorkExperience]:
    records = []
    pending: list[str] = []
    current = None
    for line in lines:
        match = DATE_RANGE.search(line)
        if _BULLET.match(line) and current is not None and match is None:
            current.responsibilities.extend(pending)
            pending = []
            current.responsibilities.append(_BULLET.sub("", line))
            continue
        if match is None:
            pending.append(line)
            continue
        header = line[:match.start()].strip(" |,;-–—")
        if header:
            if current is not None:
                current.responsibilities.extend(pending)
            pending = []
        else:
            header = "\n".join(pending[-2:])
            if current is not None:
                current.responsibilities.extend(pending[:-2])
            pending = []
        role, company = _role_header(_BULLET.sub("", header))
        try:
            is_current = match["end"].casefold() in CURRENT
            current = WorkExperience(
                job_title=role, company=company,
                start_date=normalize_resume_date(match["start"]),
                end_date=None if is_current else normalize_resume_date(match["end"]),
                is_current=is_current,
            )
        except ValueError:
            warnings.append("An employment entry has invalid or reversed dates and needs review.")
            current = None
            continue
        tail = line[match.end():].strip(" |,;-–—")
        if tail:
            current.responsibilities.append(tail)
        records.append(current)
    if current is not None:
        current.responsibilities.extend(pending)
    if lines and not records:
        warnings.append("Employment section could not be structured locally.")
    return records


def _education(lines: list[str]) -> list[Education]:
    groups: list[list[str]] = []
    for line in lines:
        if _DEGREE.search(line):
            groups.append([line])
        elif groups:
            groups[-1].append(line)
    records = []
    for group in groups:
        parts = [part.strip() for line in group for part in re.split(r"\s*\|\s*|,\s*", line) if part.strip()]
        degree = next((part for part in parts if _DEGREE.search(part)), None)
        institution = next((part for part in parts if _INSTITUTION.search(part) and part != degree), None)
        years = re.findall(r"\b(?:19|20)\d{2}\b", " ".join(group))
        field = re.search(r"\bin\s+(.+?)(?:\s*\||,|$)", degree or "", re.I)
        records.append(Education(degree=degree, institution=institution,
                                 graduation_year=int(years[-1]) if years else None,
                                 field_of_study=field[1].strip() if field else None))
    return records


class SpacyResumeExtractor:
    """Reuse one loaded pipeline; a blank English pipeline needs no model download."""

    def __init__(self, *, model: str | None = None, nlp: Language | None = None):
        if model is not None and nlp is not None:
            raise ValueError("provide either model or nlp")
        self.nlp = nlp if nlp is not None else spacy.load(model) if model else spacy.blank("en")
        if not any(name in self.nlp.pipe_names for name in ("parser", "senter", "sentencizer")):
            self.nlp.add_pipe("sentencizer")

    def extract(self, text: str) -> ResumeParseResult:
        text = clean_text(text)
        if not text:
            raise ValueError("resume text must not be empty")
        sections = _sections(text)
        header = sections["header"]
        warnings = []
        candidate = {}
        for line in header:
            label, sep, value = line.partition(":")
            if sep and label.casefold() in _LABELS and value.strip():
                candidate[_LABELS[label.casefold()]] = value.strip()
        header_text = "\n".join(header)
        # NER applies only to the contact header: employers and references aren't candidates.
        document = self.nlp(header_text)
        person = next((entity.text for entity in document.ents if entity.label_ == "PERSON"), None)
        if "full_name" not in candidate and person:
            candidate["full_name"] = person
        elif "full_name" not in candidate and header:
            for line in header[:5]:
                words = line.split()
                if (2 <= len(words) <= 5
                        and all(word.replace("-", "").replace("'", "").isalpha() for word in words)
                        and not _DEGREE.search(line) and not _ROLE_WORDS.search(line)):
                    candidate["full_name"] = line
                    warnings.append("Candidate name uses a first-line heuristic; review it.")
                    break
        email = _EMAIL.search(header_text)
        if email:
            candidate["email"] = email.group()
        for line in header:
            phone = re.search(r"(?:\+?\d[\d ()\-.]{5,}\d)", line)
            if (phone and 7 <= sum(c.isdigit() for c in phone.group()) <= 15
                    and not DATE_RANGE.search(line) and not _URL.search(line)):
                candidate["phone"] = phone.group().strip()
                break
        if sections.get("summary"):
            candidate["summary"] = " ".join(sections["summary"])
        if "ner" not in self.nlp.pipe_names and "entity_ruler" not in self.nlp.pipe_names:
            warnings.append("No trained NER pipeline configured; local rules are active.")
        resume = ResumeData(
            candidate=CandidateInfo(**candidate),
            work_experience=_experiences(sections.get("experience", []), warnings),
            education=_education(sections.get("education", [])),
            certifications=sections.get("certifications", []),
            projects=sections.get("projects", []),
            languages=[part.strip() for line in sections.get("languages", [])
                       for part in re.split(r"[,;]", line) if part.strip()],
        )
        if sections.get("education") and not resume.education:
            warnings.append("Education section could not be structured locally.")
        for match in _URL.finditer(text):
            try:
                link = TypeAdapter(HttpUrl).validate_python(match.group().rstrip(".,;:)"))
            except ValidationError:
                continue
            if link not in resume.links:
                resume.links.append(link)
        expected = ["candidate"]
        if sections.get("experience"):
            expected.append("work_experience")
        if sections.get("education"):
            expected.append("education")
        unresolved = unresolved_fields(resume, expected)
        return ResumeParseResult(resume=resume, warnings=warnings, unresolved_fields=unresolved)
