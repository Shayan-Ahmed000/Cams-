"""Round 6: HttpOnly cookie auth + CSRF, shared (Redis) rate limiting, token/JWT/SQLi/CORS probes, refresh race."""
import base64
import concurrent.futures as cf
import json
import time
import uuid

import pytest

from conftest import COACH, OWNER, PASSWORD
from app.services.payment_gateways import callback_signature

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


def _login(client, email=COACH):
    r = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
    return r


@pytest.fixture()
def cfg(monkeypatch):
    from app.core.config import get_settings
    c = get_settings()
    monkeypatch.setattr(c, "AUTH_COOKIES", True)
    return c


# ---------------------------------------------------------------- cookie login / cookie-only access
def test_login_sets_httponly_access_and_refresh_cookies_and_csrf_token(client, cfg):
    r = _login(client)
    cookies = [v.lower() for k, v in r.headers.multi_items() if k == "set-cookie"]
    names = {c.split("=")[0] for c in cookies}
    assert names == {"cams_access_token", "cams_refresh_token"}
    assert all("httponly" in c and "samesite=lax" in c for c in cookies)
    assert any("path=/api/v1/auth" in c for c in cookies) and any("path=/api/v1;" in c or c.endswith("path=/api/v1") for c in cookies)
    assert r.json()["csrf_token"] and len(r.json()["csrf_token"]) == 64


def test_cookie_alone_authenticates_safe_requests_without_a_header(client, cfg):
    _login(client)
    assert "authorization" not in client.headers
    me = client.get(f"{API}/auth/me")
    assert me.status_code == 200 and me.json()["email"] == COACH


def test_no_cookie_no_header_is_401_and_garbage_cookie_is_401(client, cfg):
    assert client.get(f"{API}/auth/me").status_code == 401
    client.cookies.set("cams_access_token", "not-a-jwt", path="/api/v1")
    assert client.get(f"{API}/auth/me").status_code == 401


def test_refresh_token_cannot_be_used_as_access_cookie(client, cfg):
    login = _login(client)
    client.cookies.clear()
    client.cookies.set("cams_access_token", login.json()["refresh_token"], path="/api/v1")
    assert client.get(f"{API}/auth/me").status_code == 401


def test_cookie_mode_off_ignores_the_access_cookie(client, cfg, monkeypatch):
    _login(client)
    monkeypatch.setattr(cfg, "AUTH_COOKIES", False)
    assert client.get(f"{API}/auth/me").status_code == 401


# ---------------------------------------------------------------- CSRF
def test_unsafe_cookie_request_needs_csrf_token(client, cfg):
    csrf = _login(client).json()["csrf_token"]
    url = f"{API}/notifications/read-all"
    assert client.post(url).status_code == 403                                           # missing
    assert client.post(url, headers={"X-CSRF-Token": "0" * 64}).status_code == 403       # wrong
    assert client.post(url, headers={"X-CSRF-Token": csrf}).status_code == 200          # correct


def test_csrf_token_endpoint_matches_login_and_is_per_session(client, cfg):
    a = _login(client).json()["csrf_token"]
    assert client.get(f"{API}/auth/csrf").json()["csrf_token"] == a
    client.cookies.clear()
    b = _login(client, OWNER).json()["csrf_token"]
    assert a != b
    assert client.post(f"{API}/notifications/read-all", headers={"X-CSRF-Token": a}).status_code == 403  # other session's token


def test_foreign_origin_is_rejected_even_with_valid_csrf(client, cfg):
    csrf = _login(client).json()["csrf_token"]
    r = client.post(f"{API}/notifications/read-all", headers={"X-CSRF-Token": csrf, "Origin": "https://evil.example"})
    assert r.status_code == 403 and "Origin" in r.text


def test_bearer_header_requests_do_not_need_csrf(client, cfg):
    token = _login(client).json()["access_token"]
    client.cookies.clear()
    r = client.post(f"{API}/notifications/read-all", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200


def test_refresh_and_logout_need_the_custom_header(client, cfg):
    _login(client)
    assert client.post(f"{API}/auth/refresh").status_code == 403
    assert client.post(f"{API}/auth/logout").status_code == 403
    assert client.post(f"{API}/auth/refresh", headers={**H, "Origin": "https://evil.example"}).status_code == 403
    assert client.post(f"{API}/auth/refresh", headers=H).status_code == 200


def test_login_still_works_with_a_stale_cookie_present(client, cfg):
    client.cookies.set("cams_access_token", "stale", path="/api/v1")
    assert client.post(f"{API}/auth/login", json={"email": COACH, "password": PASSWORD}).status_code == 200


# ---------------------------------------------------------------- refresh rotation / logout revocation
def test_refresh_rotates_and_old_refresh_token_is_dead(client, cfg):
    old = _login(client).json()["refresh_token"]
    r = client.post(f"{API}/auth/refresh", headers=H)
    assert r.status_code == 200 and r.json()["refresh_token"] != old and r.json()["csrf_token"]
    client.cookies.clear()
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": old}).status_code == 401


def test_parallel_refresh_with_one_token_has_exactly_one_winner(client, cfg):
    tok = _login(client).json()["refresh_token"]
    client.cookies.clear()

    def go(_):
        from fastapi.testclient import TestClient
        from app.main import app
        with TestClient(app) as c:
            return c.post(f"{API}/auth/refresh", json={"refresh_token": tok}).status_code

    with cf.ThreadPoolExecutor(8) as ex:
        codes = list(ex.map(go, range(8)))
    assert codes.count(200) == 1 and codes.count(401) == 7, codes


def test_logout_revokes_refresh_token_and_clears_cookies(client, cfg):
    tok = _login(client).json()["refresh_token"]
    r = client.post(f"{API}/auth/logout", headers=H)
    assert r.status_code == 200
    deleted = [v.lower() for k, v in r.headers.multi_items() if k == "set-cookie"]
    assert len(deleted) == 2 and all("max-age=0" in c or "expires=" in c for c in deleted)
    client.cookies.clear()
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": tok}).status_code == 401
    assert client.get(f"{API}/auth/me").status_code == 401


# ---------------------------------------------------------------- JWT / injection / CORS probes
def _b64(d):
    return base64.urlsafe_b64encode(json.dumps(d).encode()).rstrip(b"=").decode()


def test_jwt_alg_none_tampered_and_expired_tokens_are_rejected(client, cfg):
    good = _login(client).json()["access_token"]
    client.cookies.clear()
    head, body, sig = good.split(".")
    payload = json.loads(base64.urlsafe_b64decode(body + "=="))
    admin = dict(payload, role="OWNER", sub="1")
    forged = [
        f"{_b64({'alg': 'none', 'typ': 'JWT'})}.{_b64(admin)}.",
        f"{head}.{_b64(admin)}.{sig}",                         # payload changed, old signature
        f"{head}.{body}.{sig[:-3]}abc",                        # signature corrupted
        f"{_b64({'alg': 'HS256', 'typ': 'JWT'})}.{_b64(dict(payload, exp=int(time.time()) - 10))}.{sig}",
        "a.b.c", "", "Bearer",
    ]
    for t in forged:
        assert client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {t}"}).status_code == 401, t[:40]
        assert _me_with_cookie(client, t).status_code == 401, t[:40]


@pytest.mark.parametrize("evil", ["' OR '1'='1", "admin'--", "x' UNION SELECT 1,2,3-- ", "\\", "%00", "a" * 5000])
def test_sql_injection_strings_never_authenticate_or_500(client, cfg, evil):
    r = client.post(f"{API}/auth/login", json={"email": evil + "@x.com", "password": evil})
    assert r.status_code in (401, 422)
    h = {"Authorization": f"Bearer {_login(client, OWNER).json()['access_token']}"}
    for path in ("/players?search=", "/players/search?q=", "/teams?search="):
        assert client.get(f"{API}{path}{evil[:200]}", headers=h).status_code < 500


def test_cors_allows_configured_origin_with_credentials_and_not_others(client, cfg):
    ok = cfg.CORS_ORIGINS[0]
    r = client.options(f"{API}/auth/login", headers={"Origin": ok, "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") == ok and r.headers.get("access-control-allow-credentials") == "true"
    r = client.options(f"{API}/auth/login", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def test_lockout_after_repeated_bad_passwords(client, cfg):
    email = "coach.bilal@shayancricket.pk"
    for _ in range(5):
        client.post(f"{API}/auth/login", json={"email": email, "password": "wrong-Pass1"})
    r = client.post(f"{API}/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code in (423, 429, 403, 401) and r.status_code != 200
    # unlock for later tests - through the app's own pool, so it uses whatever DB credentials this environment configured
    from app.core.database import execute_write
    execute_write("UPDATE users SET failed_login_count=0, locked_until=NULL WHERE email=%s", (email,))


# ---------------------------------------------------------------- shared (Redis) rate limiter
@pytest.fixture()
def fake_redis(monkeypatch):
    fakeredis = pytest.importorskip("fakeredis")
    from app.core import rate_limit as rl
    from app.core.config import get_settings
    c = get_settings()
    server = fakeredis.FakeServer()
    client = fakeredis.FakeRedis(server=server, decode_responses=True)
    monkeypatch.setattr(c, "REDIS_URL", "redis://fake:6379/0")
    monkeypatch.setattr(c, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setitem(rl._REDIS, "url", "redis://fake:6379/0")
    monkeypatch.setitem(rl._REDIS, "client", client)
    monkeypatch.setitem(rl._REDIS, "warned", False)
    rl.reset_rate_limits()
    yield client
    rl.reset_rate_limits()


def _statuses(fn, n):
    return [fn().status_code for _ in range(n)]


def test_redis_limiter_covers_login_register_forgot_and_reset(client, fake_redis, monkeypatch):
    from app.core.config import get_settings
    c = get_settings()
    for name in ("LOGIN", "REGISTER", "FORGOT", "RESET"):
        monkeypatch.setattr(c, f"RATE_LIMIT_{name}_PER_MIN", 3)
    calls = {
        "login": lambda: client.post(f"{API}/auth/login", json={"email": "nobody@x.com", "password": "Wrong-pass1"}),
        "register": lambda: client.post(f"{API}/auth/register", json={"email": "bad", "password": "x", "full_name": "x"}),
        "forgot": lambda: client.post(f"{API}/auth/forgot-password", json={"email": "nobody@x.com"}),
        "reset": lambda: client.post(f"{API}/auth/reset-password", json={"token": "x" * 20, "new_password": "Abcdef12"}),
    }
    for name, fn in calls.items():
        codes = _statuses(fn, 5)
        assert codes[:3] != [429] * 3 and 429 not in codes[:3], (name, codes)
        assert codes[3:] == [429, 429], (name, codes)
    assert any(k.startswith("cams:rl:login:") for k in fake_redis.keys("*"))


def test_redis_counters_are_shared_between_workers(fake_redis):
    """Two 'workers' = the in-memory table is wiped between hits; the Redis counter still blocks."""
    from fastapi import HTTPException
    from app.core import rate_limit as rl
    for _ in range(3):
        rl.check_rate_limit("login", "9.9.9.9", 3)
        rl._HITS.clear()                                   # a different process would have an empty local table
    with pytest.raises(HTTPException) as e:
        rl.check_rate_limit("login", "9.9.9.9", 3)
    assert e.value.status_code == 429 and int(e.value.headers["Retry-After"]) >= 1
    rl.check_rate_limit("login", "8.8.8.8", 3)             # another IP unaffected


def test_redis_counter_window_expires(fake_redis):
    from app.core import rate_limit as rl
    rl.check_rate_limit("login", "7.7.7.7", 3)
    key = next(k for k in fake_redis.keys("cams:rl:login:7.7.7.7:*"))
    assert 0 < fake_redis.ttl(key) <= 121          # kept for two windows (weighted counter)


def test_redis_outage_falls_back_to_memory_limits(fake_redis, monkeypatch):
    from fastapi import HTTPException
    from app.core import rate_limit as rl

    class Dead:
        def pipeline(self, *a, **k):
            raise ConnectionError("redis down")
    monkeypatch.setitem(rl._REDIS, "client", Dead())
    for _ in range(3):
        rl.check_rate_limit("login", "6.6.6.6", 3)         # does not raise, does not block logins
    with pytest.raises(HTTPException):
        rl.check_rate_limit("login", "6.6.6.6", 3)         # in-memory limit still protects


def test_unconfigured_redis_uses_memory(client, monkeypatch):
    from app.core import rate_limit as rl
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "REDIS_URL", None)
    assert rl._redis_client() is None


# ---------------------------------------------------------------- payment callback authentication
def _cb(client, ref="NOPE-123", **kw):
    body = {"transaction_ref": ref, "provider_ref": "PR-1", "status": "SUCCESS", "amount": "100"}
    body.update(kw)
    return client.post(f"{API}/finance/payments/callback/sandbox", json=body)


def test_callbacks_are_refused_in_production_without_a_secret(client, monkeypatch):
    from app.services import finance_service as fs
    monkeypatch.setattr(fs.settings, "DEBUG", False)
    monkeypatch.setattr(fs.settings, "SANDBOX_CALLBACK_SECRET", "", raising=False)
    monkeypatch.delenv("SANDBOX_CALLBACK_SECRET", raising=False)
    assert _cb(client).status_code == 403


def test_callbacks_are_refused_in_dev_mode_without_a_secret_too(client, monkeypatch):
    """DEBUG=true must not open the webhook: no secret -> 403, even for a perfectly valid-looking callback."""
    from app.services import finance_service as fs
    monkeypatch.setattr(fs.settings, "DEBUG", True)
    monkeypatch.setattr(fs.settings, "SANDBOX_CALLBACK_SECRET", "", raising=False)
    monkeypatch.delenv("SANDBOX_CALLBACK_SECRET", raising=False)
    r = _cb(client)
    assert r.status_code == 403 and "disabled" in r.json()["detail"].lower()
    assert _cb(client, signature="anything").status_code == 403


def test_callback_signature_hmac_static_secret_and_tampering(client, monkeypatch):
    from app.services import finance_service as fs
    monkeypatch.setattr(fs.settings, "DEBUG", False)
    monkeypatch.setattr(fs.settings, "SANDBOX_CALLBACK_SECRET", "whsec_test", raising=False)
    assert _cb(client).status_code == 401                                            # unsigned
    assert _cb(client, signature="wrong").status_code == 401
    body = {"transaction_ref": "NOPE-123", "provider_ref": "PR-1", "status": "SUCCESS", "amount": "100"}
    good = callback_signature("whsec_test", body)
    assert _cb(client, signature=good).status_code == 404                            # authenticated -> payment lookup (unknown ref)
    assert _cb(client, signature=good, amount="999").status_code == 401              # amount tampered after signing
    assert _cb(client, signature=good, status="FAILED").status_code == 401           # status tampered after signing
    assert _cb(client, signature="whsec_test").status_code == 404                    # legacy static secret still accepted
    r = client.post(f"{API}/finance/payments/callback/sandbox", json={**body}, headers={"X-Sandbox-Signature": good})
    assert r.status_code == 404                                                      # header form works too


def test_signed_replay_is_idempotent_and_never_double_applies(client, auth, monkeypatch):
    from test_finance import _assign
    from conftest import GULSHAN
    from app.services import finance_service as fs
    from app.core import database as dbm
    hm = auth(GULSHAN)
    fee = _assign(client, hm, player_id=1, amount=1000)
    ref = "EP-R6-" + uuid.uuid4().hex[:10].upper()
    dbm.execute_write("INSERT INTO payments (player_fee_id, player_id, amount, payment_method, payment_status, transaction_ref) "
                      "VALUES (%s, 1, 600, 'EASYPAISA', 'PENDING', %s)", (fee, ref))
    monkeypatch.setattr(fs.settings, "SANDBOX_CALLBACK_SECRET", "whsec_test", raising=False)
    body = {"transaction_ref": ref, "provider_ref": "PR-REPLAY-" + ref[-6:], "status": "SUCCESS", "amount": "600"}
    sig = callback_signature("whsec_test", body)
    first = client.post(f"{API}/finance/payments/callback/sandbox", json={**body, "signature": sig})
    assert first.status_code == 200 and first.json().get("payment_status") == "PAID"
    for _ in range(3):
        again = client.post(f"{API}/finance/payments/callback/sandbox", json={**body, "signature": sig})
        assert again.status_code == 200 and again.json()["message"] == "Already processed"
    assert dbm.execute_query("SELECT amount_paid FROM player_fees WHERE player_fee_id=%s", (fee,), fetch_one=True)["amount_paid"] == 600
