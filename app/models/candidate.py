"""Saved resume parse reports."""

from app.database.base import Base
from app.models.base_record import SavedRecordColumns


class Candidate(SavedRecordColumns, Base):
    __tablename__ = "resumes"
