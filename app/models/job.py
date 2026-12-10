"""Saved job descriptions."""

from app.database.base import Base
from app.models.base_record import SavedRecordColumns


class Job(SavedRecordColumns, Base):
    __tablename__ = "jobs"
