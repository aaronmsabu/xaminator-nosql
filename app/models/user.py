"""
models/user.py — User Beanie document

Maps to the MongoDB collection ``users``.

Stores admin / invigilator accounts.  Passwords are stored as bcrypt hashes —
never in plain text.

Fields
------
username        : str        Unique login handle
email           : str | None Optional unique e-mail
hashed_password : str        bcrypt hash
full_name       : str | None Display name
role            : UserRole   admin | invigilator | student
is_active       : bool       Soft-disable account
created_at / updated_at : datetime
"""

import enum
from datetime import datetime, timezone
from typing import Optional

from beanie import Document, Indexed
from pydantic import Field


class UserRole(str, enum.Enum):
    """Supported user roles."""
    admin = "admin"
    invigilator = "invigilator"
    student = "student"


class User(Document):
    """An authenticated system user (exam cell admin or invigilator)."""

    username: Indexed(str, unique=True)         # type: ignore[valid-type]
    email: Optional[Indexed(str, unique=True)] = None  # type: ignore[valid-type]
    hashed_password: str
    full_name: Optional[str] = None
    role: UserRole = UserRole.admin
    is_active: bool = True
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    class Settings:
        name = "users"
