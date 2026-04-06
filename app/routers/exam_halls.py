"""
routers/exam_halls.py — Exam Hall CRUD + availability management

GET    /halls/                         List halls
POST   /halls/                         Create a hall
GET    /halls/template.csv             Download CSV template
POST   /halls/bulk                     Bulk import CSV/Excel
GET    /halls/{id}                     Get hall by ID
PATCH  /halls/{id}/activate            Activate a hall
PATCH  /halls/{id}/deactivate          Deactivate a hall
GET    /halls/exam/{exam_id}/availability         Get per-exam hall availability
PUT    /halls/exam/{exam_id}/availability/{hall_id}  Set single hall availability
POST   /halls/exam/{exam_id}/availability/bulk   Set hall selection in bulk
"""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import Response

from app.auth import get_current_user
from app.models.exam import Exam
from app.models.exam_hall import ExamHall
from app.models.exam_hall_availability import ExamHallAvailability
from app.models.user import User
from app.schemas.exam_hall import ExamHallCreate, ExamHallResponse
from app.utils.file_parser import generate_csv_template, parse_upload_file

router = APIRouter()


def _to_resp(hall: ExamHall) -> ExamHallResponse:
    return ExamHallResponse(
        id=str(hall.id),
        name=hall.name,
        block=hall.block,
        floor=hall.floor,
        capacity=hall.capacity,
        is_active=hall.is_active,
        created_at=hall.created_at,
    )


@router.post(
    "/",
    response_model=ExamHallResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an exam hall",
)
async def create_hall(
    payload: ExamHallCreate,
    _: User = Depends(get_current_user),
):
    """Add a new exam hall / room."""
    if await ExamHall.find_one(ExamHall.name == payload.name):
        raise HTTPException(status_code=400, detail="A hall with this name already exists")
    now = datetime.now(timezone.utc)
    hall = ExamHall(
        name=payload.name,
        block=payload.block,
        floor=payload.floor,
        capacity=payload.capacity,
        is_active=True,
        created_at=now,
        updated_at=now,
    )
    await hall.insert()
    return _to_resp(hall)


@router.get(
    "/",
    response_model=List[ExamHallResponse],
    summary="List exam halls",
)
async def list_halls(
    skip: int = 0,
    limit: int = 10000,
    is_active: Optional[bool] = None,
    _: User = Depends(get_current_user),
):
    """Return all exam halls with optional active/inactive filter."""
    query: dict = {}
    if is_active is not None:
        query["is_active"] = is_active
    halls = (
        await ExamHall.find(query).sort("name", 1).skip(skip).limit(limit).to_list()
    )
    return [_to_resp(h) for h in halls]


@router.get(
    "/template.csv",
    summary="Download CSV upload template",
)
def download_hall_template():
    headers = ["name", "block", "floor", "capacity"]
    examples = [
        ["Hall A", "Main Block", "1", "60"],
        ["Hall B", "Science Block", "2", "45"],
    ]
    csv_content = generate_csv_template(headers, examples)
    return Response(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=halls_template.csv"},
    )


@router.post(
    "/bulk",
    summary="Bulk import exam halls from CSV or Excel",
)
async def bulk_upload_halls(
    file: UploadFile = File(...),
    _: User = Depends(get_current_user),
):
    """
    Bulk import exam halls from a ``.csv`` or ``.xlsx`` file.

    Expected columns: ``name``, ``block`` (optional), ``floor`` (optional), ``capacity``

    If a hall with the same name already exists it will be updated.
    """
    rows = await parse_upload_file(file)
    if not rows:
        raise HTTPException(status_code=400, detail="No data rows found in the file")

    existing = {h.name.upper(): h for h in await ExamHall.find_all().to_list()}
    inserted = updated = 0
    errors: list = []
    now = datetime.now(timezone.utc)

    for row_idx, row in enumerate(rows, start=2):
        try:
            name = row.get("name", "").strip()
            if not name:
                errors.append({"row": row_idx, "field": "name", "message": "Hall name is required"})
                continue

            block = row.get("block", "").strip() or None
            floor_str = row.get("floor", "").strip()
            floor = None
            if floor_str:
                try:
                    floor = int(floor_str)
                except ValueError:
                    errors.append({"row": row_idx, "field": "floor", "message": "Floor must be a number"})
                    continue

            try:
                capacity = int(row.get("capacity", "").strip())
                if capacity <= 0:
                    raise ValueError
            except ValueError:
                errors.append({"row": row_idx, "field": "capacity", "message": "Capacity must be a positive number"})
                continue

            name_upper = name.upper()
            if name_upper in existing:
                h = existing[name_upper]
                await h.set({
                    ExamHall.block: block,
                    ExamHall.floor: floor,
                    ExamHall.capacity: capacity,
                    ExamHall.is_active: True,
                    ExamHall.updated_at: now,
                })
                updated += 1
            else:
                h = ExamHall(
                    name=name, block=block, floor=floor, capacity=capacity,
                    is_active=True, created_at=now, updated_at=now,
                )
                await h.insert()
                existing[name_upper] = h
                inserted += 1

        except Exception as exc:
            errors.append({"row": row_idx, "field": "general", "message": str(exc)})

    return {"inserted": inserted, "updated": updated, "errors": errors,
            "total_processed": inserted + updated + len(errors)}


@router.get(
    "/{hall_id}",
    response_model=ExamHallResponse,
    summary="Get a hall by ID",
)
async def get_hall(
    hall_id: str,
    _: User = Depends(get_current_user),
):
    hall = await ExamHall.get(hall_id)
    if not hall:
        raise HTTPException(status_code=404, detail="Exam hall not found")
    return _to_resp(hall)


@router.patch(
    "/{hall_id}/deactivate",
    response_model=ExamHallResponse,
    summary="Deactivate a hall",
)
async def deactivate_hall(
    hall_id: str,
    _: User = Depends(get_current_user),
):
    hall = await ExamHall.get(hall_id)
    if not hall:
        raise HTTPException(status_code=404, detail="Exam hall not found")
    await hall.set({ExamHall.is_active: False, ExamHall.updated_at: datetime.now(timezone.utc)})
    await hall.sync()
    return _to_resp(hall)


@router.patch(
    "/{hall_id}/activate",
    response_model=ExamHallResponse,
    summary="Reactivate a hall",
)
async def activate_hall(
    hall_id: str,
    _: User = Depends(get_current_user),
):
    hall = await ExamHall.get(hall_id)
    if not hall:
        raise HTTPException(status_code=404, detail="Exam hall not found")
    await hall.set({ExamHall.is_active: True, ExamHall.updated_at: datetime.now(timezone.utc)})
    await hall.sync()
    return _to_resp(hall)


# ─── Per-exam hall availability ───────────────────────────────────────────────

@router.get(
    "/exam/{exam_id}/availability",
    summary="Get hall availability for an exam",
)
async def get_exam_hall_availability(
    exam_id: str,
    _: User = Depends(get_current_user),
):
    """
    Return all active halls with their availability flag for the given exam.
    If no explicit record exists the hall is considered **available** (default).
    """
    if not await Exam.get(exam_id):
        raise HTTPException(status_code=404, detail="Exam not found")

    all_halls = await ExamHall.find(ExamHall.is_active == True).sort("name", 1).to_list()  # noqa: E712
    avail_recs = await ExamHallAvailability.find(
        ExamHallAvailability.exam_id == exam_id
    ).to_list()
    avail_map = {rec.hall_id: rec.is_available for rec in avail_recs}

    result = []
    total_cap = selected_cap = 0
    for h in all_halls:
        hid = str(h.id)
        is_avail = avail_map.get(hid, True)
        result.append({
            "id": hid, "name": h.name, "block": h.block,
            "floor": h.floor, "capacity": h.capacity, "is_available": is_avail,
        })
        total_cap += h.capacity
        if is_avail:
            selected_cap += h.capacity

    return {
        "exam_id": exam_id,
        "halls": result,
        "total_capacity": total_cap,
        "selected_capacity": selected_cap,
    }


@router.put(
    "/exam/{exam_id}/availability/{hall_id}",
    summary="Set availability for one hall in an exam",
)
async def set_exam_hall_availability(
    exam_id: str,
    hall_id: str,
    is_available: bool,
    _: User = Depends(get_current_user),
):
    """Set or update the availability flag for a specific hall in an exam."""
    if not await Exam.get(exam_id):
        raise HTTPException(status_code=404, detail="Exam not found")
    if not await ExamHall.get(hall_id):
        raise HTTPException(status_code=404, detail="Hall not found")

    rec = await ExamHallAvailability.find_one(
        ExamHallAvailability.exam_id == exam_id,
        ExamHallAvailability.hall_id == hall_id,
    )
    now = datetime.now(timezone.utc)
    if rec:
        await rec.set({ExamHallAvailability.is_available: is_available,
                       ExamHallAvailability.updated_at: now})
    else:
        await ExamHallAvailability(
            exam_id=exam_id, hall_id=hall_id, is_available=is_available,
            created_at=now, updated_at=now,
        ).insert()

    return {"exam_id": exam_id, "hall_id": hall_id, "is_available": is_available}


@router.post(
    "/exam/{exam_id}/availability/bulk",
    summary="Bulk-set hall selection for an exam",
)
async def set_exam_halls_bulk(
    exam_id: str,
    hall_ids: List[str],
    _: User = Depends(get_current_user),
):
    """
    Mark the given halls as **available** for *exam_id* and all others
    as **unavailable**.  This replaces the full availability matrix for
    the exam (idempotent, safe to call multiple times from the wizard UI).
    """
    if not await Exam.get(exam_id):
        raise HTTPException(status_code=404, detail="Exam not found")

    all_halls = await ExamHall.find(ExamHall.is_active == True).to_list()  # noqa: E712
    hall_ids_set = set(hall_ids)

    # Replace all existing records for this exam
    await ExamHallAvailability.find(ExamHallAvailability.exam_id == exam_id).delete()

    now = datetime.now(timezone.utc)
    docs = [
        ExamHallAvailability(
            exam_id=exam_id,
            hall_id=str(h.id),
            is_available=str(h.id) in hall_ids_set,
            created_at=now,
            updated_at=now,
        )
        for h in all_halls
    ]
    if docs:
        await ExamHallAvailability.insert_many(docs)

    selected_cap = sum(h.capacity for h in all_halls if str(h.id) in hall_ids_set)
    return {
        "exam_id": exam_id,
        "selected_halls": len(hall_ids_set),
        "selected_capacity": selected_cap,
    }
