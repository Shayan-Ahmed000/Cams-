"""User administration helpers (Owner only)"""

from typing import Annotated
from fastapi import APIRouter, Depends

from app.core.deps import require_roles
from app.schemas.auth import CurrentUser
from app.services import academy_service as svc

router = APIRouter(prefix="/users", tags=["Users"])


@router.post("/{user_id}/mark-email-verified")
def mark_email_verified(
    user_id: int,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER"))],
):
    """
    Owner-only: confirm a user's e-mail address manually. Use this when SMTP is not
    configured (DEBUG=false), so verification codes cannot be delivered. Audit-logged.
    """
    return svc.mark_email_verified(user_id, current_user)
