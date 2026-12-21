"""Teams & Rosters API"""

from typing import Annotated, Optional, List
from fastapi import APIRouter, Depends

from app.core.deps import get_current_user, require_roles
from app.schemas.auth import CurrentUser
from app.schemas.common import TeamCreate, RosterAdd
from app.services import academy_service as svc

router = APIRouter(prefix="/teams", tags=["Teams"])


@router.get("/age-groups", response_model=List[dict])
def list_age_groups(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    return svc.list_age_groups()


@router.get("", response_model=List[dict])
def list_teams(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
):
    return svc.list_teams(current_user, branch_id)


@router.post("", status_code=201)
def create_team(
    body: TeamCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
):
    return svc.create_team(body.model_dump(), current_user)


@router.get("/{team_id}/roster")
def get_roster(
    team_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    return svc.get_roster(team_id, current_user)


@router.post("/{team_id}/roster", status_code=201)
def add_to_roster(
    team_id: int,
    body: RosterAdd,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    return svc.add_to_roster(team_id, body.model_dump(), current_user)


@router.delete("/{team_id}/roster/{player_id}")
def remove_from_roster(
    team_id: int,
    player_id: int,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    return svc.remove_from_roster(team_id, player_id, current_user)
