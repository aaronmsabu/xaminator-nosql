"""
routers/seating.py — Seat allocation generation & retrieval

POST /generate-seating/session          Generate for a full session (primary)
POST /generate-seating                  Legacy single-exam generation
GET  /seating/session/{session_id}      View seating by session
GET  /seating/session/{id}/export/excel Excel export by session
GET  /seating/{exam_id}                 Legacy view by exam_id
GET  /seating/{exam_id}/export/excel    Legacy Excel export
"""

import io
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse

from app.auth import get_current_user
from app.models.department import Department
from app.models.exam import Exam
from app.models.exam_hall import ExamHall
from app.models.exam_session import ExamSession
from app.models.seat_allocation import SeatAllocation
from app.models.student import Student
from app.models.user import User
from app.schemas.seat_allocation import (
    GenerateSeatingRequest,
    GenerateSessionSeatingRequest,
    SeatAllocationDetail,
    SeatingResponse,
)
from app.services.seat_allocation import generate_seating, generate_session_seating

router = APIRouter()


# ─── Helper: enrich allocations with human-readable names ────────────────────

async def _enrich_allocations(
    allocations: List[SeatAllocation],
) -> List[SeatAllocationDetail]:
    """
    Join SeatAllocation documents with Student, ExamHall, Exam, and Department
    data to produce a list of enriched SeatAllocationDetail objects.

    We collect unique IDs first, fetch each collection in one query, then
    build an in-memory lookup — much more efficient than N+1 fetches.
    """
    student_ids = list({a.student_id for a in allocations})
    hall_ids = list({a.hall_id for a in allocations})
    exam_ids = list({a.exam_id for a in allocations if a.exam_id})

    students_map = {
        str(s.id): s
        for s in await Student.find({"_id": {"$in": [Student.id.pymongo_oid(sid) for sid in student_ids]}}).to_list()
    }
    halls_map = {
        str(h.id): h
        for h in await ExamHall.find({"_id": {"$in": [ExamHall.id.pymongo_oid(hid) for hid in hall_ids]}}).to_list()
    }
    exams_map = {
        str(e.id): e
        for e in await Exam.find({"_id": {"$in": [Exam.id.pymongo_oid(eid) for eid in exam_ids]}}).to_list()
    } if exam_ids else {}

    dept_ids = list({s.department_id for s in students_map.values()})
    depts_map = {
        str(d.id): d
        for d in await Department.find({"_id": {"$in": [Department.id.pymongo_oid(did) for did in dept_ids]}}).to_list()
    }

    details = []
    for a in allocations:
        student = students_map.get(a.student_id)
        hall = halls_map.get(a.hall_id)
        exam = exams_map.get(a.exam_id) if a.exam_id else None
        dept = depts_map.get(student.department_id) if student else None
        details.append(
            SeatAllocationDetail(
                id=str(a.id),
                seat_number=a.seat_number,
                hall_name=hall.name if hall else "Unknown",
                student_name=student.full_name if student else "Unknown",
                register_number=student.register_number if student else "Unknown",
                department_name=dept.name if dept else "Unknown",
                exam_title=exam.title if exam else None,
            )
        )
    return details


# ─── Session-based seating generation ────────────────────────────────────────

@router.post(
    "/generate-seating/session",
    status_code=status.HTTP_201_CREATED,
    summary="Generate seating for a full exam session",
)
async def generate_session_seating_route(
    payload: GenerateSessionSeatingRequest,
    _: User = Depends(get_current_user),
):
    """
    Generate seat allocations for a full ExamSession.

    Accepts multiple ``(exam_id, student_ids)`` batches — one per department.
    Students from all batches are mixed across the selected halls (anti-cheating).
    Guarantees no physical seat is double-booked within the session.

    Prior allocations for the session are cleared first (idempotent).
    """
    batches = [
        {"exam_id": b.exam_id, "student_ids": b.student_ids}
        for b in payload.batches
    ]
    try:
        allocations = await generate_session_seating(
            session_id=payload.session_id,
            batches=batches,
            hall_ids=payload.hall_ids,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "message": f"Seating generated. {len(allocations)} students allocated.",
        "total_allocated": len(allocations),
        "halls_used": len({a.hall_id for a in allocations}),
        "session_id": payload.session_id,
    }


# ─── Legacy single-exam generation ───────────────────────────────────────────

@router.post(
    "/generate-seating",
    status_code=status.HTTP_201_CREATED,
    summary="(Legacy) Generate seating for a single exam",
)
async def generate_seating_route(
    payload: GenerateSeatingRequest,
    _: User = Depends(get_current_user),
):
    """Legacy endpoint: generate seating keyed to a single exam."""
    try:
        allocations = await generate_seating(
            exam_id=payload.exam_id,
            student_ids=payload.student_ids or None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "message": f"Seating generated. {len(allocations)} students allocated.",
        "total_allocated": len(allocations),
        "halls_used": len({a.hall_id for a in allocations}),
    }


# ─── View seating by session ──────────────────────────────────────────────────

@router.get(
    "/seating/session/{session_id}",
    response_model=SeatingResponse,
    summary="Get seating allocations for a session",
)
async def get_session_seating(
    session_id: str,
    _: User = Depends(get_current_user),
):
    """Return all seat allocations for an exam session, enriched with names."""
    if not await ExamSession.get(session_id):
        raise HTTPException(status_code=404, detail="Exam session not found")

    allocations = (
        await SeatAllocation.find(SeatAllocation.session_id == session_id)
        .sort([("hall_id", 1), ("seat_number", 1)])
        .to_list()
    )
    details = await _enrich_allocations(allocations)
    return SeatingResponse(
        session_id=session_id,
        total_allocated=len(details),
        allocations=details,
    )


# ─── Legacy view by exam_id ───────────────────────────────────────────────────

@router.get(
    "/seating/{exam_id}",
    response_model=SeatingResponse,
    summary="(Legacy) Get seating allocations for an exam",
)
async def get_seating(
    exam_id: str,
    _: User = Depends(get_current_user),
):
    """Legacy: return seating allocations keyed by exam_id."""
    if not await Exam.get(exam_id):
        raise HTTPException(status_code=404, detail="Exam not found")

    allocations = (
        await SeatAllocation.find(SeatAllocation.exam_id == exam_id)
        .sort([("hall_id", 1), ("seat_number", 1)])
        .to_list()
    )
    details = await _enrich_allocations(allocations)
    session_id = allocations[0].session_id if allocations else ""
    return SeatingResponse(
        session_id=session_id,
        total_allocated=len(details),
        allocations=details,
    )


# ─── Excel export by session ──────────────────────────────────────────────────

@router.get(
    "/seating/session/{session_id}/export/excel",
    summary="Export session seating to Excel",
)
async def export_session_seating_excel(
    session_id: str,
    _: User = Depends(get_current_user),
):
    """Export the full seating chart for a session as a formatted .xlsx workbook."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    session_obj = await ExamSession.get(session_id)
    if not session_obj:
        raise HTTPException(status_code=404, detail="Exam session not found")

    allocations = (
        await SeatAllocation.find(SeatAllocation.session_id == session_id)
        .sort([("hall_id", 1), ("seat_number", 1)])
        .to_list()
    )
    if not allocations:
        raise HTTPException(status_code=404, detail="No seating allocations found for this session")

    details = await _enrich_allocations(allocations)

    # Group by hall
    halls_data: dict = {}
    for d in details:
        if d.hall_name not in halls_data:
            halls_data[d.hall_name] = []
        halls_data[d.hall_name].append(d)

    wb = Workbook()
    wb.remove(wb.active)

    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    header_align = Alignment(horizontal="center", vertical="center")
    thin = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )

    for hall_name, rows in halls_data.items():
        ws = wb.create_sheet(title=hall_name[:31])
        ws.merge_cells("A1:E1")
        ws["A1"] = f"Seating — {hall_name}"
        ws["A1"].font = Font(bold=True, size=14)
        ws["A1"].alignment = Alignment(horizontal="center")

        ws.merge_cells("A2:E2")
        ws["A2"] = (
            f"Session: {session_obj.title}  |  "
            f"Date: {session_obj.exam_date}  |  "
            f"Time: {session_obj.start_time} – {session_obj.end_time}"
        )
        ws["A2"].alignment = Alignment(horizontal="center")

        headers = ["Seat No.", "Register No.", "Student Name", "Department", "Subject"]
        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=5, column=col, value=h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = header_align
            cell.border = thin

        for ri, row in enumerate(rows, 6):
            ws.cell(ri, 1, row.seat_number).border = thin
            ws.cell(ri, 2, row.register_number).border = thin
            ws.cell(ri, 3, row.student_name).border = thin
            ws.cell(ri, 4, row.department_name).border = thin
            ws.cell(ri, 5, row.exam_title or "—").border = thin

        for col, w in zip("ABCDE", [10, 18, 30, 22, 30]):
            ws.column_dimensions[col].width = w

    # Summary sheet
    summary = wb.create_sheet(title="Summary", index=0)
    summary["A1"] = "Exam Session Seating Summary"
    summary["A1"].font = Font(bold=True, size=14)
    summary["A3"] = "Session:"
    summary["B3"] = session_obj.title
    summary["A4"] = "Date:"
    summary["B4"] = str(session_obj.exam_date)
    summary["A5"] = "Time:"
    summary["B5"] = f"{session_obj.start_time} – {session_obj.end_time}"
    summary["A6"] = "Total Students:"
    summary["B6"] = len(details)
    summary["A8"] = "Hall"
    summary["B8"] = "Students"
    summary["A8"].font = Font(bold=True)
    summary["B8"].font = Font(bold=True)
    for idx, (hall_name, rows) in enumerate(halls_data.items(), 9):
        summary[f"A{idx}"] = hall_name
        summary[f"B{idx}"] = len(rows)
    summary.column_dimensions["A"].width = 30
    summary.column_dimensions["B"].width = 15

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    filename = f"seating_{session_obj.title.replace(' ', '_')}_{session_obj.exam_date}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ─── Legacy Excel export by exam ─────────────────────────────────────────────

@router.get(
    "/seating/{exam_id}/export/excel",
    summary="(Legacy) Export exam seating to Excel",
)
async def export_seating_excel(
    exam_id: str,
    _: User = Depends(get_current_user),
):
    """Legacy: export seating for a single exam as a formatted .xlsx workbook."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

    exam = await Exam.get(exam_id)
    if not exam:
        raise HTTPException(status_code=404, detail="Exam not found")

    allocations = (
        await SeatAllocation.find(SeatAllocation.exam_id == exam_id)
        .sort([("hall_id", 1), ("seat_number", 1)])
        .to_list()
    )
    if not allocations:
        raise HTTPException(status_code=404, detail="No seating allocations found for this exam")

    details = await _enrich_allocations(allocations)
    halls_data: dict = {}
    for d in details:
        halls_data.setdefault(d.hall_name, []).append(d)

    wb = Workbook()
    wb.remove(wb.active)
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    thin = Border(left=Side(style="thin"), right=Side(style="thin"),
                  top=Side(style="thin"), bottom=Side(style="thin"))

    for hall_name, rows in halls_data.items():
        ws = wb.create_sheet(title=hall_name[:31])
        ws.merge_cells("A1:D1")
        ws["A1"] = f"Seating Arrangement — {hall_name}"
        ws["A1"].font = Font(bold=True, size=14)
        ws["A1"].alignment = Alignment(horizontal="center")
        ws.merge_cells("A2:D2")
        ws["A2"] = f"Exam: {exam.title}  |  Date: {exam.exam_date}  |  {exam.start_time}–{exam.end_time}"
        ws["A2"].alignment = Alignment(horizontal="center")
        for col, h in enumerate(["Seat No.", "Register No.", "Student Name", "Department"], 1):
            cell = ws.cell(5, col, h)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = thin
        for ri, row in enumerate(rows, 6):
            ws.cell(ri, 1, row.seat_number).border = thin
            ws.cell(ri, 2, row.register_number).border = thin
            ws.cell(ri, 3, row.student_name).border = thin
            ws.cell(ri, 4, row.department_name).border = thin
        for col, w in zip("ABCD", [10, 18, 30, 25]):
            ws.column_dimensions[col].width = w

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)
    filename = f"seating_{exam.title.replace(' ', '_')}_{exam.exam_date}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
