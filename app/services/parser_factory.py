"""One composition boundary for provider selection and parser configuration."""

from app.core.config import ParsingSettings
from app.services.nlp_resume_extractor import SpacyResumeExtractor
from app.services.ollama_extractor import OllamaHTTPTransport, OllamaResumeExtractor
from app.services.resume_parser import ResumeParser


def create_resume_parser(settings: ParsingSettings | None = None) -> ResumeParser:
    settings = settings if settings is not None else ParsingSettings.from_env()
    llm = None
    if settings.llm_mode != "disabled":
        llm = OllamaResumeExtractor(
            model=settings.ollama_model,
            transport=OllamaHTTPTransport(settings.ollama_base_url, timeout=settings.llm_timeout),
            max_input_chars=settings.llm_max_input_chars,
        )
    return ResumeParser(nlp_extractor=SpacyResumeExtractor(model=settings.spacy_model),
                        llm_extractor=llm, llm_mode=settings.llm_mode)
