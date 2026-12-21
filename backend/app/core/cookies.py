"""
HttpOnly cookie auth + CSRF protection (AUTH_COOKIES=true, the default).

* access token  -> cookie `cams_access_token`  (HttpOnly, SameSite, Secure when DEBUG=false, Path=/api/v1)
* refresh token -> cookie `cams_refresh_token` (HttpOnly, same flags,                Path=/api/v1/auth)
  The SPA never sees or stores either token. An `Authorization: Bearer` header still wins when present (API clients, tests).
* CSRF: browsers send cookies automatically, so every unsafe request (POST/PUT/PATCH/DELETE) that is authenticated ONLY by
  the access cookie must carry `X-CSRF-Token` = HMAC(JWT secret, access cookie). The token is returned in the login / refresh
  body and by GET /auth/csrf, and the SPA keeps it in memory only. It is useless without the HttpOnly cookie.
  /auth/refresh and /auth/logout (refresh cookie) need the custom header `X-Requested-With: CAMS`, which a cross-site form cannot send.
  An `Origin` header that is not in CORS_ORIGINS is rejected as well.
"""
import hashlib
import hmac
from typing import Optional

from fastapi import Request, Response

from app.core.config import get_settings

ACCESS_COOKIE = "cams_access_token"
REFRESH_COOKIE = "cams_refresh_token"
ACCESS_PATH = "/api/v1"
REFRESH_PATH = "/api/v1/auth"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
COOKIE_ONLY_PATHS = ("/auth/refresh", "/auth/logout")


def csrf_for(access_cookie: str) -> str:
    key = get_settings().JWT_SECRET_KEY.encode()
    return hmac.new(key, b"csrf:" + access_cookie.encode(), hashlib.sha256).hexdigest()


def _flags():
    s = get_settings()
    return dict(httponly=True, secure=s.cookie_secure, samesite=s.COOKIE_SAMESITE.lower(), domain=s.COOKIE_DOMAIN)


def set_auth_cookies(response: Response, tokens):
    """Set both cookies and fill tokens.csrf_token. Returns tokens (body unchanged otherwise)."""
    s = get_settings()
    if s.AUTH_COOKIES:
        response.set_cookie(ACCESS_COOKIE, tokens.access_token, max_age=s.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
                            path=ACCESS_PATH, **_flags())
        response.set_cookie(REFRESH_COOKIE, tokens.refresh_token, max_age=s.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
                            path=REFRESH_PATH, **_flags())
        tokens.csrf_token = csrf_for(tokens.access_token)
    return tokens


def clear_auth_cookies(response: Response):
    s = get_settings()
    response.delete_cookie(ACCESS_COOKIE, path=ACCESS_PATH, domain=s.COOKIE_DOMAIN)
    response.delete_cookie(REFRESH_COOKIE, path=REFRESH_PATH, domain=s.COOKIE_DOMAIN)


def csrf_violation(request: Request) -> Optional[str]:
    """Return an error message when a cookie-authenticated unsafe request fails the CSRF checks, else None."""
    s = get_settings()
    if not s.AUTH_COOKIES or request.method in SAFE_METHODS or request.headers.get("authorization"):
        return None
    path = request.url.path
    cookie_only = any(path.endswith(p) for p in COOKIE_ONLY_PATHS)
    access = request.cookies.get(ACCESS_COOKIE)
    refresh = request.cookies.get(REFRESH_COOKIE)
    if cookie_only:
        if not refresh:
            return None
    elif "/payments/callback/" in path:
        return None          # provider webhook: authenticated by signature, never by a browser cookie
    elif "/auth/" in path and not path.endswith("/auth/me"):
        return None          # login / register / reset ... never use the cookie
    elif not access:
        return None
    origin = request.headers.get("origin")
    if origin and origin not in s.CORS_ORIGINS:
        return "Origin not allowed"
    if cookie_only:
        if request.headers.get("x-requested-with") != "CAMS":
            return "Missing X-Requested-With header"
        return None
    supplied = request.headers.get("x-csrf-token", "")
    if not supplied or not hmac.compare_digest(supplied, csrf_for(access)):
        return "Invalid or missing CSRF token"
    return None
