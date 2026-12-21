"""
Auth API Routes
"""

from typing import Annotated, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, Response

from app.schemas.auth import (
    LoginRequest,
    RegisterRequest,
    VerifyEmailRequest,
    ResendVerificationRequest,
    TokenResponse,
    RefreshRequest,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    GoogleLoginRequest,
    MessageResponse,
    CurrentUser,
)
from app.services import auth_service
from app.core.deps import get_current_user
from app.core.config import get_settings
from app.core.rate_limit import rate_limit

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()

from app.core.cookies import (REFRESH_COOKIE, ACCESS_COOKIE, set_auth_cookies as _set_refresh_cookie,
                                  clear_auth_cookies, csrf_for)


def _refresh_value(request: Request, body: Optional[RefreshRequest]) -> str:
    raw = (body.refresh_token if body and body.refresh_token else None) or (
        request.cookies.get(REFRESH_COOKIE) if settings.AUTH_COOKIES else None)
    if not raw:
        raise HTTPException(status_code=422, detail="refresh_token is required")
    return raw


@router.get("/google-status")
def google_oauth_status():
    """Frontend can check whether Google login is available."""
    if settings.google_oauth_configured:
        return {"configured": True, "client_id": settings.GOOGLE_CLIENT_ID}
    return {
        "configured": False,
        "message": "Google OAuth is not configured. Set GOOGLE_CLIENT_ID in .env",
        "setup_steps": [
            "Create OAuth 2.0 Client ID in Google Cloud Console (Web application)",
            "Add authorized JavaScript origin (e.g. http://localhost:5173)",
            "Add authorized redirect URI if needed",
            "Copy Client ID into backend .env as GOOGLE_CLIENT_ID=...",
            "Restart the FastAPI server",
        ],
    }


@router.post("/register", dependencies=[Depends(rate_limit("register", "RATE_LIMIT_REGISTER_PER_MIN"))])
def register(body: RegisterRequest):
    return auth_service.register_user(body.email, body.password, body.full_name, body.phone, getattr(body, 'branch_id', None))


@router.post("/verify-email", dependencies=[Depends(rate_limit("verify", "RATE_LIMIT_VERIFY_PER_MIN"))])
def verify_email(body: VerifyEmailRequest):
    return auth_service.verify_email_code(body.email, body.code)


@router.post("/resend-verification", dependencies=[Depends(rate_limit("forgot", "RATE_LIMIT_FORGOT_PER_MIN"))])
def resend_verification(body: ResendVerificationRequest):
    return auth_service.resend_email_verification(body.email)


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(rate_limit("login", "RATE_LIMIT_LOGIN_PER_MIN"))])
def login(body: LoginRequest, response: Response):
    user = auth_service.authenticate_user(body.email, body.password)
    return _set_refresh_cookie(response, auth_service.issue_tokens(user))


@router.post("/refresh", response_model=TokenResponse)
def refresh(request: Request, response: Response, body: Optional[RefreshRequest] = None):
    return _set_refresh_cookie(response, auth_service.refresh_access_token(_refresh_value(request, body)))


@router.post("/logout", response_model=MessageResponse)
def logout(request: Request, response: Response, body: Optional[RefreshRequest] = None):
    auth_service.logout(_refresh_value(request, body))
    clear_auth_cookies(response)
    return MessageResponse(message="Logged out successfully")


@router.post("/forgot-password", dependencies=[Depends(rate_limit("forgot", "RATE_LIMIT_FORGOT_PER_MIN"))])
def forgot_password(body: ForgotPasswordRequest):
    return auth_service.request_password_reset(body.email)


@router.post("/reset-password", response_model=MessageResponse, dependencies=[Depends(rate_limit("reset", "RATE_LIMIT_RESET_PER_MIN"))])
def reset_password(body: ResetPasswordRequest):
    auth_service.reset_password(body.token, body.new_password)
    return MessageResponse(message="Password has been reset successfully. Please login.")


@router.post("/google", response_model=TokenResponse, dependencies=[Depends(rate_limit("login", "RATE_LIMIT_LOGIN_PER_MIN"))])
def google_login(body: GoogleLoginRequest, response: Response):
    user = auth_service.verify_google_id_token(body.id_token)
    return _set_refresh_cookie(response, auth_service.issue_tokens(user))


@router.get("/csrf")
def csrf_token(request: Request, current_user: Annotated[CurrentUser, Depends(get_current_user)]):
    """Cookie mode: CSRF token for the current access cookie (the SPA calls this after a page reload)."""
    access = request.cookies.get(ACCESS_COOKIE)
    return {"csrf_token": csrf_for(access) if access else None}


@router.get("/me", response_model=CurrentUser)
def me(current_user: Annotated[CurrentUser, Depends(get_current_user)]):
    return current_user
