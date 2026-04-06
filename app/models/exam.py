"""
models/exam.py — Exam Beanie document

Maps to the MongoDB collection ``exams``.

An Exam represents a *department-specific* exam paper scheduled within an
ExamSession.  When ``department_id`` is None the exam applies to all
departments.  When ``session_id`` is None the exam is standalone (legacy path).

Fields
------
title         : str
exam_date     : date
start_time    : time
end_time      : time        Must be after start_time
academic_year : str
semester      : int         1–12
department_id : str | None  ObjectId string of the Department (None = all depts)
session_id    : str | None  ObjectId string of the ExamSession
status        : str         scheduled | ongoing | completed | cancelled
created_at / updated_at : datetime
"""

from datetime import date, datetime, time, timezone
from typing import Optional

from beanie import Document, Indexed
from pydantic import Field


class Exam(Document):
    """A single (department, semester) exam paper."""

    title: str
    exam_date: Indexed(date)  # type: ignore[valid-type]
    start_time: time
    end_time: time
    academic_year: str
    semester: int                           # 1–12
    department_id: Optional[Indexed(str)] = None  # type: ignore[valid-type]
    session_id: Optional[Indexed(str)] = None     # type: ignore[valid-type]
    status: Indexed(str) = "scheduled"            # type: ignore[valid-type]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "exams"
