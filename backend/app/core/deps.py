"""
CAMS FastAPI Dependencies
- Current user extraction from JWT
- RBAC role checks
- Strict branch_id isolation
"""

from typing import Optional, Annotated
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.core.security import decode_token
from app.core.config import get_settings
from app.core.cookies import ACCESS_COOKIE
from app.core.database import execute_query
from app.schemas.auth import CurrentUser

security_scheme = HTTPBearer(auto_error=False)

ROLE_HIERARCHY = {
    "OWNER": 100,
    "BRANCH_MANAGER": 80,
    "ACCOUNTANT": 60,
    "COACH": 50,
    "PARENT": 30,
    "PLAYER": 20,
}


async def get_current_user(
    request: Request,
    credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(security_scheme)],
) -> CurrentUser:
    token = credentials.credentials if credentials is not None else None
    if token is None and get_settings().AUTH_COOKIES:
        token = request.cookies.get(ACCESS_COOKIE)
    if token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_token(token)
    if payload is None or payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")
    try:
        user_id_int = int(user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token payload")
    # The login session behind this token must still exist (logout / password reset / deactivation revoke it).
    from app.services.auth_service import session_is_live
    if not session_is_live(user_id_int, payload.get("sid")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session ended. Please sign in again.",
                            headers={"WWW-Authenticate": "Bearer"})

    row = execute_query(
        """
        SELECT user_id, email, full_name, phone, role, branch_id, is_active, is_email_verified
        FROM users
        WHERE user_id = %s
        """,
        (int(user_id),),
        fetch_one=True,
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if not row["is_active"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")

    branch_id = row.get("branch_id")
    if row["role"] == "PARENT" and branch_id is None:
        # Parents have no branch of their own: scope them to the branch of their
        # linked child so branch-level queries never fall through to "all branches".
        link = execute_query(
            """
            SELECT MIN(p.branch_id) AS branch_id
            FROM parents pr
            JOIN parent_player_links pl ON pl.parent_id = pr.parent_id
            JOIN players p ON p.player_id = pl.player_id
            WHERE pr.user_id = %s
            """,
            (row["user_id"],),
            fetch_one=True,
        )
        branch_id = link["branch_id"] if link else None

    return CurrentUser(
        user_id=row["user_id"],
        email=row["email"],
        full_name=row["full_name"],
        phone=row.get("phone"),
        role=row["role"],
        branch_id=branch_id,
        is_email_verified=bool(row["is_email_verified"]),
    )


def require_roles(*allowed_roles: str):
    """Dependency factory: only listed roles may proceed."""

    async def checker(current_user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' is not permitted for this action",
            )
        return current_user

    return checker


def require_min_role(min_role: str):
    """Dependency factory using hierarchy (OWNER > BRANCH_MANAGER > ...)."""

    async def checker(current_user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
        user_level = ROLE_HIERARCHY.get(current_user.role, 0)
        required = ROLE_HIERARCHY.get(min_role, 100)
        if user_level < required:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient privileges",
            )
        return current_user

    return checker


def enforce_branch_access(
    current_user: CurrentUser,
    target_branch_id: Optional[int],
    *,
    allow_null_for_owner: bool = True,
) -> None:
    """
    Strict branch isolation.
    - OWNER may access any branch (or null).
    - Everyone else may only access their own branch_id.
    Never trust branch_id from the request body without this check.
    """
    if current_user.role == "OWNER":
        return
    if target_branch_id is None:
        if allow_null_for_owner and current_user.role == "OWNER":
            return
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Branch context required",
        )
    if current_user.branch_id is None or current_user.branch_id != target_branch_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied to this branch",
        )


def get_effective_branch_id(
    current_user: CurrentUser,
    requested_branch_id: Optional[int] = None,
) -> Optional[int]:
    """
    Resolve which branch_id the query should use.
    OWNER can optionally filter by requested_branch_id; others are locked to their own.
    """
    if current_user.role == "OWNER":
        return requested_branch_id  # None = all branches
    # Fail closed: a non-owner without a branch must never see "all branches".
    # 0 matches no branch_id, so the query returns nothing.
    return current_user.branch_id if current_user.branch_id is not None else 0
