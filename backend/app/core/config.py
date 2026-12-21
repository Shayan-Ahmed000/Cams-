"""
CAMS Application Configuration
Loads from environment variables / .env file.
"""

import json
from functools import lru_cache
from typing import Annotated, Optional, List
from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def parse_origins(value) -> List[str]:
    """Accept CORS_ORIGINS as a list, a JSON array string, a comma-separated string or a single URL.

    Whitespace, surrounding quotes, empty items and trailing slashes are dropped (a browser's Origin header never
    ends with '/'), duplicates are removed and the order is kept. None / "" -> [] (production checks reject that).
    """
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        if text.startswith("["):
            try:
                value = json.loads(text)
            except ValueError:
                value = text.strip("[]").split(",")      # tolerate [http://a,http://b] without quotes
        else:
            value = text.split(",")
    if not isinstance(value, (list, tuple, set)):
        raise ValueError("CORS_ORIGINS must be a URL, a comma-separated list of URLs or a JSON array")
    out: List[str] = []
    for item in value:
        origin = str(item).strip().strip("'\"").strip().rstrip("/")
        if origin and origin not in out:
            out.append(origin)
    return out


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    APP_NAME: str = "CAMS - Shayan Cricket Academy"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False  # secure default; set DEBUG=true in .env for local development only
    API_V1_PREFIX: str = "/api/v1"
    ENSURE_DEMO_ACCOUNTS: bool = False  # only honoured when DEBUG=true
    # Time zone of the business: MySQL sessions, "today", paid_at, overdue checks and API offsets (+05:00 for Karachi).
    APP_TIMEZONE: str = "Asia/Karachi"
    TESTING: bool = False               # set by the test-suite / CI; refused when DEBUG=false (see startup_checks)

    # Server (read by run.py; with `uvicorn app.main:app` pass --host/--port yourself)
    HOST: str = "127.0.0.1"             # use 0.0.0.0 only inside a container / behind a reverse proxy
    PORT: int = 8000
    RELOAD: Optional[bool] = None       # None -> auto-reload only when DEBUG=true

    # API docs: Swagger UI (/docs), ReDoc (/redoc) and /openapi.json
    ENABLE_DOCS: Optional[bool] = None  # None -> enabled only when DEBUG=true; set true/false to force

    # Safety guard: with DEBUG=false the API refuses to start while the public demo password is still valid
    # for a demo account (see scripts/rotate_demo_passwords.py). Only set true for a private test server.
    ALLOW_DEMO_CREDENTIALS: bool = False

    # MySQL
    MYSQL_HOST: str = "127.0.0.1"
    MYSQL_PORT: int = 3306
    MYSQL_USER: str = "cams_user"
    MYSQL_PASSWORD: str = "cams_password"
    MYSQL_DATABASE: str = "cams_shayan"
    MYSQL_POOL_SIZE: int = 10
    MYSQL_POOL_NAME: str = "cams_pool"

    # Payment callbacks are DISABLED (403) while this is empty - in dev and in production alike.
    # When set, a callback must carry a valid HMAC `signature` (or the shared secret itself, demo only).
    SANDBOX_CALLBACK_SECRET: Optional[str] = None
    # sandbox (default) simulates providers; live refuses online payments until a real gateway adapter is registered
    PAYMENT_GATEWAY_MODE: str = "sandbox"

    # Optional TLS for hosted MySQL (leave DB_SSL=false for local MySQL)
    DB_SSL: bool = False
    SSL_CA: Optional[str] = None  # path to CA bundle; enables certificate verification

    # JWT
    JWT_SECRET_KEY: str = "CHANGE-ME-IN-PRODUCTION-use-openssl-rand-hex-32"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15   # short on purpose; the SPA refreshes silently. Allowed range 1-120.
    @field_validator("ACCESS_TOKEN_EXPIRE_MINUTES")
    @classmethod
    def _access_lifetime_sane(cls, v):
        if not 1 <= v <= 120:
            raise ValueError("ACCESS_TOKEN_EXPIRE_MINUTES must be between 1 and 120 (default 15)")
        return v

    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Google OAuth
    GOOGLE_CLIENT_ID: Optional[str] = None  # If None → Google login disabled with clear banner

    # SMTP (Forgot Password)
    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: Optional[str] = None
    SMTP_USE_TLS: bool = True
    FRONTEND_URL: str = "http://localhost:5173"

    # Security
    MAX_FAILED_LOGINS: int = 5
    LOCKOUT_MINUTES: int = 15
    PASSWORD_RESET_EXPIRE_MINUTES: int = 15
    EMAIL_OTP_EXPIRE_MINUTES: int = 10

    # Rate limiting (per client IP, in-memory, per worker process). Complements the per-account lockout.
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_LOGIN_PER_MIN: int = 20
    RATE_LIMIT_REGISTER_PER_MIN: int = 10
    RATE_LIMIT_FORGOT_PER_MIN: int = 5
    RATE_LIMIT_RESET_PER_MIN: int = 10
    RATE_LIMIT_VERIFY_PER_MIN: int = 10
    RATE_LIMIT_TRIAL_PER_MIN: int = 5        # public trial form: per IP per minute (0 disables this bucket)
    TRIAL_DEDUPE_MINUTES: int = 10           # identical child (same branch + phone + name) re-submitted within N minutes -> 409; 0 disables
    TRUSTED_PROXY_COUNT: int = 1        # how many reverse proxies append to X-Forwarded-For (take the Nth entry from the right)
    RATE_LIMIT_REDIS_COOLDOWN: int = 10
    TRUST_PROXY_HEADERS: bool = False   # true only behind a reverse proxy you control (uses X-Forwarded-For)

    # Optional HttpOnly refresh-token cookie (the JSON body keeps working either way)
    AUTH_COOKIES: bool = True           # HttpOnly access+refresh cookies (+CSRF). Bearer header still works for API clients
    COOKIE_SAMESITE: str = "lax"        # lax | strict | none (none requires Secure + HTTPS)
    COOKIE_SECURE: Optional[bool] = None  # None -> Secure when DEBUG=false
    COOKIE_DOMAIN: Optional[str] = None
    REDIS_URL: Optional[str] = None     # shared rate limiter for several workers/servers; empty -> in-memory per process

    # Online (sandbox) payments: PENDING online payments older than this are cancelled and stop reserving the fee
    ONLINE_PAYMENT_EXPIRE_MINUTES: int = 30

    # CORS
    @field_validator("APP_TIMEZONE")
    @classmethod
    def _app_timezone_known(cls, v):
        from app.core.tz import resolve_timezone      # fail fast on a typo instead of silently using the wrong clock
        resolve_timezone(v)
        return (v or "").strip() or "Asia/Karachi"

    # One URL, comma-separated URLs or a JSON array all work.
    CORS_ORIGINS: Annotated[List[str], NoDecode] = [
        "http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:5174", "http://127.0.0.1:5174"]

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _cors_origins_flexible(cls, v):
        return parse_origins(v)

    @property
    def google_oauth_configured(self) -> bool:
        cid = (self.GOOGLE_CLIENT_ID or "").strip()
        # Placeholder text copied from the sample .env must not count as "configured"
        return bool(cid) and cid.endswith(".apps.googleusercontent.com") and not cid.lower().startswith("your")

    @property
    def docs_enabled(self) -> bool:
        return self.DEBUG if self.ENABLE_DOCS is None else bool(self.ENABLE_DOCS)

    @property
    def reload_enabled(self) -> bool:
        return self.DEBUG if self.RELOAD is None else bool(self.RELOAD)

    @property
    def cookie_secure(self) -> bool:
        return (not self.DEBUG) if self.COOKIE_SECURE is None else bool(self.COOKIE_SECURE)

    @property
    def smtp_configured(self) -> bool:
        return all([self.SMTP_HOST, self.SMTP_USER, self.SMTP_PASSWORD, self.SMTP_FROM_EMAIL])


@lru_cache
def get_settings() -> Settings:
    return Settings()
