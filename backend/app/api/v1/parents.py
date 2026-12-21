"""Parents API"""

from typing import Annotated
from fastapi import APIRouter, Depends

from app.core.deps import get_current_user, require_roles
from app.schemas.auth import CurrentUser
from app.schemas.common import ParentCreate
from app.services import academy_service as svc

router = APIRouter(prefix="/parents", tags=["Parents"])


@router.get("")
def list_parents(
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
):
    return svc.list_parents(current_user)


@router.post("", status_code=201)
def create_parent(
    body: ParentCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
):
    return svc.create_parent(body.model_dump(), current_user)


@router.get("/{parent_id}")
def get_parent(
    parent_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    return svc.get_parent(parent_id, current_user)


@router.post("/{parent_id}/link/{player_id}")
def link_player(
    parent_id: int,
    player_id: int,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
    relationship: str = "GUARDIAN",
):
    return svc.link_parent_player(parent_id, player_id, relationship, current_user)
