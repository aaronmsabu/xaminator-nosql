"""
models/department.py — Department Beanie document

Maps to the MongoDB collection ``departments``.

Fields
------
name : str        Unique department name  (e.g. "Computer Science")
code : str        Unique short code       (e.g. "CS")
created_at : datetime
updated_at : datetime
"""

from datetime import datetime, timezone
from typing import Optional

from beanie import Document, Indexed
from pydantic import Field


class Department(Document):
    """Represents an academic department."""

    name: Indexed(str, unique=True)  # type: ignore[valid-type]
    code: Indexed(str, unique=True)  # type: ignore[valid-type]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "departments"  # MongoDB collection name

    class Config:
        json_schema_extra = {
            "example": {
                "name": "Computer Science",
                "code": "CS",
            }
        }
