"""Staff accounts (Branch Manager / Accountant) - email verification required before first login"""

from typing import Annotated, Optional, List
from fastapi import APIRouter, Depends

from app.core.deps import require_roles
from app.schemas.auth import CurrentUser
from app.schemas.common import StaffCreate
from app.services import academy_service as svc

router = APIRouter(prefix="/staff", tags=["Staff"])


@router.get("", response_model=List[dict])
def list_staff(
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
    branch_id: Optional[int] = None,
):
    return svc.list_staff(current_user, branch_id)


@router.post("", status_code=201)
def create_staff(
    body: StaffCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
):
    return svc.create_staff(body.model_dump(), current_user)
