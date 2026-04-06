"""
schemas/seat_allocation.py — SeatAllocation request & response schemas

All ID fields are ``str`` (MongoDB ObjectId hex strings).
"""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel


# ─── Legacy single-exam (backward compat) ────────────────────────────────────

class GenerateSeatingRequest(BaseModel):
    """Legacy: generate seating keyed to a single exam."""
    exam_id: str                          # ObjectId string
    student_ids: Optional[List[str]] = None  # ObjectId strings


# ─── Session-based (primary path) ────────────────────────────────────────────

class BatchSeatingInput(BaseModel):
    """One (exam, student list) pair for a multi-exam seating session."""
    exam_id: str
    student_ids: List[str]


class GenerateSessionSeatingRequest(BaseModel):
    session_id: str
    hall_ids: List[str]
    batches: List[BatchSeatingInput]


# ─── Response models ──────────────────────────────────────────────────────────

class SeatAllocationResponse(BaseModel):
    id: str
    session_id: str
    exam_id: Optional[str]
    student_id: str
    hall_id: str
    seat_number: int
    created_at: datetime

    model_config = {"from_attributes": True}


class SeatAllocationDetail(BaseModel):
    """Enriched allocation row with human-readable names."""
    id: str
    seat_number: int
    hall_name: str
    student_name: str
    register_number: str
    department_name: str
    exam_title: Optional[str] = None


class SeatingResponse(BaseModel):
    session_id: str
    total_allocated: int
    allocations: List[SeatAllocationDetail]
