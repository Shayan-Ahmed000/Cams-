"""Training Sessions & Attendance API"""

from datetime import date
from typing import Annotated, Optional, List
from fastapi import APIRouter, Depends

from app.core.deps import get_current_user, require_roles
from app.schemas.auth import CurrentUser
from app.schemas.common import SessionUpdate, SessionCreate, AttendanceBulkMark
from app.services import academy_service as svc
from app.services import dsa_service as dsa

router = APIRouter(prefix="/training", tags=["Training & Attendance"])


@router.get("/sessions", response_model=List[dict])
def list_sessions(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
):
    return svc.list_sessions(current_user, branch_id, from_date, to_date)


@router.post("/sessions", status_code=201)
def create_session(
    body: SessionCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    return svc.create_session(body.model_dump(), current_user)


@router.get("/sessions/{session_id}/attendance")
def get_attendance(
    session_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    return svc.get_session_attendance(session_id, current_user)


@router.post("/sessions/{session_id}/attendance")
def mark_attendance(
    session_id: int,
    body: AttendanceBulkMark,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    records = [r.model_dump() for r in body.records]
    return svc.mark_attendance(session_id, records, current_user)


@router.get("/sessions/{session_id}/rotation", tags=["DSA"])
def session_rotation(
    session_id: int,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    """Round-robin net / practice station plan built with the circular queue."""
    return dsa.session_rotation(session_id, current_user)


@router.patch("/sessions/{session_id}")
def update_session(
    session_id: int,
    body: SessionUpdate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    return svc.update_session(session_id, body.model_dump(exclude_unset=True), current_user)


@router.get("/sessions/{session_id}/attendance-history")
def attendance_history(
    session_id: int,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    return svc.get_attendance_history(session_id, current_user)
