"""
routers/students.py — Student CRUD + bulk upload endpoints

GET    /students/             List / filter students
POST   /students/             Create a student
GET    /students/count        Count students with filters
GET    /students/template.csv Download CSV template
POST   /students/bulk         Bulk import CSV/Excel
GET    /students/{id}         Get a single student
PATCH  /students/{id}         Update a student
DELETE /students/{id}         Delete a student
"""

import re
from datetime import datetime, timezone
from enum import Enum
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response

from app.auth import get_current_user
from app.models.department import Department
from app.models.student import Student
from app.models.user import User
from app.schemas.student import StudentCreate, StudentResponse, StudentUpdate
from app.utils.file_parser import generate_csv_template, parse_upload_file

router = APIRouter()


class OnDuplicateAction(str, Enum):
    skip = "skip"
    update = "update"


def _to_resp(s: Student) -> StudentResponse:
    return StudentResponse(
        id=str(s.id),
        register_number=s.register_number,
        full_name=s.full_name,
        email=s.email,
        department_id=s.department_id,
        semester=s.semester,
        is_active=s.is_active,
        created_at=s.created_at,
    )


@router.post(
    "/",
    response_model=StudentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a student",
)
async def create_student(
    payload: StudentCreate,
    _: User = Depends(get_current_user),
):
    """Add a single student record."""
    if not await Department.get(payload.department_id):
        raise HTTPException(status_code=404, detail="Department not found")
    if await Student.find_one(Student.register_number == payload.register_number):
        raise HTTPException(status_code=400, detail="Register number already exists")

    now = datetime.now(timezone.utc)
    student = Student(
        register_number=payload.register_number,
        full_name=payload.full_name,
        email=payload.email,
        department_id=payload.department_id,
        semester=payload.semester,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    await student.insert()
    return _to_resp(student)


@router.get(
    "/count",
    summary="Count students matching filters",
)
async def count_students(
    department_id: Optional[str] = None,
    semester: Optional[int] = None,
    is_active: Optional[bool] = True,
    _: User = Depends(get_current_user),
):
    """Return the number of students matching the given filters."""
    query: dict = {}
    if department_id is not None:
        query["department_id"] = department_id
    if semester is not None:
        query["semester"] = semester
    if is_active is not None:
        query["is_active"] = is_active
    count = await Student.find(query).count()
    return {"count": count}


@router.get(
    "/template.csv",
    summary="Download CSV upload template",
)
def download_student_template():
    """Return a pre-populated CSV template for bulk student import."""
    headers = ["register_number", "full_name", "email", "department_id", "semester"]
    examples = [
        ["REG001", "John Doe", "john@example.com", "<dept_objectid>", "3"],
        ["REG002", "Jane Smith", "jane@example.com", "<dept_objectid>", "5"],
    ]
    csv_content = generate_csv_template(headers, examples)
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=students_template.csv"},
    )


@router.post(
    "/bulk",
    summary="Bulk import students from CSV or Excel",
)
async def bulk_upload_students(
    file: UploadFile = File(...),
    on_duplicate: OnDuplicateAction = Query(OnDuplicateAction.skip),
    _: User = Depends(get_current_user),
):
    """
    Bulk import students from a ``.csv`` or ``.xlsx`` file.

    Expected columns:
    ``register_number``, ``full_name``, ``email`` (optional),
    ``department_id`` (MongoDB ObjectId), ``semester``

    **on_duplicate** behaviour:
    - ``skip``   — silently skip rows where register_number already exists
    - ``update`` — update matching existing records with the uploaded values
    """
    rows = await parse_upload_file(file)
    if not rows:
        raise HTTPException(status_code=400, detail="No data rows found in the file")

    # Pre-fetch departments keyed by their ObjectId string for fast lookup
    all_depts = await Department.find_all().to_list()
    dept_by_id = {str(d.id): d for d in all_depts}
    dept_by_code = {d.code.upper(): d for d in all_depts}
    dept_by_name = {d.name.upper(): d for d in all_depts}

    # Pre-fetch existing students for fast duplicate check
    existing: dict = {s.register_number: s for s in await Student.find_all().to_list()}

    inserted = updated = skipped = 0
    errors: list = []
    now = datetime.now(timezone.utc)

    for row_idx, row in enumerate(rows, start=2):
        try:
            reg_num = row.get("register_number", "").strip().upper()
            if not reg_num:
                errors.append({"row": row_idx, "field": "register_number", "message": "Required"})
                continue
            if not re.match(r"^[A-Z0-9]{5,20}$", reg_num):
                errors.append({"row": row_idx, "field": "register_number", "message": "5-20 alphanumeric chars"})
                continue

            full_name = row.get("full_name", "").strip()
            if not full_name:
                errors.append({"row": row_idx, "field": "full_name", "message": "Required"})
                continue

            email = row.get("email", "").strip() or None

            # Resolve department — accept ObjectId string, code, or name
            dept_id_raw = row.get("department_id", "").strip()
            dept_code = row.get("department_code", "").strip().upper()
            dept_name = row.get("department", "").strip().upper()

            dept = None
            if dept_id_raw in dept_by_id:
                dept = dept_by_id[dept_id_raw]
            elif dept_code and dept_code in dept_by_code:
                dept = dept_by_code[dept_code]
            elif dept_name and dept_name in dept_by_name:
                dept = dept_by_name[dept_name]

            if not dept:
                errors.append({"row": row_idx, "field": "department_id", "message": f"Department not found: {dept_id_raw or dept_code or dept_name}"})
                continue

            semester_str = row.get("semester", "").strip()
            try:
                semester = int(semester_str)
                if not 1 <= semester <= 12:
                    raise ValueError
            except ValueError:
                errors.append({"row": row_idx, "field": "semester", "message": "Must be 1–12"})
                continue

            dept_id_str = str(dept.id)

            if reg_num in existing:
                if on_duplicate == OnDuplicateAction.skip:
                    skipped += 1
                    continue
                s = existing[reg_num]
                await s.set({
                    Student.full_name: full_name,
                    Student.email: email,
                    Student.department_id: dept_id_str,
                    Student.semester: semester,
                    Student.updated_at: now,
                })
                updated += 1
            else:
                s = Student(
                    register_number=reg_num,
                    full_name=full_name,
                    email=email,
                    department_id=dept_id_str,
                    semester=semester,
                    is_active=True,
                    created_at=now,
                    updated_at=now,
                )
                await s.insert()
                existing[reg_num] = s
                inserted += 1

        except Exception as exc:
            errors.append({"row": row_idx, "field": "general", "message": str(exc)})

    return {
        "inserted": inserted,
        "updated": updated,
        "skipped": skipped,
        "errors": errors,
        "total_processed": inserted + updated + skipped + len(errors),
    }


@router.get(
    "/",
    response_model=List[StudentResponse],
    summary="List / search students",
)
async def list_students(
    department_id: Optional[str] = None,
    semester: Optional[int] = None,
    is_active: Optional[bool] = None,
    search: Optional[str] = None,
    skip: int = 0,
    limit: int = 10000,
    _: User = Depends(get_current_user),
):
    """
    Return students with optional filtering.

    Filters:
    - **department_id** — ObjectId string of the department
    - **semester** — 1–12
    - **is_active** — true/false
    - **search** — partial match on name or register number (case-insensitive)
    """
    query: dict = {}
    if department_id is not None:
        query["department_id"] = department_id
    if semester is not None:
        query["semester"] = semester
    if is_active is not None:
        query["is_active"] = is_active
    if search:
        query["$or"] = [
            {"full_name": {"$regex": search, "$options": "i"}},
            {"register_number": {"$regex": search, "$options": "i"}},
        ]

    students = (
        await Student.find(query)
        .sort("register_number", 1)
        .skip(skip)
        .limit(limit)
        .to_list()
    )
    return [_to_resp(s) for s in students]


@router.get(
    "/{student_id}",
    response_model=StudentResponse,
    summary="Get a student by ID",
)
async def get_student(
    student_id: str,
    _: User = Depends(get_current_user),
):
    student = await Student.get(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    return _to_resp(student)


@router.patch(
    "/{student_id}",
    response_model=StudentResponse,
    summary="Update a student",
)
async def update_student(
    student_id: str,
    payload: StudentUpdate,
    _: User = Depends(get_current_user),
):
    """Partially update student fields (PATCH semantics)."""
    student = await Student.get(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    updates = payload.model_dump(exclude_unset=True)
    updates["updated_at"] = datetime.now(timezone.utc)
    await student.set(updates)
    await student.sync()
    return _to_resp(student)


@router.delete(
    "/{student_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a student",
)
async def delete_student(
    student_id: str,
    _: User = Depends(get_current_user),
):
    student = await Student.get(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    await student.delete()
