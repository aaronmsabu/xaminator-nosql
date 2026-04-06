"""
routers/departments.py — Department CRUD endpoints

GET    /departments/          List all departments
POST   /departments/          Create a department
GET    /departments/{id}      Get a single department
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from datetime import datetime, timezone

from app.auth import get_current_user
from app.models.department import Department
from app.models.user import User
from app.schemas.department import DepartmentCreate, DepartmentResponse

router = APIRouter()


def _to_resp(dept: Department) -> DepartmentResponse:
    return DepartmentResponse(
        id=str(dept.id),
        name=dept.name,
        code=dept.code,
        created_at=dept.created_at,
    )


@router.post(
    "/",
    response_model=DepartmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new department",
)
async def create_department(
    payload: DepartmentCreate,
    _: User = Depends(get_current_user),
):
    """
    Create an academic department.

    - **name** and **code** must both be unique.
    - ``code`` is automatically upper-cased.
    """
    existing = await Department.find_one(
        {"$or": [{"name": payload.name}, {"code": payload.code}]}
    )
    if existing:
        raise HTTPException(
            status_code=400,
            detail="A department with this name or code already exists",
        )
    dept = Department(
        name=payload.name,
        code=payload.code,
    )
    await dept.insert()
    return _to_resp(dept)


@router.get(
    "/",
    response_model=List[DepartmentResponse],
    summary="List all departments",
)
async def list_departments(
    skip: Optional[int] = 0,
    limit: Optional[int] = 100,
    _: User = Depends(get_current_user),
):
    """Return all departments ordered by name, with optional pagination."""
    depts = (
        await Department.find_all()
        .sort("name", 1)
        .skip(skip)
        .limit(limit)
        .to_list()
    )
    return [_to_resp(d) for d in depts]


@router.get(
    "/{department_id}",
    response_model=DepartmentResponse,
    summary="Get a single department by ID",
)
async def get_department(
    department_id: str,
    _: User = Depends(get_current_user),
):
    """Retrieve a department by its MongoDB ObjectId string."""
    dept = await Department.get(department_id)
    if not dept:
        raise HTTPException(status_code=404, detail="Department not found")
    return _to_resp(dept)
