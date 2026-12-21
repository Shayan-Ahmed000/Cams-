#!/usr/bin/env python3
"""Run the CAMS FastAPI server.

Configuration comes from the environment / backend/.env:
  HOST (default 127.0.0.1)   PORT (default 8000)   DEBUG (default false)   RELOAD (default: same as DEBUG)

Local development:  DEBUG=true in .env  -> auto-reload on code changes.
Production:         prefer a process manager running
                    `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 2 --no-proxy-headers`
                    (run.py also works: with DEBUG=false it never enables auto-reload).
"""
from app.core.config import Settings


def build_uvicorn_kwargs(cfg: Settings) -> dict:
    """Pure function (unit-tested): turn settings into uvicorn.run() arguments."""
    return {
        "app": "app.main:app",
        "host": cfg.HOST,
        "port": cfg.PORT,
        "reload": cfg.reload_enabled,
        "log_level": "debug" if cfg.DEBUG else "info",
        # uvicorn must not rewrite the client address from X-Forwarded-For on its own: app/core/rate_limit.py decides
        # (TRUST_PROXY_HEADERS + TRUSTED_PROXY_COUNT). Otherwise any loopback/proxy peer would be believed blindly.
        "proxy_headers": False,
    }


if __name__ == "__main__":
    import uvicorn

    import os
    import sys
    from app.core.startup_checks import missing_env_problem

    problem = None if os.environ.get("TESTING") else missing_env_problem()
    if problem:
        sys.exit("\nCAMS cannot start:\n" + problem + "\n")
    uvicorn.run(**build_uvicorn_kwargs(Settings()))
