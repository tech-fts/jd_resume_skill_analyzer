"""Compose local NLP, optional LLM fallback, and the shared skill vocabulary."""

from pydantic import ValidationError

from app.schemas.parsing import LLMMode, ResumeParseResult
from app.schemas.resume import ResumeData
from app.services.extraction_contracts import NLPResumeExtractor, SkillExtractionService
from app.services.llm_extractor import LLMExtractionError, LLMResumeExtractor, validate_extraction
from app.services.nlp_resume_extractor import SpacyResumeExtractor
from app.services.skill_extractor import SkillExtractor
from app.utils.text_cleaner import clean_text, comparison_key


def _merge_missing(local: ResumeData, extracted: ResumeData) -> ResumeData:
    """Fill unknown scalars/records; preserve locally extracted facts and ordering."""
    data = local.model_dump()
    for field, value in extracted.candidate.model_dump().items():
        if data["candidate"][field] is None and value is not None:
            data["candidate"][field] = value
    for field in ("work_experience", "education"):
        if not data[field]:
            data[field] = extracted.model_dump()[field]
    for field in ("certifications", "projects", "languages", "links"):
        seen = {comparison_key(str(value)) for value in data[field]}
        for value in getattr(extracted, field):
            key = comparison_key(str(value))
            if key not in seen:
                data[field].append(value)
                seen.add(key)
    return ResumeData.model_validate(data)


class ResumeParser:
    def __init__(self, *, nlp_extractor: NLPResumeExtractor | None = None,
                 skill_extractor: SkillExtractionService | None = None,
                 llm_extractor: LLMResumeExtractor | None = None,
                 llm_mode: LLMMode = "disabled"):
        if llm_mode not in {"disabled", "fallback", "always"}:
            raise ValueError("unsupported LLM mode")
        if llm_mode != "disabled" and llm_extractor is None:
            raise ValueError("an LLM extractor is required when LLM mode is enabled")
        self.nlp = nlp_extractor if nlp_extractor is not None else SpacyResumeExtractor()
        self.skills = skill_extractor if skill_extractor is not None else SkillExtractor()
        self.llm = llm_extractor
        self.llm_mode = llm_mode

    def parse(self, raw_text: str) -> ResumeData:
        return self.parse_with_report(raw_text).resume

    def parse_with_report(self, raw_text: str) -> ResumeParseResult:
        text = clean_text(raw_text)
        if not text:
            raise ValueError("resume text must not be empty")
        report = ResumeParseResult.model_validate(self.nlp.extract(text).model_dump())
        needs_fallback = bool(report.unresolved_fields)
        if self.llm_mode == "always" or (self.llm_mode == "fallback" and needs_fallback):
            try:
                extracted = validate_extraction(self.llm.extract(text), text)
                report.resume = _merge_missing(report.resume, extracted.resume)
                report.evidence = extracted.evidence
                report.llm_used = True
                report.unresolved_fields = [field for field in report.unresolved_fields
                                            if not (report.resume.candidate.full_name if field == "candidate"
                                                    else getattr(report.resume, field))]
            except (LLMExtractionError, ValidationError):
                # No response contents or resume PII are put into diagnostics.
                report.warnings.append("LLM extraction failed validation or was unavailable; local results retained.")
        # Only the shared vocabulary and source text can establish canonical skills.
        report.resume.normalized_skills = self.skills.extract(text)
        report.resume.technical_skills = [skill.original_name for skill in report.resume.normalized_skills
                                         if skill.skill_type in {"technical", "tool"}]
        for experience in report.resume.work_experience:
            source = " ".join(filter(None, [experience.job_title, *experience.responsibilities]))
            experience.technologies = [skill.normalized_name for skill in self.skills.extract(source)
                                       if skill.skill_type in {"technical", "tool"}]
        return ResumeParseResult.model_validate(report.model_dump())


def parse_resume(text: str, **kwargs) -> ResumeData:
    """Reuse ResumeParser for batches to avoid reloading spaCy and the taxonomy."""
    return ResumeParser(**kwargs).parse(text)
