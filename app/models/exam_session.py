"""
models/exam_session.py — ExamSession Beanie document

Maps to the MongoDB collection ``exam_sessions``.

An ExamSession is a *physical time-slot* during which multiple department-
specific exams are held simultaneously in shared halls.  Multiple Exam
documents reference the same ExamSession.  SeatAllocation documents are
keyed by ``session_id`` to guarantee no two students share the same
physical seat within the same session, even across different exams.

Fields
------
title         : str    Human-readable label (e.g. "Nov 2025 End Sem — Day 1, 9AM")
exam_date     : date
start_time    : time
end_time      : time   Must be after start_time
academic_year : str    (e.g. "2025-26")
status        : str    One of: scheduled | ongoing | completed | cancelled
created_at / updated_at : datetime
"""

from datetime import date, datetime, time, timezone

from beanie import Document, Indexed
from pydantic import Field

_VALID_STATUSES = {"scheduled", "ongoing", "completed", "cancelled"}


class ExamSession(Document):
    """A shared physical seating event spanning multiple department exams."""

    title: str
    exam_date: Indexed(date)  # type: ignore[valid-type]
    start_time: time
    end_time: time
    academic_year: str
    status: Indexed(str) = "scheduled"  # type: ignore[valid-type]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "exam_sessions"
