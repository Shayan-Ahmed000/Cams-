"""
CAMS FastAPI Application Entry Point
Shayan Cricket Academy — Karachi Multi-Branch
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from app.core.cookies import csrf_violation
from fastapi.responses import JSONResponse

from app.core.config import get_settings
from app.core.database import init_db_pool, check_db_health, ensure_auth_tables, ensure_payment_constraints
from app.api.v1 import api_router

def _install_datetime_encoder():
    """Any naive datetime that reaches a JSON response is APP_TIMEZONE wall-clock: label it (+05:00 for Karachi)."""
    from datetime import datetime as _dt
    from fastapi.encoders import ENCODERS_BY_TYPE
    from app.core.tz import localize

    ENCODERS_BY_TYPE[_dt] = lambda value: localize(value).isoformat()


_install_datetime_encoder()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("cams")
settings = get_settings()

# No Content-Security-Policy on purpose: Swagger UI (/docs, only when enabled) loads its assets from a CDN. The API only returns JSON.
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-XSS-Protection": "0",  # legacy XSS auditor disabled (modern recommendation)
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s v%s", settings.APP_NAME, settings.APP_VERSION)
    if not settings.TESTING:
        from app.core.startup_checks import missing_env_problem
        problem = missing_env_problem()
        if problem:
            import os
            if os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID"):
                logger.warning("Render startup env check warning: %s", problem)
            else:
                raise RuntimeError(problem)       # fail fast with the fix, instead of silently using built-in defaults
    if not settings.DEBUG:
        from app.core.startup_checks import run_production_checks
        try:
            run_production_checks(settings)   # weak secrets / bad CORS / default DB password -> refuse to start
        except RuntimeError as exc:
            import os
            if os.environ.get("RENDER") or os.environ.get("RENDER_SERVICE_ID"):
                logger.warning("Render production check warning: %s", exc)
            else:
                raise
    from app.core.demo_accounts import DemoCredentialsError, assert_no_demo_credentials
    try:
        init_db_pool()
        ensure_auth_tables()
        ensure_payment_constraints()
        if settings.DEBUG and settings.ENSURE_DEMO_ACCOUNTS:
            from app.core.demo_accounts import ensure_demo_accounts
            ensure_demo_accounts()
        if check_db_health():
            logger.info("Database connection healthy")
        else:
            logger.warning("Database health check failed — some endpoints may not work")
        if not settings.DEBUG and not settings.ALLOW_DEMO_CREDENTIALS:
            assert_no_demo_credentials()   # raises DemoCredentialsError -> server does not start
    except DemoCredentialsError:
        raise
    except Exception as e:
        logger.error("DB pool init error: %s", e)
    yield
    logger.info("Shutting down CAMS")


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Cricket Academy Management System for Shayan Cricket Academy (Karachi). "
        "Single academy, multiple branches, strict RBAC & branch isolation. "
        "Pure mysql-connector-python (no ORM)."
    ),
    lifespan=lifespan,
    # Swagger UI / ReDoc / openapi.json are off unless DEBUG=true or ENABLE_DOCS=true
    docs_url="/docs" if settings.docs_enabled else None,
    redoc_url="/redoc" if settings.docs_enabled else None,
    openapi_url="/openapi.json" if settings.docs_enabled else None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.middleware("http")
async def csrf_protection(request: Request, call_next):
    """Cookie-auth CSRF guard (see app/core/cookies.py). Bearer-header and anonymous requests are unaffected."""
    problem = csrf_violation(request)
    if problem:
        return JSONResponse(status_code=403, content={"detail": f"CSRF check failed: {problem}"})
    return await call_next(request)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Add standard security response headers to every response (API, /docs, errors)."""
    response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/")
def root():
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "docs": "/docs" if settings.docs_enabled else None,
        "api": settings.API_V1_PREFIX,
        "google_oauth_configured": settings.google_oauth_configured,
    }


@app.get("/health")
def health():
    db_ok = check_db_health()
    return JSONResponse(
        status_code=200 if db_ok else 503,
        content={
            "status": "ok" if db_ok else "degraded",
            "database": "connected" if db_ok else "unreachable",
        },
    )
