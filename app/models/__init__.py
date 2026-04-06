"""
models/__init__.py

Convenience re-exports of all Beanie Document models.

Importing this module (``import app.models``) gives Beanie's init_beanie()
call a single list of all document classes it must register with MongoDB.
Order does not matter for MongoDB (no foreign-key checks), but keeping it
consistent aids readability.
"""

from app.models.department import Department             # noqa: F401
from app.models.student import Student                   # noqa: F401
from app.models.exam_hall import ExamHall                # noqa: F401
from app.models.exam_session import ExamSession          # noqa: F401
from app.models.exam import Exam                         # noqa: F401
from app.models.exam_hall_availability import ExamHallAvailability  # noqa: F401
from app.models.seat_allocation import SeatAllocation    # noqa: F401
from app.models.user import User                         # noqa: F401

# Handy list for init_beanie(document_models=...)
ALL_MODELS = [
    Department,
    Student,
    ExamHall,
    ExamSession,
    Exam,
    ExamHallAvailability,
    SeatAllocation,
    User,
]
