"""
models/seat_allocation.py — SeatAllocation Beanie document

Maps to the MongoDB collection ``seat_allocations``.

A SeatAllocation records a single student's physical seat assignment within
an ExamSession.

Fields
------
session_id  : str         ObjectId string of the ExamSession (always set)
exam_id     : str | None  ObjectId string of the student's specific Exam
student_id  : str         ObjectId string of the Student
hall_id     : str         ObjectId string of the ExamHall
seat_number : int         Physical seat number within the hall (1-based)
created_at / updated_at : datetime

Uniqueness invariants (enforced by compound MongoDB indexes)
------------------------------------------------------------
1. (session_id, student_id)           — one seat per student per session
2. (session_id, hall_id, seat_number) — one student per physical seat per session
"""

from datetime import datetime, timezone
from typing import Optional

from beanie import Document
from pymongo import IndexModel, ASCENDING
from pydantic import Field


class SeatAllocation(Document):
    """Student–seat assignment within an ExamSession."""

    session_id: str          # ObjectId string of ExamSession
    exam_id: Optional[str] = None   # ObjectId string of Exam (the student's paper)
    student_id: str          # ObjectId string of Student
    hall_id: str             # ObjectId string of ExamHall
    seat_number: int         # 1-based seat number within the hall
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "seat_allocations"
        indexes = [
            # One seat per student per session
            IndexModel(
                [("session_id", ASCENDING), ("student_id", ASCENDING)],
                unique=True,
                name="uq_alloc_session_student",
            ),
            # One student per physical seat per session
            IndexModel(
                [("session_id", ASCENDING), ("hall_id", ASCENDING), ("seat_number", ASCENDING)],
                unique=True,
                name="uq_alloc_session_hall_seat",
            ),
            # Fast lookup by session
            IndexModel([("session_id", ASCENDING)], name="idx_alloc_session"),
        ]
