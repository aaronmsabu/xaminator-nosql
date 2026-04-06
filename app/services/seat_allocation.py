"""
services/seat_allocation.py — Seating generation service (async, MongoDB)

Overview
--------
Two generation modes are supported:

1. **Session-based** (primary / recommended):
   Multiple ``(exam_id, student_ids)`` batches share a pool of halls.
   Students from all batches are interleaved by department (anti-cheating).
   Seat uniqueness is enforced globally within the session via MongoDB's
   compound unique indexes on ``seat_allocations``.

2. **Legacy single-exam** (backward compatible):
   Retained for the ``POST /generate-seating`` endpoint.  Internally
   creates a shadow ExamSession so the constraint model is satisfied.

Algorithm
---------
1. Resolve & de-duplicate students across batches.
2. Interleave students round-robin by department (``_interleave_by_dept``).
3. Walk each hall's seats sequentially, assigning one student per seat.
4. Persist all SeatAllocation documents atomically (bulk insert).

Performance note
----------------
All MongoDB lookups use Beanie's async ``find``/``find_one`` so the service
is fully non-blocking and does not hold a thread pool worker.
"""

import random
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

from app.models.exam import Exam
from app.models.exam_hall import ExamHall
from app.models.exam_hall_availability import ExamHallAvailability
from app.models.exam_session import ExamSession
from app.models.seat_allocation import SeatAllocation
from app.models.student import Student


# ─── Internal helpers ────────────────────────────────────────────────────────

def _interleave_by_dept(
    pairs: List[Tuple[Student, Optional[str]]],
) -> List[Tuple[Student, Optional[str]]]:
    """
    Round-robin interleave ``(student, exam_id)`` pairs by department so that
    consecutive seats belong to different departments (anti-cheating measure).

    Students within each department bucket are randomised before interleaving
    so the within-department ordering is unpredictable too.
    """
    buckets: Dict[str, List[Tuple[Student, Optional[str]]]] = {}
    for student, exam_id in pairs:
        buckets.setdefault(student.department_id, []).append((student, exam_id))

    for bucket in buckets.values():
        random.shuffle(bucket)

    result: List[Tuple[Student, Optional[str]]] = []
    queues = list(buckets.values())
    while queues:
        next_queues = []
        for q in queues:
            result.append(q.pop(0))
            if q:
                next_queues.append(q)
        queues = next_queues
    return result


# ─── Session-based seating (primary path) ────────────────────────────────────

async def generate_session_seating(
    session_id: str,
    batches: List[Dict],   # [{"exam_id": str, "student_ids": [str, ...]}]
    hall_ids: List[str],
) -> List[SeatAllocation]:
    """
    Generate seating for a full exam session.

    Parameters
    ----------
    session_id:
        ObjectId string of the target ExamSession.
    batches:
        List of dicts with ``exam_id`` (str) and ``student_ids`` (list[str]).
        One entry per department/batch.
    hall_ids:
        ObjectId strings of halls selected for this session (must be active).

    Returns
    -------
    List of persisted SeatAllocation documents.

    Raises
    ------
    ValueError
        If the session doesn't exist, no students are found, no halls are
        active, or total capacity is insufficient.
    """
    session = await ExamSession.get(session_id)
    if not session:
        raise ValueError(f"Exam session '{session_id}' not found")

    # ── Resolve students ──────────────────────────────────────────────────────
    pairs: List[Tuple[Student, Optional[str]]] = []
    seen: set = set()

    for batch in batches:
        exam_id = batch.get("exam_id")
        raw_ids = list(dict.fromkeys(batch["student_ids"]))  # preserve order, de-dup

        batch_students = await Student.find(
            {"_id": {"$in": [Student.id.pymongo_oid(sid) for sid in raw_ids]},
             "is_active": True}
        ).to_list()

        for s in batch_students:
            sid = str(s.id)
            if sid not in seen:
                pairs.append((s, exam_id))
                seen.add(sid)

    if not pairs:
        raise ValueError("No active students found in the provided batches")

    # ── Resolve halls ─────────────────────────────────────────────────────────
    if not hall_ids:
        raise ValueError("No halls specified for this session")

    halls = await ExamHall.find(
        {"_id": {"$in": [ExamHall.id.pymongo_oid(hid) for hid in hall_ids]},
         "is_active": True}
    ).sort("_id", 1).to_list()

    if not halls:
        raise ValueError("None of the specified halls are active")

    total_capacity = sum(h.capacity for h in halls)
    if len(pairs) > total_capacity:
        raise ValueError(
            f"Insufficient capacity. Students: {len(pairs)}, "
            f"available seats: {total_capacity}"
        )

    # ── Clear prior allocations for this session (idempotent) ────────────────
    await SeatAllocation.find(
        SeatAllocation.session_id == session_id
    ).delete()

    # ── Interleave & allocate ─────────────────────────────────────────────────
    distributed = _interleave_by_dept(pairs)
    allocations: List[SeatAllocation] = []
    idx = 0
    now = datetime.now(timezone.utc)

    for hall in halls:
        for seat_num in range(1, hall.capacity + 1):
            if idx >= len(distributed):
                break
            student, eid = distributed[idx]
            alloc = SeatAllocation(
                session_id=session_id,
                exam_id=eid,
                student_id=str(student.id),
                hall_id=str(hall.id),
                seat_number=seat_num,
                created_at=now,
                updated_at=now,
            )
            allocations.append(alloc)
            idx += 1
        if idx >= len(distributed):
            break

    await SeatAllocation.insert_many(allocations)
    return allocations


# ─── Legacy single-exam seating (backward compat) ────────────────────────────

async def generate_seating(
    exam_id: str,
    student_ids: Optional[List[str]] = None,
) -> List[SeatAllocation]:
    """
    LEGACY: Generate seating keyed to a single exam.

    Preserved for the ``POST /generate-seating`` endpoint.  New code should
    use ``generate_session_seating`` which properly handles multi-exam
    sessions without seat double-booking.

    If *student_ids* is None, all active students matching the exam's
    semester (and department, if set) are used.

    Internally auto-creates a shadow ExamSession so the compound unique
    indexes on ``seat_allocations`` are satisfied.
    """
    exam = await Exam.get(exam_id)
    if not exam:
        raise ValueError(f"Exam '{exam_id}' not found")

    if exam.session_id:
        raise ValueError(
            "This exam belongs to an exam session. "
            "Use POST /generate-seating/session instead."
        )

    # ── Resolve students ──────────────────────────────────────────────────────
    if student_ids is not None:
        unique_ids = list(dict.fromkeys(student_ids))
        students = await Student.find(
            {"_id": {"$in": [Student.id.pymongo_oid(sid) for sid in unique_ids]},
             "is_active": True}
        ).to_list()
    else:
        query = {"is_active": True, "semester": exam.semester}
        if exam.department_id:
            query["department_id"] = exam.department_id
        students = await Student.find(query).to_list()

    if not students:
        raise ValueError("No active students found matching this exam's criteria")

    # ── Resolve available halls ───────────────────────────────────────────────
    unavailable_recs = await ExamHallAvailability.find(
        ExamHallAvailability.exam_id == exam_id,
        ExamHallAvailability.is_available == False,  # noqa: E712
    ).to_list()
    unavailable_ids = {rec.hall_id for rec in unavailable_recs}

    all_halls = await ExamHall.find(ExamHall.is_active == True).sort("_id", 1).to_list()  # noqa: E712
    halls = [h for h in all_halls if str(h.id) not in unavailable_ids]

    if not halls:
        raise ValueError("No available exam halls for this exam")

    total_capacity = sum(h.capacity for h in halls)
    if len(students) > total_capacity:
        raise ValueError(
            f"Insufficient hall capacity. Students: {len(students)}, "
            f"total capacity: {total_capacity}"
        )

    # ── Create a shadow session to satisfy unique indexes ────────────────────
    now = datetime.now(timezone.utc)
    shadow = ExamSession(
        title=f"[Auto] {exam.title}",
        exam_date=exam.exam_date,
        start_time=exam.start_time,
        end_time=exam.end_time,
        academic_year=exam.academic_year,
        status=exam.status,
        created_at=now,
        updated_at=now,
    )
    await shadow.insert()

    # ── Wipe any old allocations for this exam ───────────────────────────────
    await SeatAllocation.find(SeatAllocation.exam_id == exam_id).delete()

    # ── Interleave & allocate ─────────────────────────────────────────────────
    pairs = [(s, exam_id) for s in students]
    distributed = _interleave_by_dept(pairs)

    session_id_str = str(shadow.id)
    allocations: List[SeatAllocation] = []
    idx = 0

    for hall in halls:
        for seat_num in range(1, hall.capacity + 1):
            if idx >= len(distributed):
                break
            student, eid = distributed[idx]
            alloc = SeatAllocation(
                session_id=session_id_str,
                exam_id=eid,
                student_id=str(student.id),
                hall_id=str(hall.id),
                seat_number=seat_num,
                created_at=now,
                updated_at=now,
            )
            allocations.append(alloc)
            idx += 1
        if idx >= len(distributed):
            break

    await SeatAllocation.insert_many(allocations)
    return allocations
