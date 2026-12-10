"""Explicit environment configuration; LLM use is disabled by default."""

import os
from collections.abc import Mapping
from typing import Self
from pathlib import Path

from pydantic import Field, model_validator

from app.schemas.common import NonEmptyText, SchemaModel
from app.schemas.parsing import LLMMode


class ParsingSettings(SchemaModel):
    spacy_model: NonEmptyText | None = None
    llm_mode: LLMMode = "disabled"
    ollama_model: NonEmptyText | None = None
    ollama_base_url: NonEmptyText = "http://localhost:11434"
    llm_timeout: float = Field(default=60, gt=0, le=300, allow_inf_nan=False)
    llm_max_input_chars: int = Field(default=100_000, gt=0)

    @model_validator(mode="after")
    def enabled_model_required(self) -> Self:
        if self.llm_mode != "disabled" and self.ollama_model is None:
            raise ValueError("OLLAMA_MODEL is required when RESUME_LLM_MODE is enabled")
        return self

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Self:
        values = os.environ if environ is None else environ
        names = {"spacy_model": "SPACY_MODEL", "llm_mode": "RESUME_LLM_MODE",
                 "ollama_model": "OLLAMA_MODEL", "ollama_base_url": "OLLAMA_BASE_URL",
                 "llm_timeout": "LLM_TIMEOUT", "llm_max_input_chars": "LLM_MAX_INPUT_CHARS"}
        return cls.model_validate({field: values[name] for field, name in names.items()
                                   if values.get(name, "").strip()})


class BackendSettings(SchemaModel):
    database_path: Path = Path("data/analyzer.db")
    api_keys: list[NonEmptyText] = Field(default_factory=list, min_length=1)
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, gt=0, le=50 * 1024 * 1024)
    max_text_chars: int = Field(default=100_000, gt=0, le=1_000_000)
    ocr_enabled: bool = False

    @model_validator(mode="after")
    def strong_keys(self) -> Self:
        if any(len(key) < 24 for key in self.api_keys):
            raise ValueError("Each ANALYZER_API_KEYS value must have at least 24 characters")
        return self

    @classmethod
    def from_env(cls) -> Self:
        return cls(
            database_path=os.environ.get("ANALYZER_DATABASE_PATH", "data/analyzer.db"),
            api_keys=[key.strip() for key in os.environ.get("ANALYZER_API_KEYS", "").split(",") if key.strip()],
            max_upload_bytes=os.environ.get("ANALYZER_MAX_UPLOAD_BYTES", 10 * 1024 * 1024),
            max_text_chars=os.environ.get("ANALYZER_MAX_TEXT_CHARS", 100_000),
            ocr_enabled=os.environ.get("ANALYZER_OCR_ENABLED", "false"),
        )
