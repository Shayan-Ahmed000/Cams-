"""Players API"""

from typing import Annotated, Optional
from fastapi import APIRouter, Depends, Query

from app.core.deps import get_current_user, require_roles
from app.schemas.auth import CurrentUser
from app.schemas.common import PlayerCreate, PlayerUpdate
from app.services import academy_service as svc
from app.services import dsa_service as dsa

router = APIRouter(prefix="/players", tags=["Players"])


@router.get("")
def list_players(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    return svc.list_players(current_user, branch_id, status, search, page, page_size)


@router.get("/lookup", tags=["DSA"])
def lookup_by_jersey(
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
    jersey_number: int = Query(..., ge=0, le=999),
    branch_id: Optional[int] = None,
):
    """Binary search: find the player(s) wearing a jersey number in a branch (sorted with merge sort first)."""
    return dsa.lookup_player_by_jersey(current_user, jersey_number, branch_id)


@router.get("/search", tags=["DSA"])
def search_by_name_or_email(
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
    q: str = Query(..., min_length=1, max_length=100),
    branch_id: Optional[int] = None,
):
    """Linear search: case-insensitive name / e-mail substring search over a branch's active players."""
    return dsa.search_players(current_user, q, branch_id)


@router.get("/{player_id}")
def get_player(
    player_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    return svc.get_player(player_id, current_user)


@router.post("", status_code=201)
def create_player(
    body: PlayerCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
):
    return svc.create_player(body.model_dump(), current_user)


@router.patch("/{player_id}")
def update_player(
    player_id: int,
    body: PlayerUpdate,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    return svc.update_player(player_id, body.model_dump(exclude_unset=True), current_user)
