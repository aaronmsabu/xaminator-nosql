"""
schemas/exam_session.py — ExamSession request & response schemas
"""

from datetime import date, datetime, time
from typing import List

from pydantic import BaseModel, field_validator


class ExamSessionCreate(BaseModel):
    title: str
    exam_date: date
    start_time: time
    end_time: time
    academic_year: str

    @field_validator("end_time")
    @classmethod
    def end_after_start(cls, v, info):
        if "start_time" in info.data and v <= info.data["start_time"]:
            raise ValueError("end_time must be after start_time")
        return v


class ExamSessionResponse(BaseModel):
    id: str
    title: str
    exam_date: date
    start_time: time
    end_time: time
    academic_year: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


# ─── Multi-batch seating request types ──────────────────────────────────────

class BatchSeatingInput(BaseModel):
    """One (exam, student list) pair for a multi-exam seating session."""
    exam_id: str          # ObjectId string
    student_ids: List[str]  # list of Student ObjectId strings


class GenerateSessionSeatingRequest(BaseModel):
    """
    Request body for POST /generate-seating/session.

    session_id : ObjectId of the ExamSession
    hall_ids   : list of ExamHall ObjectIds available for this session
    batches    : one BatchSeatingInput per department exam in this session
    """
    session_id: str
    hall_ids: List[str]
    batches: List[BatchSeatingInput]
