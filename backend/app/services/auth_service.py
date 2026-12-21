"""
Authentication Service
Email/Password, Forgot/Reset Password, Google OAuth verification, Token rotation.
"""

import uuid
import logging
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException, status

from app.core.config import get_settings
from app.core.database import execute_query, execute_write, get_cursor
from app.core.email import send_email
from app.core.tz import localize, now_local
from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    generate_reset_token,
    hash_token,
    generate_refresh_token_value,
    hash_refresh_token,
)
from app.schemas.auth import CurrentUser, TokenResponse

logger = logging.getLogger(__name__)
settings = get_settings()


def _user_row_to_current(row: dict) -> CurrentUser:
    return CurrentUser(
        user_id=row["user_id"],
        email=row["email"],
        full_name=row["full_name"],
        phone=row.get("phone"),
        role=row["role"],
        branch_id=row.get("branch_id"),
        is_email_verified=bool(row.get("is_email_verified", False)),
    )


_DUMMY_HASH = None


def _dummy_hash() -> str:
    """bcrypt hash verified for unknown emails so a missing account costs the same time as a wrong password."""
    global _DUMMY_HASH
    if _DUMMY_HASH is None:
        _DUMMY_HASH = hash_password("cams-timing-equaliser-not-a-real-password")
    return _DUMMY_HASH


def authenticate_user(email: str, password: str) -> CurrentUser:
    """
    Validate email/password.

    Anti-enumeration contract: an unknown email, a wrong password, a Google-only account (no password) and any
    account-state problem reached with a WRONG password all answer the same 401 "Invalid email or password".
    Account-state guidance (locked / deactivated / unverified) is only revealed to someone who proved they know the
    password. Failed attempts still count towards the lockout, and a locked account stays locked for correct
    passwords too (it is rejected with 403, never logged in).
    """
    row = execute_query(
        """
        SELECT user_id, email, password_hash, full_name, phone, role, branch_id,
               is_active, is_email_verified, failed_login_count, locked_until
        FROM users WHERE email = %s
        """,
        (email.lower().strip(),),
        fetch_one=True,
    )

    def fail():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not row or not row.get("password_hash"):
        verify_password(password, _dummy_hash())      # same work as a real check; result ignored
        fail()

    password_ok = verify_password(password, row["password_hash"])

    locked = False
    if row.get("locked_until"):
        locked_until = row["locked_until"]
        if isinstance(locked_until, str):
            locked_until = datetime.fromisoformat(locked_until)
        locked = localize(locked_until) > now_local()

    if not password_ok:
        if not locked:                                  # attempts during a lock do not extend it
            new_count = (row.get("failed_login_count") or 0) + 1
            if new_count >= settings.MAX_FAILED_LOGINS:
                lock_until = now_local() + timedelta(minutes=settings.LOCKOUT_MINUTES)
                execute_write(
                    "UPDATE users SET failed_login_count = %s, locked_until = %s WHERE user_id = %s",
                    (new_count, lock_until, row["user_id"]),
                )
            else:
                execute_write(
                    "UPDATE users SET failed_login_count = %s WHERE user_id = %s",
                    (new_count, row["user_id"]),
                )
        fail()

    # --- credentials proven: now it is safe to explain the account state ---
    if locked:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account temporarily locked due to too many failed attempts. Try again later.",
        )
    if not row["is_active"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")
    if not row.get("is_email_verified"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Please verify your email address before logging in.")

    # Success — reset counters
    execute_write(
        "UPDATE users SET failed_login_count = 0, locked_until = NULL, last_login_at = %s WHERE user_id = %s",
        (now_local(), row["user_id"]),
    )
    return _user_row_to_current(row)



def _create_email_otp(user_id: int, email: str) -> dict:
    code = f"{secrets.randbelow(1_000_000):06d}"
    code_hash = hash_token(code)
    expires = now_local() + timedelta(minutes=settings.EMAIL_OTP_EXPIRE_MINUTES)
    execute_write(
        "UPDATE email_verification_codes SET is_used = TRUE WHERE user_id = %s AND is_used = FALSE",
        (user_id,),
    )
    execute_write(
        "INSERT INTO email_verification_codes (user_id, code_hash, expires_at) VALUES (%s, %s, %s)",
        (user_id, code_hash, expires),
    )
    if settings.smtp_configured:
        from app.core.email import send_email
        send_email(
            email,
            "Verify your Shayan Cricket Academy account",
            f"Your CAMS email verification code is {code}. It expires in {settings.EMAIL_OTP_EXPIRE_MINUTES} minutes. If you did not request this, ignore this email.",
        )
        return {"message": "Verification code sent to your email.", "email": email}
    if settings.DEBUG:
        return {
            "message": "SMTP is not configured. Development verification code is shown below.",
            "email_delivery": "not_configured",
            "dev_preview": {"verification_code": code, "expires_in_minutes": settings.EMAIL_OTP_EXPIRE_MINUTES},
        }
    logger.warning("Email verification requested for user %s but SMTP is not configured and DEBUG is off", user_id)
    return {
        "message": (
            "Your account was created, but this academy has not set up email sending yet, so no code could be sent. "
            "Please ask the academy Owner to mark your email as verified, then log in."
        ),
        "email_delivery": "not_configured",
    }


def register_user(
    email: str,
    password: str,
    full_name: str,
    phone: Optional[str] = None,
    branch_id: Optional[int] = None,
) -> dict:
    email = email.lower().strip()
    validated_branch_id: Optional[int] = None
    if branch_id is not None:
        branch_row = execute_query(
            "SELECT branch_id FROM branches WHERE branch_id = %s AND is_active = TRUE",
            (branch_id,),
            fetch_one=True,
        )
        if not branch_row:
            raise HTTPException(status_code=400, detail="Selected branch does not exist or is inactive.")
        validated_branch_id = branch_row["branch_id"]

    existing = execute_query("SELECT user_id, is_email_verified, role FROM users WHERE email = %s", (email,), fetch_one=True)
    if existing and existing.get("is_email_verified"):
        raise HTTPException(status_code=409, detail="An account with this email already exists. Please login.")
    if existing and existing.get("role") != "PLAYER":
        # Never let a public sign-up overwrite (or demote) a staff / parent account that is waiting for verification
        raise HTTPException(status_code=409, detail="An account with this email already exists. Please login or ask the Owner to verify it.")
    if existing:
        user_id = existing["user_id"]
        execute_write(
            "UPDATE users SET password_hash = %s, full_name = %s, phone = %s, branch_id = COALESCE(%s, branch_id), role = 'PLAYER', is_active = TRUE WHERE user_id = %s",
            (hash_password(password), full_name.strip(), phone, validated_branch_id, user_id),
        )
    else:
        user_id = execute_write(
            "INSERT INTO users (email, password_hash, full_name, phone, branch_id, role, is_email_verified, is_active) VALUES (%s, %s, %s, %s, %s, 'PLAYER', FALSE, TRUE)",
            (email, hash_password(password), full_name.strip(), phone, validated_branch_id),
            return_lastrowid=True,
        )
    return _create_email_otp(user_id, email)


def verify_email_code(email: str, code: str) -> dict:
    row = execute_query(
        "SELECT u.user_id, u.is_email_verified, v.verification_id, v.code_hash, v.expires_at, v.attempts, v.is_used FROM users u JOIN email_verification_codes v ON v.user_id = u.user_id WHERE u.email = %s ORDER BY v.verification_id DESC LIMIT 1",
        (email.lower().strip(),), fetch_one=True,
    )
    if not row:
        raise HTTPException(status_code=400, detail="No pending email verification found. Please sign up again.")
    if row["is_email_verified"]:
        # Not a success: nothing was verified by this request (and a spent/replayed code must never look like one).
        raise HTTPException(status_code=400, detail="This email is already verified. Please login.")
    if row["is_used"]:
        raise HTTPException(status_code=400, detail="This verification code has already been used. Request a new code.")
    expires = row["expires_at"]
    if isinstance(expires, str):
        expires = datetime.fromisoformat(expires)
    expires = localize(expires)
    if expires < now_local():
        raise HTTPException(status_code=400, detail="Verification code expired. Request a new code.")
    if row["attempts"] >= 5:
        raise HTTPException(status_code=429, detail="Too many incorrect attempts. Request a new code.")
    if hash_token(code) != row["code_hash"]:
        execute_write("UPDATE email_verification_codes SET attempts = attempts + 1 WHERE verification_id = %s", (row["verification_id"],))
        raise HTTPException(status_code=400, detail="Incorrect verification code.")
    # Consume the code ATOMICALLY (compare-and-set on is_used). Two simultaneous requests carrying the same correct
    # OTP both pass the SELECT above, but only one UPDATE matches is_used = FALSE: the loser is rejected and the
    # user is never marked verified by a code that was already spent.
    with get_cursor() as cur:
        cur.execute("UPDATE email_verification_codes SET is_used = TRUE WHERE verification_id = %s AND is_used = FALSE",
                    (row["verification_id"],))
        if cur.rowcount != 1:
            raise HTTPException(status_code=400, detail="This verification code has already been used. Request a new code.")
        cur.execute("UPDATE users SET is_email_verified = TRUE WHERE user_id = %s", (row["user_id"],))
    return {"message": "Email verified successfully. You can now login."}


def resend_email_verification(email: str) -> dict:
    row = execute_query("SELECT user_id, is_email_verified FROM users WHERE email = %s", (email.lower().strip(),), fetch_one=True)
    generic = {"message": "If an unverified account exists, a new verification code has been sent."}
    if not row or row["is_email_verified"]:
        return generic
    result = _create_email_otp(row["user_id"], email.lower().strip())
    extra = {k: result[k] for k in ("dev_preview", "email_delivery") if result.get(k)}
    if result.get("email_delivery") == "not_configured":
        extra["message"] = result["message"]
    return {**generic, **extra}


def issue_tokens(user: CurrentUser, family_id: Optional[str] = None) -> TokenResponse:
    family_id = family_id or uuid.uuid4().hex     # new login = new session id
    access = create_access_token(
        {
            "sid": family_id,
            "sub": str(user.user_id),
            "role": user.role,
            "branch_id": user.branch_id,
            "email": user.email,
        }
    )
    # Opaque refresh token stored as hash
    raw_refresh = generate_refresh_token_value()
    refresh_hash = hash_refresh_token(raw_refresh)
    expires_at = now_local() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    execute_write(
        """
        INSERT INTO refresh_tokens (user_id, token_hash, family_id, expires_at)
        VALUES (%s, %s, %s, %s)
        """,
        (user.user_id, refresh_hash, family_id, expires_at),
    )
    return TokenResponse(
        access_token=access,
        refresh_token=raw_refresh,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=user,
    )


def refresh_access_token(raw_refresh: str) -> TokenResponse:
    token_hash = hash_refresh_token(raw_refresh)
    row = execute_query(
        """
        SELECT rt.token_id, rt.user_id, rt.family_id, rt.expires_at, rt.revoked_at,
               u.email, u.full_name, u.phone, u.role, u.branch_id, u.is_active, u.is_email_verified
        FROM refresh_tokens rt
        JOIN users u ON u.user_id = rt.user_id
        WHERE rt.token_hash = %s
        """,
        (token_hash,),
        fetch_one=True,
    )
    if not row or row.get("revoked_at"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    expires = row["expires_at"]
    if isinstance(expires, str):
        expires = datetime.fromisoformat(expires)
    expires = localize(expires)
    if expires < now_local():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")
    if not row["is_active"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account deactivated")

    # Rotate: revoke old, issue new
    # Atomic: only one of several parallel refreshes with the same token may win
    won = execute_write(
        "UPDATE refresh_tokens SET revoked_at = %s WHERE token_id = %s AND revoked_at IS NULL",
        (now_local(), row["token_id"]),
    )
    if not won:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    user = CurrentUser(
        user_id=row["user_id"],
        email=row["email"],
        full_name=row["full_name"],
        phone=row.get("phone"),
        role=row["role"],
        branch_id=row.get("branch_id"),
        is_email_verified=bool(row.get("is_email_verified")),
    )
    return issue_tokens(user, family_id=row.get("family_id"))   # same session id: rotation keeps the session alive


def session_is_live(user_id: int, family_id: Optional[str]) -> bool:
    """True while the login session behind an access token (its `sid`) still has an unrevoked, unexpired refresh token."""
    if not family_id:
        return False
    row = execute_query(
        "SELECT 1 AS ok FROM refresh_tokens WHERE user_id = %s AND family_id = %s AND revoked_at IS NULL AND expires_at > %s LIMIT 1",
        (user_id, family_id, now_local()),
        fetch_one=True,
    )
    return bool(row)


def revoke_all_sessions(user_id: int) -> int:
    """Sign a user out everywhere (password change / reset, deactivation, admin action). Access tokens die at once."""
    return execute_write(
        "UPDATE refresh_tokens SET revoked_at = %s WHERE user_id = %s AND revoked_at IS NULL",
        (now_local(), user_id),
    )


def logout(raw_refresh: str) -> None:
    """Revoke the whole session (every refresh token of this login) so the access token stops working immediately too."""
    token_hash = hash_refresh_token(raw_refresh)
    row = execute_query("SELECT user_id, family_id FROM refresh_tokens WHERE token_hash = %s", (token_hash,), fetch_one=True)
    if not row:
        return
    now = now_local()
    if row.get("family_id"):
        execute_write("UPDATE refresh_tokens SET revoked_at = %s WHERE user_id = %s AND family_id = %s AND revoked_at IS NULL",
                      (now, row["user_id"], row["family_id"]))
    else:
        execute_write("UPDATE refresh_tokens SET revoked_at = %s WHERE token_hash = %s AND revoked_at IS NULL", (now, token_hash))


def request_password_reset(email: str) -> dict:
    """
    Generate reset token. If SMTP configured, would send email.
    If not, return token in response for development preview.
    Always returns generic message to prevent enumeration.
    """
    row = execute_query(
        "SELECT user_id, email, password_hash FROM users WHERE email = %s AND is_active = TRUE",
        (email.lower().strip(),),
        fetch_one=True,
    )
    generic_msg = "If an account with that email exists, a password reset link has been sent."

    if not row:
        return {"message": generic_msg}

    if not row.get("password_hash"):
        return {
            "message": "This account uses Google Sign-In. Please recover your password via Google Account Recovery."
        }

    raw_token = generate_reset_token()
    token_hash = hash_token(raw_token)
    expires = now_local() + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES)

    # Invalidate previous unused tokens
    execute_write(
        "UPDATE password_reset_tokens SET is_used = TRUE WHERE user_id = %s AND is_used = FALSE",
        (row["user_id"],),
    )
    execute_write(
        """
        INSERT INTO password_reset_tokens (user_id, token_hash, expires_at)
        VALUES (%s, %s, %s)
        """,
        (row["user_id"], token_hash, expires),
    )

    if settings.smtp_configured:
        reset_url = f"{settings.FRONTEND_URL.rstrip('/')}/reset-password?token={raw_token}"
        try:
            send_email(
                email,
                "Reset your Shayan Cricket Academy password",
                f"Use this link to reset your CAMS password (valid for {settings.PASSWORD_RESET_EXPIRE_MINUTES} minutes):\n\n{reset_url}\n\nIf you did not request this, ignore this email.",
            )
            return {"message": generic_msg}
        except Exception as exc:
            logger.warning("Password reset email failed for user %s: %s", row["user_id"], exc)
            if not settings.DEBUG:
                return {"message": generic_msg}

    if settings.DEBUG:
        return {
            "message": generic_msg,
            "dev_preview": {
                "reset_token": raw_token,
                "expires_in_minutes": settings.PASSWORD_RESET_EXPIRE_MINUTES,
                "note": "SMTP not configured or failed. Token shown for development only.",
            },
        }

    logger.warning("Password reset requested for user %s but SMTP is not configured and DEBUG is off", row["user_id"])
    return {"message": generic_msg}


def reset_password(raw_token: str, new_password: str) -> None:
    token_hash = hash_token(raw_token)
    row = execute_query(
        """
        SELECT token_id, user_id, expires_at, is_used
        FROM password_reset_tokens
        WHERE token_hash = %s
        """,
        (token_hash,),
        fetch_one=True,
    )
    if not row or row["is_used"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token")
    expires = row["expires_at"]
    if isinstance(expires, str):
        expires = datetime.fromisoformat(expires)
    expires = localize(expires)
    if expires < now_local():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired")

    hashed = hash_password(new_password)
    with get_cursor() as cur:
        cur.execute(
            "UPDATE users SET password_hash = %s, failed_login_count = 0, locked_until = NULL WHERE user_id = %s",
            (hashed, row["user_id"]),
        )
        cur.execute(
            "UPDATE password_reset_tokens SET is_used = TRUE WHERE token_id = %s",
            (row["token_id"],),
        )
        # Revoke all refresh tokens for security
        cur.execute(
            "UPDATE refresh_tokens SET revoked_at = %s WHERE user_id = %s AND revoked_at IS NULL",
            (now_local(), row["user_id"]),
        )


def verify_google_id_token(id_token: str) -> CurrentUser:
    """
    Verify Google ID token using google-auth library.
    Requires GOOGLE_CLIENT_ID to be set.
    """
    if not settings.google_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "message": "Google OAuth is not configured",
                "setup": (
                    "1. Go to Google Cloud Console → APIs & Services → Credentials\n"
                    "2. Create OAuth 2.0 Client ID (Web application)\n"
                    "3. Add authorized JavaScript origins (e.g. http://localhost:5173)\n"
                    "4. Set GOOGLE_CLIENT_ID in backend .env\n"
                    "5. Restart the server"
                ),
            },
        )
    try:
        from google.oauth2 import id_token as google_id_token
        from google.auth.transport import requests as google_requests

        info = google_id_token.verify_oauth2_token(
            id_token,
            google_requests.Request(),
            settings.GOOGLE_CLIENT_ID,
        )
        # Validate claims
        if info.get("iss") not in ("accounts.google.com", "https://accounts.google.com"):
            raise ValueError("Invalid issuer")
        if not info.get("email_verified"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Google email is not verified",
            )
        email = info["email"].lower()
        google_sub = info["sub"]
        full_name = info.get("name") or email.split("@")[0]

        # Find or create user
        row = execute_query(
            "SELECT user_id, email, full_name, phone, role, branch_id, is_active, is_email_verified, google_sub FROM users WHERE email = %s OR google_sub = %s",
            (email, google_sub),
            fetch_one=True,
        )
        if row:
            if not row["is_active"]:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account deactivated")
            # Google already verified this address: link the account and mark the email verified
            execute_write(
                "UPDATE users SET google_sub = COALESCE(google_sub, %s), is_email_verified = TRUE WHERE user_id = %s",
                (google_sub, row["user_id"]),
            )
            row["is_email_verified"] = True
            execute_write(
                "UPDATE users SET last_login_at = %s WHERE user_id = %s",
                (now_local(), row["user_id"]),
            )
            return _user_row_to_current(row)

        # New user via Google — default role PLAYER, no branch (must be assigned later)
        new_id = execute_write(
            """
            INSERT INTO users (email, password_hash, full_name, role, google_sub, is_email_verified, is_active)
            VALUES (%s, NULL, %s, 'PLAYER', %s, TRUE, TRUE)
            """,
            (email, full_name, google_sub),
            return_lastrowid=True,
        )
        row = execute_query(
            "SELECT user_id, email, full_name, phone, role, branch_id, is_email_verified FROM users WHERE user_id = %s",
            (new_id,),
            fetch_one=True,
        )
        return _user_row_to_current(row)

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Google token verification failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid Google ID token: {str(e)}",
        )
