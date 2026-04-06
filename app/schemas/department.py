"""
schemas/department.py — Department request & response schemas

Key change from SQL version
---------------------------
``id`` is now a ``str`` (MongoDB ObjectId hex string) instead of ``int``.
The frontend treats IDs as opaque values so no JS changes are needed.
"""

from datetime import datetime

from pydantic import BaseModel, field_validator


class DepartmentCreate(BaseModel):
    name: str
    code: str

    @field_validator("code")
    @classmethod
    def uppercase_code(cls, v: str) -> str:
        return v.strip().upper()


class DepartmentResponse(BaseModel):
    id: str        # MongoDB ObjectId as hex string
    name: str
    code: str
    created_at: datetime

    model_config = {"from_attributes": True}
