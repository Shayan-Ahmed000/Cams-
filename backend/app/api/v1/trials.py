"""Trial Applications API (public submit + staff evaluation/conversion)"""

from typing import Annotated, Optional, List
from fastapi import APIRouter, Depends, Query

from app.core.deps import require_roles
from app.core.rate_limit import rate_limit
from app.schemas.auth import CurrentUser
from app.schemas.common import TrialApplicationCreate, TrialEvaluate, TrialConvert
from app.services import academy_service as svc

router = APIRouter(prefix="/trials", tags=["Trials"])


@router.post("/apply", status_code=201, dependencies=[Depends(rate_limit("trial", "RATE_LIMIT_TRIAL_PER_MIN"))])
def submit_trial(body: TrialApplicationCreate):
    """Public endpoint - no authentication, so it is rate-limited per IP (RATE_LIMIT_TRIAL_PER_MIN, default 5/min)."""
    return svc.submit_trial(body.model_dump())


@router.get("", response_model=List[dict])
def list_trials(
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
    branch_id: Optional[int] = None,
    status: Optional[str] = Query(None, description="PENDING, UNDER_EVALUATION, ACCEPTED, REJECTED, ..."),
):
    return svc.list_trials(current_user, branch_id, status)


@router.get("/queue", tags=["DSA"])
def trial_queue(
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
    branch_id: Optional[int] = None,
):
    """FIFO review queue: every PENDING application with its position (1 = next to be reviewed)."""
    return svc.get_trial_queue(current_user, branch_id)


@router.post("/queue/next", tags=["DSA"])
def trial_queue_next(
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
    branch_id: Optional[int] = None,
):
    """Dequeue the oldest PENDING application and mark it UNDER_EVALUATION for the caller."""
    return svc.take_next_trial(current_user, branch_id)


@router.patch("/{application_id}/evaluate")
def evaluate(
    application_id: int,
    body: TrialEvaluate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    return svc.evaluate_trial(application_id, body.model_dump(), current_user)


@router.post("/{application_id}/convert", status_code=201)
def convert_to_player(
    application_id: int,
    body: TrialConvert,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
):
    """One-click convert accepted applicant into registered Player."""
    return svc.convert_trial_to_player(application_id, body.model_dump(), current_user)
