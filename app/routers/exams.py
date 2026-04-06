"""
routers/exams.py — Exam CRUD + bulk upload endpoints

GET    /exams/             List exams
POST   /exams/             Create an exam
GET    /exams/template.csv Download CSV template
POST   /exams/bulk         Bulk import
GET    /exams/{id}         Get exam by ID
PATCH  /exams/{id}/status  Update exam status
"""

from datetime import datetime as dt
from datetime import timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response

from app.auth import get_current_user
from app.models.department import Department
from app.models.exam import Exam
from app.models.user import User
from app.schemas.exam import ExamCreate, ExamResponse, ExamStatusUpdate
from app.utils.file_parser import generate_csv_template, parse_upload_file

router = APIRouter()


def _to_resp(exam: Exam) -> ExamResponse:
    return ExamResponse(
        id=str(exam.id),
        title=exam.title,
        exam_date=exam.exam_date,
        start_time=exam.start_time,
        end_time=exam.end_time,
        academic_year=exam.academic_year,
        semester=exam.semester,
        department_id=exam.department_id,
        session_id=exam.session_id,
        status=exam.status,
        created_at=exam.created_at,
    )


@router.post(
    "/",
    response_model=ExamResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an exam",
)
async def create_exam(
    payload: ExamCreate,
    _: User = Depends(get_current_user),
):
    """Schedule a new exam.  If ``department_id`` is omitted the exam applies to all departments."""
    if payload.department_id and not await Department.get(payload.department_id):
        raise HTTPException(status_code=404, detail="Department not found")

    now = dt.now(timezone.utc)
    exam = Exam(
        title=payload.title,
        exam_date=payload.exam_date,
        start_time=payload.start_time,
        end_time=payload.end_time,
        academic_year=payload.academic_year,
        semester=payload.semester,
        department_id=payload.department_id,
        session_id=payload.session_id,
        status="scheduled",
        created_at=now,
        updated_at=now,
    )
    await exam.insert()
    return _to_resp(exam)


@router.get(
    "/",
    response_model=List[ExamResponse],
    summary="List exams",
)
async def list_exams(
    status: Optional[str] = None,
    department_id: Optional[str] = None,
    semester: Optional[int] = None,
    skip: int = 0,
    limit: int = 10000,
    _: User = Depends(get_current_user),
):
    """Return exams ordered by date descending, with optional filters."""
    query: dict = {}
    if status:
        query["status"] = status
    if department_id is not None:
        query["department_id"] = department_id
    if semester is not None:
        query["semester"] = semester

    exams = (
        await Exam.find(query)
        .sort("exam_date", -1)
        .skip(skip)
        .limit(limit)
        .to_list()
    )
    return [_to_resp(e) for e in exams]


@router.get(
    "/template.csv",
    summary="Download CSV upload template",
)
def download_exam_template():
    headers = ["title", "exam_date", "start_time", "end_time",
               "academic_year", "semester", "department_id"]
    examples = [
        ["Mathematics Final", "2026-04-15", "09:00", "12:00",
         "2025-26", "4", "<dept_objectid>"],
        ["Physics Midterm", "2026-04-16", "14:00", "16:00",
         "2025-26", "2", ""],
    ]
    csv_content = generate_csv_template(headers, examples)
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=exams_template.csv"},
    )


@router.post(
    "/bulk",
    summary="Bulk import exams from CSV or Excel",
)
async def bulk_upload_exams(
    file: UploadFile = File(...),
    _: User = Depends(get_current_user),
):
    """
    Bulk import exams from a ``.csv`` or ``.xlsx`` file.

    Expected columns: ``title``, ``exam_date`` (YYYY-MM-DD),
    ``start_time`` (HH:MM), ``end_time`` (HH:MM), ``academic_year``,
    ``semester``, ``department_id`` (ObjectId string, optional).

    Duplicate rows (same title + date + semester + department) are skipped.
    """
    rows = await parse_upload_file(file)
    if not rows:
        raise HTTPException(status_code=400, detail="No data rows found in the file")

    all_depts = await Department.find_all().to_list()
    dept_by_id = {str(d.id): d for d in all_depts}
    dept_by_code = {d.code.upper(): d for d in all_depts}
    dept_by_name = {d.name.upper(): d for d in all_depts}

    inserted = skipped = 0
    errors: list = []
    now = dt.now(timezone.utc)

    for row_idx, row in enumerate(rows, start=2):
        try:
            title = row.get("title", "").strip()
            if not title:
                errors.append({"row": row_idx, "field": "title", "message": "Required"})
                continue

            date_str = row.get("exam_date", "").strip()
            try:
                exam_date = dt.strptime(date_str, "%Y-%m-%d").date()
            except ValueError:
                errors.append({"row": row_idx, "field": "exam_date", "message": "Use YYYY-MM-DD"})
                continue

            start_str = row.get("start_time", "").strip()
            try:
                fmt = "%H:%M" if len(start_str) == 5 else "%H:%M:%S"
                start_time = dt.strptime(start_str, fmt).time()
            except ValueError:
                errors.append({"row": row_idx, "field": "start_time", "message": "Use HH:MM"})
                continue

            end_str = row.get("end_time", "").strip()
            try:
                fmt = "%H:%M" if len(end_str) == 5 else "%H:%M:%S"
                end_time = dt.strptime(end_str, fmt).time()
            except ValueError:
                errors.append({"row": row_idx, "field": "end_time", "message": "Use HH:MM"})
                continue

            if end_time <= start_time:
                errors.append({"row": row_idx, "field": "end_time", "message": "Must be after start_time"})
                continue

            academic_year = row.get("academic_year", "").strip()
            if not academic_year:
                errors.append({"row": row_idx, "field": "academic_year", "message": "Required"})
                continue

            try:
                semester = int(row.get("semester", "").strip())
                if not 1 <= semester <= 12:
                    raise ValueError
            except ValueError:
                errors.append({"row": row_idx, "field": "semester", "message": "Must be 1-12"})
                continue

            # Department resolution
            dept_id_raw = row.get("department_id", "").strip()
            dept_code = row.get("department_code", "").strip().upper()
            dept_name_str = row.get("department", "").strip().upper()

            department_id = None
            if dept_id_raw and dept_id_raw in dept_by_id:
                department_id = dept_id_raw
            elif dept_code and dept_code in dept_by_code:
                department_id = str(dept_by_code[dept_code].id)
            elif dept_name_str and dept_name_str in dept_by_name:
                department_id = str(dept_by_name[dept_name_str].id)
            elif dept_id_raw or dept_code or dept_name_str:
                errors.append({"row": row_idx, "field": "department_id",
                               "message": f"Department not found: {dept_id_raw or dept_code or dept_name_str}"})
                continue

            # Skip duplicates
            dup_query = {
                "title": title,
                "exam_date": exam_date,
                "semester": semester,
                "department_id": department_id,
            }
            if await Exam.find_one(dup_query):
                skipped += 1
                continue

            exam = Exam(
                title=title, exam_date=exam_date, start_time=start_time,
                end_time=end_time, academic_year=academic_year, semester=semester,
                department_id=department_id, status="scheduled",
                created_at=now, updated_at=now,
            )
            await exam.insert()
            inserted += 1

        except Exception as exc:
            errors.append({"row": row_idx, "field": "general", "message": str(exc)})

    return {"inserted": inserted, "skipped": skipped, "errors": errors,
            "total_processed": inserted + skipped + len(errors)}


@router.get(
    "/{exam_id}",
    response_model=ExamResponse,
    summary="Get exam by ID",
)
async def get_exam(
    exam_id: str,
    _: User = Depends(get_current_user),
):
    exam = await Exam.get(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    return _to_resp(exam)


@router.patch(
    "/{exam_id}/status",
    response_model=ExamResponse,
    summary="Update exam status",
)
async def update_exam_status(
    exam_id: str,
    payload: ExamStatusUpdate,
    _: User = Depends(get_current_user),
):
    """Update the lifecycle status of an exam (scheduled → ongoing → completed/cancelled)."""
    exam = await Exam.get(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")
    await exam.set({Exam.status: payload.status, Exam.updated_at: dt.now(timezone.utc)})
    await exam.sync()
    return _to_resp(exam)
