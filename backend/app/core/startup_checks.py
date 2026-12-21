"""Production start-up checks (DEBUG=false). Pure functions so they can be unit-tested."""
import logging
import os
from pathlib import Path

logger = logging.getLogger("cams.startup")

WEAK_WORDS = ("change-me", "changeme", "change_me", "secret", "password", "example", "your-", "default", "test")
DEFAULT_DB_PASSWORDS = {"", "cams_password", "password", "root", "123456", "admin", "mysql"}
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}


def jwt_secret_problem(secret: str):
    s = secret or ""
    low = s.lower()
    if len(s) < 32:
        return "JWT_SECRET_KEY is shorter than 32 characters"
    if any(w in low for w in WEAK_WORDS):
        return "JWT_SECRET_KEY looks like a placeholder/default (contains a common word such as 'change-me' or 'secret')"
    if len(set(s)) < 12:
        return "JWT_SECRET_KEY has too little variety (use: openssl rand -hex 32)"
    return None


def production_problems(cfg):
    """Fatal problems for DEBUG=false. Empty list = OK to start."""
    out = []
    p = jwt_secret_problem(cfg.JWT_SECRET_KEY)
    if p:
        out.append(p + ". Generate one with: openssl rand -hex 32")
    if (cfg.MYSQL_PASSWORD or "").lower() in DEFAULT_DB_PASSWORDS and cfg.MYSQL_HOST not in LOCAL_HOSTS:
        out.append("MYSQL_PASSWORD is empty/default for a non-local database host")
    if cfg.AUTH_COOKIES and cfg.COOKIE_SAMESITE.lower() == "none" and not cfg.cookie_secure:
        out.append("COOKIE_SAMESITE=none requires COOKIE_SECURE=true")
    if cfg.ACCESS_TOKEN_EXPIRE_MINUTES > 60:
        out.append("ACCESS_TOKEN_EXPIRE_MINUTES above 60 is not allowed in production (use 15-30; the SPA refreshes silently)")
    if getattr(cfg, "TESTING", False):
        out.append("TESTING=true must not be set when DEBUG=false (it is for the test-suite / CI only)")
    if not cfg.CORS_ORIGINS or any(o.strip() == "*" for o in cfg.CORS_ORIGINS):
        out.append("CORS_ORIGINS must list your frontend origin(s); '*' is not allowed with credentials")
    return out


def production_warnings(cfg):
    out = []
    if cfg.MYSQL_HOST not in LOCAL_HOSTS and not cfg.DB_SSL:
        out.append("MYSQL_HOST is remote but DB_SSL=false: database traffic is not encrypted")
    if cfg.DB_SSL and not (cfg.SSL_CA or "").strip():
        out.append("DB_SSL=true without SSL_CA: traffic is encrypted but the server certificate is not verified")
    if not cfg.REDIS_URL:
        out.append("REDIS_URL is not set: rate limits are per worker process (use 1 worker or set REDIS_URL)")
    if any(o.startswith("http://") and "localhost" not in o and "127.0.0.1" not in o for o in cfg.CORS_ORIGINS):
        out.append("CORS_ORIGINS contains a plain http:// origin")
    if not (getattr(cfg, "SANDBOX_CALLBACK_SECRET", "") or ""):
        out.append("SANDBOX_CALLBACK_SECRET is empty: payment callbacks are disabled")
    return out


def run_production_checks(cfg):
    """Raise RuntimeError on fatal problems, log warnings."""
    problems = production_problems(cfg)
    if problems:
        raise RuntimeError("Refusing to start with DEBUG=false:\n  - " + "\n  - ".join(problems))
    for w in production_warnings(cfg):
        logger.warning("production check: %s", w)


MISSING_ENV_MESSAGE = (
    "backend/.env was not found (looked in {where}).\n"
    "  1. Run this once from the backend folder:\n"
    "       Linux/macOS:  cp .env.example .env\n"
    "       Windows:      copy .env.example .env\n"
    "  2. Open .env and set MYSQL_PASSWORD and JWT_SECRET_KEY (generate one with: "
    "python -c \"import secrets; print(secrets.token_hex(32))\").\n"
    "  3. Start again. Steps: QUICKSTART.md. Never commit or zip the real .env.\n"
    "(Hosting with real environment variables instead of a file? Set MYSQL_PASSWORD and JWT_SECRET_KEY there.)"
)


def missing_env_problem(env_file=".env", environ=None):
    """Return an actionable message when there is NO .env file AND the essential secrets are not in the process
    environment either (hosted deployments that use real environment variables are fine). None = all good.
    Pure function, unit-tested."""
    environ = os.environ if environ is None else environ
    path = Path(env_file)
    if path.is_file():
        return None
    if environ.get("MYSQL_PASSWORD") and environ.get("JWT_SECRET_KEY"):
        return None
    return MISSING_ENV_MESSAGE.format(where=str(path.resolve()))
