"""Request and response types for the backend."""

from datetime import date

from pydantic import Field, model_validator

from app.schemas.common import NonEmptyText, SchemaModel


class TextInput(SchemaModel):
    text: NonEmptyText = Field(max_length=1_000_000)


class AnalysisInput(SchemaModel):
    resume_id: NonEmptyText
    job_id: NonEmptyText
    as_of: date | None = None


class RankingInput(SchemaModel):
    job_id: NonEmptyText
    resume_ids: list[NonEmptyText] = Field(min_length=1, max_length=100)
    as_of: date | None = None

    @model_validator(mode="after")
    def distinct_resumes(self):
        if len(self.resume_ids) != len(set(self.resume_ids)):
            raise ValueError("resume_ids must be unique")
        return self


class SavedRecord(SchemaModel):
    id: str
    created_at: str
    data: dict


class SavedAnalysis(SavedRecord):
    resume_id: str
    job_id: str
