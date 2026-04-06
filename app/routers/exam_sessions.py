"""
routers/exam_sessions.py — ExamSession CRUD endpoints

POST /sessions/        Create an exam session
GET  /sessions/        List exam sessions
GET  /sessions/{id}    Get a session by ID
"""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status

from app.auth import get_current_user
from app.models.exam_session import ExamSession
from app.models.user import User
from app.schemas.exam_session import ExamSessionCreate, ExamSessionResponse

router = APIRouter()


def _to_resp(s: ExamSession) -> ExamSessionResponse:
    return ExamSessionResponse(
        id=str(s.id),
        title=s.title,
        exam_date=s.exam_date,
        start_time=s.start_time,
        end_time=s.end_time,
        academic_year=s.academic_year,
        status=s.status,
        created_at=s.created_at,
    )


@router.post(
    "/",
    response_model=ExamSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an exam session",
)
async def create_exam_session(
    payload: ExamSessionCreate,
    _: User = Depends(get_current_user),
):
    """
    Create a new physical exam session (shared time-slot).

    Multiple department-specific Exam documents can then reference this
    session, and SeatAllocation documents are keyed by ``session_id`` to
    guarantee no seat is double-booked within the session.
    """
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=400, detail="end_time must be after start_time")

    now = datetime.now(timezone.utc)
    session_obj = ExamSession(
        title=payload.title,
        exam_date=payload.exam_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        academic_year=payload.academic_year,
        status="scheduled",
        created_at=now,
        updated_at=now,
    )
    await session_obj.insert()
    return _to_resp(session_obj)


@router.get(
    "/",
    response_model=List[ExamSessionResponse],
    summary="List exam sessions",
)
async def list_exam_sessions(
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 100,
    _: User = Depends(get_current_user),
):
    """Return exam sessions ordered by date descending."""
    query: dict = {}
    if status:
        query["status"] = status
    sessions = (
        await ExamSession.find(query)
        .sort("exam_date", -1)
        .skip(skip)
        .limit(limit)
        .to_list()
    )
    return [_to_resp(s) for s in sessions]


@router.get(
    "/{session_id}",
    response_model=ExamSessionResponse,
    summary="Get an exam session by ID",
)
async def get_exam_session(
    session_id: str,
    _: User = Depends(get_current_user),
):
    session_obj = await ExamSession.get(session_id)
    if not session_obj:
        raise HTTPException(status_code=404, detail="Exam session not found")
    return _to_resp(session_obj)
