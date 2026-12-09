"""Validation primitives shared by resume and job description schemas."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator


NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class SchemaModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class OptionalInfoModel(SchemaModel):
    """For information records whose fields are optional text."""

    @field_validator("*", mode="before")
    @classmethod
    def blank_information_is_unknown(cls, value):
        if isinstance(value, str) and not value.strip():
            return None
        return value
