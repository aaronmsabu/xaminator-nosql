"""
models/exam_hall.py — ExamHall Beanie document

Maps to the MongoDB collection ``exam_halls``.

Fields
------
name      : str           Unique hall name (e.g. "Hall A")
block     : str | None    Building block  (e.g. "Main Block")
floor     : int | None    Floor number
capacity  : int           Maximum number of seats (> 0)
is_active : bool          Soft-delete / deactivation flag
created_at / updated_at : datetime
"""

from datetime import datetime, timezone
from typing import Optional

from beanie import Document, Indexed
from pydantic import Field


class ExamHall(Document):
    """Represents a physical exam hall / room."""

    name: Indexed(str, unique=True)  # type: ignore[valid-type]
    block: Optional[str] = None
    floor: Optional[int] = None
    capacity: int                    # must be > 0 (validated in schema layer)
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "exam_halls"
