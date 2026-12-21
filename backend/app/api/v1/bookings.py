"""Grounds & Bookings API (overlap-safe)"""

from datetime import date
from typing import Annotated, Optional, List
from fastapi import APIRouter, Depends

from app.core.deps import get_current_user, require_roles
from app.schemas.auth import CurrentUser
from app.schemas.common import BookingCreate
from app.services import academy_service as svc

router = APIRouter(prefix="/bookings", tags=["Grounds & Bookings"])


@router.get("/grounds", response_model=List[dict])
def list_grounds(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
):
    return svc.list_grounds(current_user, branch_id)


@router.get("", response_model=List[dict])
def list_bookings(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
    ground_id: Optional[int] = None,
    booking_date: Optional[date] = None,
):
    return svc.list_bookings(current_user, branch_id, ground_id, booking_date)


@router.post("", status_code=201)
def create_booking(
    body: BookingCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    """
    Creates a confirmed booking after transactional overlap check.
    Returns 409 Conflict if the slot overlaps an existing PENDING/CONFIRMED booking.
    """
    return svc.create_booking(body.model_dump(), current_user)


@router.post("/{booking_id}/cancel")
def cancel_booking(
    booking_id: int,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    return svc.cancel_booking(booking_id, current_user)


@router.post("/{booking_id}/complete")
def complete_booking(
    booking_id: int,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
):
    """CONFIRMED -> COMPLETED once the booked slot has started."""
    return svc.complete_booking(booking_id, current_user)
