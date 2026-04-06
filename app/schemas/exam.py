"""
schemas/exam.py — Exam request & response schemas

``department_id`` and ``session_id`` are now Optional[str] (ObjectId strings).
"""

from datetime import date, datetime, time
from typing import Optional

from pydantic import BaseModel, field_validator, model_validator

_VALID_STATUSES = {"scheduled", "ongoing", "completed", "cancelled"}


class ExamCreate(BaseModel):
    title: str
    exam_date: date
    start_time: time
    end_time: time
    academic_year: str
    semester: int
    department_id: Optional[str] = None    # ObjectId string
    session_id: Optional[str] = None       # ObjectId string

    @field_validator("semester")
    @classmethod
    def validate_semester(cls, v: int) -> int:
        if not 1 <= v <= 12:
            raise ValueError("Semester must be between 1 and 12")
        return v

    @model_validator(mode="after")
    def validate_times(self) -> "ExamCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class ExamStatusUpdate(BaseModel):
    status: str

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        if v not in _VALID_STATUSES:
            raise ValueError(f"status must be one of {sorted(_VALID_STATUSES)}")
        return v


class ExamResponse(BaseModel):
    id: str
    title: str
    exam_date: date
    start_time: time
    end_time: time
    academic_year: str
    semester: int
    department_id: Optional[str]
    session_id: Optional[str] = None
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}
