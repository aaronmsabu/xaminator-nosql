"""
models/student.py — Student Beanie document

Maps to the MongoDB collection ``students``.

Fields
------
register_number : str   Unique student registration number
full_name       : str   Full display name
email           : str   Optional unique e-mail address
department_id   : str   PydanticObjectId of the parent Department document
semester        : int   Academic semester (1–12)
is_active       : bool  Soft-delete flag
created_at      : datetime
updated_at      : datetime

NoSQL note
----------
We store ``department_id`` as a plain string (ObjectId hex) rather than a
Beanie ``Link`` field so that partial lookups remain fast and we avoid
eager-loading the full department on every student query.  The department
name is denormalised only in response payloads when needed.
"""

from datetime import datetime, timezone
from typing import Optional

from beanie import Document, Indexed
from pydantic import Field


class Student(Document):
    """Represents a student enrolled in a department."""

    register_number: Indexed(str, unique=True)  # type: ignore[valid-type]
    full_name: str
    email: Optional[Indexed(str, unique=True)] = None  # type: ignore[valid-type]
    department_id: Indexed(str)  # type: ignore[valid-type]  — ObjectId string of Department
    semester: int  # 1–12
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "students"
        indexes = [
            # Compound index used by seating filter (dept + active + semester)
            [("department_id", 1), ("is_active", 1), ("semester", 1)],
        ]
