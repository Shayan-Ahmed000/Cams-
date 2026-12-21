"""
Auth-related Pydantic v2 schemas
"""

from typing import Optional
from pydantic import BaseModel, EmailStr, Field, field_validator

from app.utils.validators import validate_person_name, validate_pk_phone, validate_password_strength


class TokenPayload(BaseModel):
    sub: str
    type: str
    exp: Optional[int] = None
    role: Optional[str] = None
    branch_id: Optional[int] = None


class CurrentUser(BaseModel):
    user_id: int
    email: str
    full_name: str
    phone: Optional[str] = None
    role: str
    branch_id: Optional[int] = None
    is_email_verified: bool = False


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds
    user: CurrentUser
    csrf_token: Optional[str] = None  # cookie mode only: send as X-CSRF-Token on POST/PUT/PATCH/DELETE


class RefreshRequest(BaseModel):
    refresh_token: str


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., max_length=120)
    phone: str = Field(..., max_length=11)
    branch_id: Optional[int] = Field(default=None, ge=1)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        return validate_person_name(v)

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return validate_password_strength(v)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return validate_pk_phone(v)


class VerifyEmailRequest(BaseModel):
    email: EmailStr
    code: str = Field(..., min_length=6, max_length=6, pattern=r"^[0-9]{6}$")


class ResendVerificationRequest(BaseModel):
    email: EmailStr


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(..., min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, v: str) -> str:
        return validate_password_strength(v)


class GoogleLoginRequest(BaseModel):
    id_token: str  # Google ID token from frontend GIS


class MessageResponse(BaseModel):
    message: str
    detail: Optional[str] = None


class PasswordResetDevPreview(BaseModel):
    """Returned only when SMTP is not configured (development)."""
    message: str
    reset_token: str
    expires_in_minutes: int
    note: str = "SMTP not configured. This token is shown for development only. Do not use in production."
