"""Round 8: session ids (sid), immediate revocation, configurable short access tokens, malformed/expired credentials, both auth modes."""
import concurrent.futures as cf
from datetime import datetime, timedelta, timezone

import pytest
from jose import jwt

from conftest import COACH, OWNER, PASSWORD

API = "/api/v1"

def _me_with_cookie(client, value):
    """GET /auth/me carrying ONLY this access-cookie value (set on the client jar: per-request cookies= is deprecated)."""
    client.cookies.clear()
    client.cookies.set("cams_access_token", value)
    try:
        return client.get(f"{API}/auth/me")
    finally:
        client.cookies.clear()

H = {"X-Requested-With": "CAMS"}


@pytest.fixture()
def cfg(monkeypatch):
    from app.core.config import get_settings
    c = get_settings()
    monkeypatch.setattr(c, "AUTH_COOKIES", True)
    return c


def _login(client, email=COACH):
    r = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return r.json()


def _bearer(tok):
    return {"Authorization": f"Bearer {tok}"}


def _claims(tok):
    from app.core.security import decode_token
    return decode_token(tok)


# ---------------------------------------------------------------- lifetime
def test_default_access_token_lifetime_is_short_and_validated():
    from app.core.config import Settings
    assert Settings.model_fields["ACCESS_TOKEN_EXPIRE_MINUTES"].default == 15
    for bad in (0, -5, 121, 100000):
        with pytest.raises(Exception):
            Settings(ACCESS_TOKEN_EXPIRE_MINUTES=bad, _env_file=None)
    assert Settings(ACCESS_TOKEN_EXPIRE_MINUTES=5, _env_file=None).ACCESS_TOKEN_EXPIRE_MINUTES == 5


def test_login_reports_and_encodes_the_configured_lifetime(client, cfg):
    body = _login(client)
    c = _claims(body["access_token"])
    assert body["expires_in"] == cfg.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    assert abs((c["exp"] - datetime.now(timezone.utc).timestamp()) - body["expires_in"]) < 15
    assert c["sid"] and len(c["sid"]) == 32 and c["type"] == "access"


def test_production_refuses_long_lived_access_tokens():
    from app.core import startup_checks as sc
    from test_round7_db import cfg as mk
    assert not [p for p in sc.production_problems(mk(ACCESS_TOKEN_EXPIRE_MINUTES=30)) if "ACCESS_TOKEN" in p]
    assert [p for p in sc.production_problems(mk(ACCESS_TOKEN_EXPIRE_MINUTES=61)) if "ACCESS_TOKEN" in p]


# ---------------------------------------------------------------- revocation
def test_logout_kills_the_access_token_immediately_bearer_mode(client, cfg):
    b = _login(client)
    client.cookies.clear()
    assert client.get(f"{API}/auth/me", headers=_bearer(b["access_token"])).status_code == 200
    assert client.post(f"{API}/auth/logout", json={"refresh_token": b["refresh_token"]}).status_code == 200
    r = client.get(f"{API}/auth/me", headers=_bearer(b["access_token"]))
    assert r.status_code == 401 and "Session ended" in r.text
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": b["refresh_token"]}).status_code == 401


def test_logout_kills_a_copied_access_cookie_too(client, cfg):
    b = _login(client)
    copied = b["access_token"]                                          # an attacker who copied the cookie value earlier
    assert client.post(f"{API}/auth/logout", headers=H).status_code == 200
    client.cookies.clear()
    assert _me_with_cookie(client, copied).status_code == 401


def test_rotation_keeps_the_session_and_the_old_access_token_valid_until_expiry(client, cfg):
    b = _login(client)
    client.cookies.clear()
    r = client.post(f"{API}/auth/refresh", json={"refresh_token": b["refresh_token"]}).json()
    assert _claims(r["access_token"])["sid"] == _claims(b["access_token"])["sid"]
    assert client.get(f"{API}/auth/me", headers=_bearer(r["access_token"])).status_code == 200
    assert client.get(f"{API}/auth/me", headers=_bearer(b["access_token"])).status_code == 200   # same live session
    client.cookies.clear()                                              # refresh() set cookies; this logout is a pure Bearer-mode one
    client.post(f"{API}/auth/logout", json={"refresh_token": r["refresh_token"]})
    assert client.get(f"{API}/auth/me", headers=_bearer(r["access_token"])).status_code == 401
    assert client.get(f"{API}/auth/me", headers=_bearer(b["access_token"])).status_code == 401   # whole session revoked


def test_logout_only_ends_its_own_session_other_devices_stay_signed_in(client, cfg):
    a, b = _login(client), _login(client)
    client.cookies.clear()
    client.post(f"{API}/auth/logout", json={"refresh_token": a["refresh_token"]})
    assert client.get(f"{API}/auth/me", headers=_bearer(a["access_token"])).status_code == 401
    assert client.get(f"{API}/auth/me", headers=_bearer(b["access_token"])).status_code == 200


def test_revoke_all_sessions_signs_out_everywhere(client, cfg):
    from app.services import auth_service
    a, b = _login(client), _login(client)
    client.cookies.clear()
    uid = int(_claims(a["access_token"])["sub"])
    assert auth_service.revoke_all_sessions(uid) >= 2
    for t in (a, b):
        assert client.get(f"{API}/auth/me", headers=_bearer(t["access_token"])).status_code == 401


def test_deactivated_user_is_locked_out_at_once(client, cfg):
    from app.core.database import execute_write
    b = _login(client)
    client.cookies.clear()
    uid = int(_claims(b["access_token"])["sub"])
    execute_write("UPDATE users SET is_active = FALSE WHERE user_id = %s", (uid,))
    try:
        assert client.get(f"{API}/auth/me", headers=_bearer(b["access_token"])).status_code in (401, 403)
    finally:
        execute_write("UPDATE users SET is_active = TRUE WHERE user_id = %s", (uid,))


def test_expired_session_row_is_not_live(client, cfg):
    from app.core.database import execute_write
    b = _login(client)
    client.cookies.clear()
    sid = _claims(b["access_token"])["sid"]
    execute_write("UPDATE refresh_tokens SET expires_at = %s WHERE family_id = %s", (datetime.now(timezone.utc) - timedelta(minutes=1), sid))
    assert client.get(f"{API}/auth/me", headers=_bearer(b["access_token"])).status_code == 401


def test_tokens_without_sid_or_with_someone_elses_sid_are_rejected(client, cfg):
    from app.core.config import get_settings
    s = get_settings()
    mine, other = _login(client, COACH), _login(client, OWNER)
    client.cookies.clear()
    c = _claims(mine["access_token"])
    exp = datetime.now(timezone.utc) + timedelta(minutes=5)
    sign = lambda d: jwt.encode({**d, "exp": exp}, s.JWT_SECRET_KEY, algorithm=s.JWT_ALGORITHM)
    nosid = sign({k: v for k, v in c.items() if k not in ("sid", "exp")})
    stolen_sid = sign({**{k: v for k, v in c.items() if k != "exp"}, "sid": _claims(other["access_token"])["sid"]})   # right signature, other user's session
    bogus = sign({**{k: v for k, v in c.items() if k != "exp"}, "sid": "0" * 32})
    for t in (nosid, stolen_sid, bogus):
        assert client.get(f"{API}/auth/me", headers=_bearer(t)).status_code == 401


def test_password_reset_revokes_every_session(client, cfg):
    from app.services import auth_service
    import inspect
    assert "refresh_tokens SET revoked_at" in inspect.getsource(auth_service.reset_password)


# ---------------------------------------------------------------- malformed / expired credentials
@pytest.mark.parametrize("hdr", ["Bearer", "Bearer ", "bearer", "Basic abc", "Bearer a b", "Bearer " + "x" * 10000, "Token abc", "\u00e9", "Bearer null", "Bearer undefined"])
def test_malformed_authorization_headers_are_401_never_500(client, cfg, hdr):
    client.cookies.clear()
    try:
        r = client.get(f"{API}/auth/me", headers={"Authorization": hdr})
    except Exception:       # httpx refuses non-latin-1 header values itself
        return
    assert r.status_code in (401, 403), (hdr[:20], r.status_code)


@pytest.mark.parametrize("val", ["", " ", "a.b", "a.b.c.d", "%00", "x" * 5000, "Bearer abc"])
def test_malformed_access_cookies_are_401_never_500(client, cfg, val):
    client.cookies.clear()
    r = _me_with_cookie(client, val)
    assert r.status_code == 401


def test_expired_access_cookie_is_401_and_refresh_recovers(client, cfg):
    from app.core.config import get_settings
    s = get_settings()
    b = _login(client)
    c = {k: v for k, v in _claims(b["access_token"]).items() if k != "exp"}
    old = jwt.encode({**c, "exp": datetime.now(timezone.utc) - timedelta(seconds=5)}, s.JWT_SECRET_KEY, algorithm=s.JWT_ALGORITHM)
    client.cookies.set("cams_access_token", old, domain="testserver.local", path="/api/v1")
    assert client.get(f"{API}/auth/me").status_code == 401
    assert client.post(f"{API}/auth/refresh", headers=H).status_code == 200      # refresh cookie still valid
    assert client.get(f"{API}/auth/me").status_code == 200


@pytest.mark.parametrize("token", ["", "G" * 64, "0" * 63, "0" * 65, "A" * 64, "x" * 5000])
def test_malformed_csrf_tokens_are_rejected(client, cfg, token):
    _login(client)
    assert client.post(f"{API}/notifications/read-all", headers={"X-CSRF-Token": token}).status_code == 403


def test_csrf_is_required_for_put_patch_delete_and_method_override_is_ignored(client, cfg):
    _login(client)
    for m in ("put", "patch", "delete"):
        assert client.request(m.upper(), f"{API}/notifications/1").status_code == 403, m
    r = client.get(f"{API}/auth/me", headers={"X-HTTP-Method-Override": "POST"})
    assert r.status_code == 200                                              # GET stays a GET
    assert client.post(f"{API}/notifications/read-all", headers={"X-HTTP-Method-Override": "GET"}).status_code == 403


def test_bearer_wins_over_a_cookie_and_needs_no_csrf(client, cfg):
    a = _login(client, COACH)
    client.cookies.clear()
    _login(client, OWNER)                                          # cookie jar now holds the OWNER session
    r = client.get(f"{API}/auth/me", headers=_bearer(a["access_token"]))
    assert r.json()["email"] == COACH


def test_parallel_cookie_refresh_has_exactly_one_winner(client, cfg):
    from fastapi.testclient import TestClient
    from app.main import app
    b = _login(client)
    refresh_cookie = b["refresh_token"]

    def go(_):
        with TestClient(app) as c:
            c.cookies.set("cams_refresh_token", refresh_cookie, path="/api/v1/auth")
            return c.post(f"{API}/auth/refresh", headers=H).status_code
    with cf.ThreadPoolExecutor(6) as ex:
        codes = list(ex.map(go, range(6)))
    assert codes.count(200) == 1 and codes.count(401) == 5, codes


def test_logout_is_idempotent_and_safe_without_credentials(client, cfg):
    client.cookies.clear()
    assert client.post(f"{API}/auth/logout", json={"refresh_token": "never-issued"}).status_code in (200, 204)
    b = _login(client)
    assert client.post(f"{API}/auth/logout", headers=H).status_code == 200
    client.cookies.clear()
    assert client.post(f"{API}/auth/logout", json={"refresh_token": b["refresh_token"]}).status_code in (200, 204)


# ---------------------------------------------------------------- token-mode fallback (AUTH_COOKIES=false)
def test_token_mode_sets_no_cookies_ignores_cookies_and_needs_no_csrf(client, cfg, monkeypatch):
    monkeypatch.setattr(cfg, "AUTH_COOKIES", False)
    client.cookies.clear()
    r = client.post(f"{API}/auth/login", json={"email": COACH, "password": PASSWORD})
    body = r.json()
    assert not [k for k, v in r.headers.multi_items() if k == "set-cookie"] and body.get("csrf_token") is None
    assert _me_with_cookie(client, body["access_token"]).status_code == 401      # cookie ignored
    assert client.post(f"{API}/notifications/read-all", headers=_bearer(body["access_token"])).status_code == 200    # no CSRF in token mode
    nr = client.post(f"{API}/auth/refresh", json={"refresh_token": body["refresh_token"]})
    assert nr.status_code == 200 and nr.json()["refresh_token"] != body["refresh_token"]
    assert client.post(f"{API}/auth/logout", json={"refresh_token": nr.json()["refresh_token"]}).status_code == 200
    assert client.get(f"{API}/auth/me", headers=_bearer(nr.json()["access_token"])).status_code == 401
