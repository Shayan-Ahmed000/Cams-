"""Coaches / Staff API"""

from typing import Annotated, Optional, List
from fastapi import APIRouter, Depends

from app.core.deps import get_current_user, require_roles
from app.schemas.auth import CurrentUser
from app.schemas.common import CoachCreate
from app.services import academy_service as svc

router = APIRouter(prefix="/coaches", tags=["Coaches"])


@router.get("", response_model=List[dict])
def list_coaches(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
):
    return svc.list_coaches(current_user, branch_id)


@router.post("", status_code=201)
def create_coach(
    body: CoachCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
):
    return svc.create_coach(body.model_dump(), current_user)
