"""Branches API"""

from typing import Annotated, List
from fastapi import APIRouter, Depends, Query

from app.core.deps import get_current_user, require_roles
from app.schemas.auth import CurrentUser
from app.schemas.common import BranchCreate, BranchUpdate
from app.services import academy_service as svc

router = APIRouter(prefix="/branches", tags=["Branches"])


@router.get("", response_model=List[dict])
def list_branches(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    active_only: bool = Query(True),
):
    return svc.list_branches(current_user, active_only)


@router.get("/{branch_id}", response_model=dict)
def get_branch(
    branch_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    return svc.get_branch(branch_id, current_user)


@router.post("", response_model=dict, status_code=201)
def create_branch(
    body: BranchCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER"))],
):
    return svc.create_branch(body.model_dump(), current_user)


@router.patch("/{branch_id}", response_model=dict)
def update_branch(
    branch_id: int,
    body: BranchUpdate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
):
    return svc.update_branch(branch_id, body.model_dump(exclude_unset=True), current_user)
