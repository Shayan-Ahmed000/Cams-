"""Activity / audit log API (who did what, when)"""

from typing import Annotated, Optional, List
from fastapi import APIRouter, Depends, Query

from app.core.deps import require_roles
from app.schemas.auth import CurrentUser
from app.services import academy_service as svc

router = APIRouter(prefix="/audit-logs", tags=["Activity Log"])


@router.get("", response_model=List[dict])
def list_audit_logs(
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
    branch_id: Optional[int] = None,
    action: Optional[str] = None,
    entity_type: Optional[str] = None,
    limit: int = Query(100, ge=1, le=500),
):
    return svc.list_audit_logs(current_user, branch_id, action, entity_type, limit)
