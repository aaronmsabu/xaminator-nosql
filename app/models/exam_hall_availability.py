"""
models/exam_hall_availability.py — ExamHallAvailability Beanie document

Maps to the MongoDB collection ``exam_hall_availability``.

Tracks per-exam hall availability overrides.  If no record exists for an
(exam_id, hall_id) pair the hall is considered **available** by default
(backward-compatible behaviour identical to the SQL version).

Fields
------
exam_id      : str   ObjectId string of the Exam
hall_id      : str   ObjectId string of the ExamHall
is_available : bool  False = exclude from seat allocation for this exam
created_at / updated_at : datetime

Indexes
-------
A compound unique index on (exam_id, hall_id) enforces at most one record
per exam-hall pair (equivalent to the SQL UNIQUE KEY).
"""

from datetime import datetime, timezone
from typing import Annotated

from beanie import Document, Indexed
from pymongo import IndexModel, ASCENDING
from pydantic import Field


class ExamHallAvailability(Document):
    """Availability override for a single hall within a specific exam."""

    exam_id: str   # ObjectId string of Exam
    hall_id: str   # ObjectId string of ExamHall
    is_available: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "exam_hall_availability"
        indexes = [
            # Compound unique: one record per (exam, hall)
            IndexModel(
                [("exam_id", ASCENDING), ("hall_id", ASCENDING)],
                unique=True,
                name="uq_exam_hall",
            ),
        ]
