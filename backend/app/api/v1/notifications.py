"""Notifications API - delivered through the priority queue (HIGH first, newest first inside a priority)."""

from typing import Annotated
from fastapi import APIRouter, Depends, Path, Query

from app.core.deps import get_current_user
from app.schemas.auth import CurrentUser
from app.services import dsa_service

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("")
def my_notifications(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    unread_only: bool = False,
    limit: int = Query(20, ge=1, le=100),
):
    return dsa_service.notifications_by_priority(current_user, unread_only, limit)


@router.post("/read-all")
def mark_all_read(current_user: Annotated[CurrentUser, Depends(get_current_user)]):
    return dsa_service.mark_all_notifications_read(current_user)


@router.patch("/{notification_id}/read")
def mark_read(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    notification_id: int = Path(..., ge=1, le=2_147_483_647),
):
    return dsa_service.mark_notification_read(current_user, notification_id)
