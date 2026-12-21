"""
Round-5 hardening tests: online-payment concurrency + expiry + UNIQUE provider_ref, run.py config, /docs toggle,
rate limiting, demo-password guard + rotate/create_owner, optional HttpOnly refresh cookie.
"""
import asyncio
import concurrent.futures as cf
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

from conftest import GULSHAN, ACCOUNTANT, OWNER, COACH, PASSWORD
from test_finance import _assign

API = "/api/v1"
BACKEND = Path(__file__).resolve().parent.parent


def _db():
    from app.core import database
    return database


def _online(client, h, fee_id, amount, player_id=1, method="EASYPAISA"):
    return client.post(f"{API}/finance/payments/online", headers=h, json={
        "player_id": player_id, "player_fee_id": fee_id, "amount": amount,
        "payment_method": method, "customer_mobile": "03001234567"})


def _insert_pending_online(fee_id, amount, player_id=1):
    """Bypass the API (and its reservation check) to simulate payments created before the fix / by another route."""
    ref = "EP-R5-" + uuid.uuid4().hex[:12].upper()
    pid = _db().execute_write(
        "INSERT INTO payments (player_fee_id, player_id, amount, payment_method, payment_status, transaction_ref) "
        "VALUES (%s, %s, %s, 'EASYPAISA', 'PENDING', %s)", (fee_id, player_id, amount, ref), return_lastrowid=True)
    return pid, ref


def _callback(client, ref, amount, provider_ref=None, status="SUCCESS"):
    from conftest import signed_callback
    return client.post(f"{API}/finance/payments/callback/sandbox", json=signed_callback({
        "transaction_ref": ref, "provider_ref": provider_ref or "PR-" + uuid.uuid4().hex[:10],
        "status": status, "amount": amount}))


def _fee(client, h, fee_id):
    return client.get(f"{API}/finance/player-fees/{fee_id}", headers=h).json()


# ------------------------------------------------------------------ online payment race
def test_parallel_online_initiations_cannot_reserve_more_than_the_balance(client, auth):
    hm = auth(GULSHAN)
    for _ in range(2):
        fee_id = _assign(client, hm, player_id=1, amount=1000)
        with cf.ThreadPoolExecutor(4) as ex:
            codes = list(ex.map(lambda _: _online(client, hm, fee_id, 800).status_code, range(4)))
        assert codes.count(201) == 1 and all(c in (201, 422) for c in codes), codes


def test_online_reservation_blocks_second_payment_but_allows_the_remainder(client, auth):
    hm = auth(GULSHAN)
    fee_id = _assign(client, hm, player_id=1, amount=1000)
    assert _online(client, hm, fee_id, 600).status_code == 201
    r = _online(client, hm, fee_id, 600)
    assert r.status_code == 422 and "reserved" in r.text
    assert _online(client, hm, fee_id, 400).status_code == 201          # exactly the free remainder


def test_simultaneous_success_callbacks_cannot_overpay(client, auth):
    hm = auth(GULSHAN)
    for _ in range(2):
        fee_id = _assign(client, hm, player_id=1, amount=1000)
        items = [_insert_pending_online(fee_id, 800) for _ in range(4)]
        with cf.ThreadPoolExecutor(4) as ex:
            res = list(ex.map(lambda it: _callback(client, it[1], "800"), items))
        assert all(r.status_code == 200 for r in res), [r.text for r in res]
        statuses = sorted(r.json()["payment_status"] for r in res)
        assert statuses == ["FAILED", "FAILED", "FAILED", "PAID"], statuses
        fee = _fee(client, hm, fee_id)
        assert float(fee["amount_paid"]) == 800.0
        failed = _db().execute_query("SELECT notes FROM payments WHERE payment_id = %s", (items[0][0],), fetch_one=True)
        assert failed is not None


def test_callback_after_cash_settled_the_fee_is_rejected_not_applied(client, auth):
    hm, ha = auth(GULSHAN), auth(ACCOUNTANT)
    fee_id = _assign(client, hm, player_id=1, amount=1000)
    pid, ref = _insert_pending_online(fee_id, 800)
    cash = client.post(f"{API}/finance/payments/cash", headers=ha,
                       json={"player_id": 1, "player_fee_id": fee_id, "amount": 1000}).json()["payment_id"]
    assert client.post(f"{API}/finance/payments/{cash}/confirm-cash", headers=hm, json={}).status_code == 200
    r = _callback(client, ref, "800")
    assert r.status_code == 200 and r.json()["payment_status"] == "FAILED"
    assert "returned to the payer" in r.json()["message"]
    fee = _fee(client, hm, fee_id)
    assert float(fee["amount_paid"]) == 1000.0 and fee["status"] == "PAID"
    row = _db().execute_query("SELECT payment_status, notes FROM payments WHERE payment_id = %s", (pid,), fetch_one=True)
    assert row["payment_status"] == "FAILED" and "manually" in row["notes"]


def test_normal_online_success_still_applies_once_and_is_idempotent(client, auth):
    hm = auth(GULSHAN)
    fee_id = _assign(client, hm, player_id=1, amount=1000)
    r = _online(client, hm, fee_id, 700)
    assert r.status_code == 201, r.text
    ref = r.json()["checkout"]["transaction_ref"]
    assert _callback(client, ref, "700", "PR-OK-" + uuid.uuid4().hex[:6]).json()["payment_status"] == "PAID"
    assert _callback(client, ref, "700", "PR-OK-OTHER").json()["message"] == "Already processed"
    fee = _fee(client, hm, fee_id)
    assert float(fee["amount_paid"]) == 700.0 and fee["status"] == "PARTIAL"


# ------------------------------------------------------------------ expiry
def test_stale_pending_online_payments_expire_and_release_the_reservation(client, auth):
    from app.services.finance_service import expire_stale_online_payments
    hm = auth(GULSHAN)
    fee_id = _assign(client, hm, player_id=1, amount=1000)
    r = _online(client, hm, fee_id, 900)
    assert r.status_code == 201
    pay_id, ref = r.json()["payment"]["payment_id"], r.json()["checkout"]["transaction_ref"]
    assert _online(client, hm, fee_id, 900).status_code == 422                   # still reserved
    _db().execute_write("UPDATE payments SET created_at = NOW() - INTERVAL 3 HOUR WHERE payment_id = %s", (pay_id,))
    assert expire_stale_online_payments() >= 1
    row = _db().execute_query("SELECT payment_status, notes FROM payments WHERE payment_id = %s", (pay_id,), fetch_one=True)
    assert row["payment_status"] == "CANCELLED" and "Expired" in row["notes"]
    assert _online(client, hm, fee_id, 900).status_code == 201                   # reservation released
    late = _callback(client, ref, "900")
    assert late.status_code == 200 and late.json()["message"] == "Already processed"
    assert float(_fee(client, hm, fee_id)["amount_paid"]) == 0.0


def test_expiry_never_touches_cash_or_fresh_payments(client, auth):
    from app.services.finance_service import expire_stale_online_payments
    hm, ha = auth(GULSHAN), auth(ACCOUNTANT)
    fee_id = _assign(client, hm, player_id=1, amount=1000)
    cash = client.post(f"{API}/finance/payments/cash", headers=ha,
                       json={"player_id": 1, "player_fee_id": fee_id, "amount": 100}).json()["payment_id"]
    fresh = _online(client, hm, fee_id, 100).json()["payment"]["payment_id"]
    _db().execute_write("UPDATE payments SET created_at = NOW() - INTERVAL 3 DAY WHERE payment_id = %s", (cash,))
    expire_stale_online_payments()
    st = lambda i: _db().execute_query("SELECT payment_status s FROM payments WHERE payment_id = %s", (i,), fetch_one=True)["s"]
    assert st(cash) == "PENDING" and st(fresh) == "PENDING"


# ------------------------------------------------------------------ provider_ref UNIQUE
def test_provider_ref_is_unique_in_the_database(client, auth):
    from mysql.connector import errors
    hm = auth(GULSHAN)
    fee_id = _assign(client, hm, player_id=1, amount=1000)
    p1, _ = _insert_pending_online(fee_id, 10)
    p2, _ = _insert_pending_online(fee_id, 10)
    shared = "PR-UNIQ-" + uuid.uuid4().hex[:8]
    _db().execute_write("UPDATE payments SET provider_ref = %s WHERE payment_id = %s", (shared, p1))
    with pytest.raises(errors.IntegrityError):
        _db().execute_write("UPDATE payments SET provider_ref = %s WHERE payment_id = %s", (shared, p2))
    # many NULLs (cash payments) are still fine
    n = _db().execute_query("SELECT COUNT(*) n FROM payments WHERE provider_ref IS NULL", fetch_one=True)["n"]
    assert n > 1


def test_duplicate_provider_ref_via_callback_is_409(client, auth):
    hm = auth(GULSHAN)
    fee_id = _assign(client, hm, player_id=1, amount=1000)
    _, ref1 = _insert_pending_online(fee_id, 10)
    _, ref2 = _insert_pending_online(fee_id, 10)
    shared = "PR-DUP-" + uuid.uuid4().hex[:8]
    assert _callback(client, ref1, "10", shared).status_code == 200
    assert _callback(client, ref2, "10", shared).status_code == 409


def test_startup_guard_adds_missing_unique_index_and_is_idempotent():
    db = _db()
    db.execute_write("ALTER TABLE payments DROP INDEX provider_ref")
    q = ("SELECT COUNT(*) n FROM information_schema.statistics WHERE table_schema = DATABASE() AND table_name = 'payments' "
         "AND column_name = 'provider_ref' AND non_unique = 0")
    assert db.execute_query(q, fetch_one=True)["n"] == 0
    db.ensure_payment_constraints()
    assert db.execute_query(q, fetch_one=True)["n"] == 1
    db.ensure_payment_constraints()                                             # second run changes nothing
    assert db.execute_query(q, fetch_one=True)["n"] == 1


def test_schema_files_declare_unique_provider_ref():
    root = BACKEND.parent / "database"
    assert "provider_ref        VARCHAR(150) UNIQUE" in (root / "database.sql").read_text(encoding="utf-8")
    snap = root / "cams_shayan_demo_snapshot.sql"
    if snap.exists():
        assert "UNIQUE KEY `provider_ref` (`provider_ref`)" in snap.read_text(encoding="utf-8")


# ------------------------------------------------------------------ run.py
def test_run_py_reads_host_port_and_reload_from_settings(monkeypatch):
    for var in ("DEBUG", "RELOAD", "HOST", "PORT"):
        monkeypatch.delenv(var, raising=False)
    sys.path.insert(0, str(BACKEND))
    import run
    from app.core.config import Settings
    mk = lambda **kw: run.build_uvicorn_kwargs(Settings(_env_file=None, **kw))
    d = mk()                                                           # secure defaults
    assert (d["host"], d["port"], d["reload"]) == ("127.0.0.1", 8000, False)
    dev = mk(DEBUG=True)
    assert dev["reload"] is True and dev["log_level"] == "debug"
    prod = mk(DEBUG=False, HOST="0.0.0.0", PORT=9100)
    assert (prod["host"], prod["port"], prod["reload"]) == ("0.0.0.0", 9100, False)
    assert mk(DEBUG=True, RELOAD=False)["reload"] is False             # explicit flag wins
    assert mk(DEBUG=False, RELOAD=True)["reload"] is True
    assert d["app"] == "app.main:app"


def test_run_py_has_no_hardcoded_reload_or_host():
    src = (BACKEND / "run.py").read_text()
    assert "reload=True" not in src and 'host="0.0.0.0"' not in src


# ------------------------------------------------------------------ /docs toggle
def _docs_status(env_extra):
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("DEBUG", "ENABLE_DOCS")}
    env.update(env_extra)
    code = ("import sys; sys.path.insert(0, r'%s')\n"
            "from fastapi.testclient import TestClient\nfrom app.main import app\nc = TestClient(app)\n"
            "print([c.get(p).status_code for p in ('/docs', '/redoc', '/openapi.json')], c.get('/').json()['docs'])"
            % BACKEND)
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        env_file = Path(td) / ".env"
        env_file.write_text("", encoding="utf-8")
        code_iso = code.replace("from app.main import app", "import os; os.environ.setdefault('ENV_FILE', r'" + str(env_file) + "'); from app.main import app")
        out = subprocess.run([sys.executable, "-I", "-c", code_iso], capture_output=True, text=True, env=env, cwd=td)
    return out.stdout.strip(), out.stderr[-300:]


def test_docs_redoc_openapi_disabled_when_debug_false():
    assert _docs_status({"DEBUG": "false"})[0] == "[404, 404, 404] None"
    assert _docs_status({})[0] == "[404, 404, 404] None"                 # default is also off


def test_docs_enabled_in_debug_or_with_explicit_flag():
    assert _docs_status({"DEBUG": "true"})[0] == "[200, 200, 200] /docs"
    assert _docs_status({"DEBUG": "false", "ENABLE_DOCS": "true"})[0] == "[200, 200, 200] /docs"
    assert _docs_status({"DEBUG": "true", "ENABLE_DOCS": "false"})[0] == "[404, 404, 404] None"


# ------------------------------------------------------------------ rate limiting
@pytest.fixture()
def limited(monkeypatch):
    from app.core.config import get_settings
    from app.core.rate_limit import reset_rate_limits
    cfg = get_settings()
    monkeypatch.setattr(cfg, "RATE_LIMIT_ENABLED", True)
    reset_rate_limits()
    yield cfg
    reset_rate_limits()


def test_login_rate_limit_returns_429_with_retry_after(client, limited, monkeypatch):
    monkeypatch.setattr(limited, "RATE_LIMIT_LOGIN_PER_MIN", 5)
    codes = [client.post(f"{API}/auth/login", json={"email": "nobody@example.com", "password": "Wrong@1234"}).status_code
             for _ in range(7)]
    assert codes[:5] == [401] * 5 and codes[5:] == [429, 429], codes
    r = client.post(f"{API}/auth/login", json={"email": OWNER, "password": PASSWORD})
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_legitimate_users_are_not_blocked_by_default_limits(client, limited):
    assert limited.RATE_LIMIT_LOGIN_PER_MIN >= 10 and limited.RATE_LIMIT_FORGOT_PER_MIN >= 3
    for _ in range(8):                                    # a normal burst of valid logins keeps working
        assert client.post(f"{API}/auth/login", json={"email": COACH, "password": PASSWORD}).status_code == 200
    assert client.get(f"{API}/auth/me", headers={"Authorization": "Bearer x"}).status_code == 401   # non-auth endpoints unaffected


def test_forgot_register_reset_verify_are_limited_independently(client, limited, monkeypatch):
    monkeypatch.setattr(limited, "RATE_LIMIT_FORGOT_PER_MIN", 2)
    monkeypatch.setattr(limited, "RATE_LIMIT_RESET_PER_MIN", 2)
    monkeypatch.setattr(limited, "RATE_LIMIT_REGISTER_PER_MIN", 2)
    monkeypatch.setattr(limited, "RATE_LIMIT_VERIFY_PER_MIN", 2)
    body = {"email": "nobody@example.com"}
    assert [client.post(f"{API}/auth/forgot-password", json=body).status_code for _ in range(3)][-1] == 429
    assert [client.post(f"{API}/auth/reset-password", json={"token": "x" * 20, "new_password": "Abcdef12"}).status_code
            for _ in range(3)][-1] == 429
    reg = {"email": "x@example.com", "password": "Abcdef12", "full_name": "Abc Def", "phone": "03001234567"}
    assert [client.post(f"{API}/auth/register", json=reg).status_code for _ in range(3)][-1] == 429
    assert [client.post(f"{API}/auth/verify-email", json={"email": "x@example.com", "code": "123456"}).status_code
            for _ in range(3)][-1] == 429
    # the login bucket is untouched by the others
    assert client.post(f"{API}/auth/login", json={"email": COACH, "password": PASSWORD}).status_code == 200


def test_x_forwarded_for_is_ignored_unless_proxy_is_trusted(client, limited, monkeypatch):
    monkeypatch.setattr(limited, "RATE_LIMIT_LOGIN_PER_MIN", 2)
    bad = {"email": "nobody@example.com", "password": "Wrong@1234"}
    codes = [client.post(f"{API}/auth/login", json=bad, headers={"X-Forwarded-For": f"9.9.9.{i}"}).status_code for i in range(4)]
    assert codes[-1] == 429                                              # spoofed header does not dodge the limit
    from app.core.rate_limit import reset_rate_limits
    reset_rate_limits()
    monkeypatch.setattr(limited, "TRUST_PROXY_HEADERS", True)
    codes = [client.post(f"{API}/auth/login", json=bad, headers={"X-Forwarded-For": f"9.9.9.{i}"}).status_code for i in range(4)]
    assert 429 not in codes                                              # each real client IP has its own bucket


def test_rate_limit_window_expires_and_memory_is_bounded():
    from app.core import rate_limit as rl
    from fastapi import HTTPException
    rl.reset_rate_limits()
    rl.check_rate_limit("t", "1.1.1.1", 2, window=1)
    rl.check_rate_limit("t", "1.1.1.1", 2, window=1)
    with pytest.raises(HTTPException):
        rl.check_rate_limit("t", "1.1.1.1", 2, window=1)
    import time; time.sleep(1.1)
    rl.check_rate_limit("t", "1.1.1.1", 2, window=1)                     # window passed -> allowed again
    for i in range(rl._MAX_KEYS + 50):
        rl._HITS[("x", str(i))].append(0.0)
    rl.check_rate_limit("t", "2.2.2.2", 2)
    assert len(rl._HITS) <= rl._MAX_KEYS + 1
    rl.reset_rate_limits()


# ------------------------------------------------------------------ demo-credential guard + scripts
@pytest.fixture()
def restore_users():
    db = _db()
    rows = db.execute_query("SELECT user_id, password_hash, is_active FROM users")
    yield
    for r in rows:
        db.execute_write("UPDATE users SET password_hash = %s, is_active = %s WHERE user_id = %s",
                         (r["password_hash"], r["is_active"], r["user_id"]))
    db.execute_write("DELETE FROM users WHERE email LIKE 'owner.r5.%'")


def _start(settings_overrides):
    """Enter the app lifespan with patched settings (as a server start would)."""
    from app import main
    async def go():
        async with main.lifespan(main.app):
            pass
    old = {k: getattr(main.settings, k) for k in settings_overrides}
    env_old = {k: os.environ.get(k) for k in ("MYSQL_PASSWORD", "JWT_SECRET_KEY")}
    try:
        for k, v in settings_overrides.items():
            setattr(main.settings, k, v)
        # a real server start has its secrets in .env or the environment (no .env -> "fail fast" check, see test_round9)
        os.environ.setdefault("MYSQL_PASSWORD", main.settings.MYSQL_PASSWORD or "x")
        os.environ.setdefault("JWT_SECRET_KEY", STRONG)
        asyncio.run(go())
    finally:
        for k, v in old.items():
            setattr(main.settings, k, v)
        for k, v in env_old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


STRONG = "a3f9c1e07b5d42e8961c0fb7d2e45a38c9d17e6b04f2a85d3c7e19b6f08d4a21"


def test_server_refuses_to_start_in_production_with_demo_passwords(restore_users):
    from app.core.demo_accounts import DemoCredentialsError, demo_credentials_in_use
    assert OWNER in demo_credentials_in_use()
    with pytest.raises(DemoCredentialsError) as e:
        _start({"DEBUG": False, "TESTING": False, "JWT_SECRET_KEY": STRONG})
    assert "rotate_demo_passwords" in str(e.value)
    _start({"DEBUG": False, "TESTING": False, "JWT_SECRET_KEY": STRONG, "ALLOW_DEMO_CREDENTIALS": True})   # explicit opt-in works
    _start({"DEBUG": True})                                                              # dev is never blocked


def test_rotate_demo_passwords_disables_the_public_password(client, restore_users):
    from app.core.demo_accounts import rotate_demo_passwords, demo_credentials_in_use
    out = rotate_demo_passwords()
    assert OWNER in out and len(out) >= 14 and out[OWNER] != PASSWORD and len(out[OWNER]) >= 20
    assert len(set(out.values())) == len(out)                                # unique per account
    assert demo_credentials_in_use() == []
    assert client.post(f"{API}/auth/login", json={"email": OWNER, "password": PASSWORD}).status_code == 401
    assert client.post(f"{API}/auth/login", json={"email": OWNER, "password": out[OWNER]}).status_code == 200
    _start({"DEBUG": False, "TESTING": False, "JWT_SECRET_KEY": STRONG})                       # production start is now allowed


def test_rotate_with_deactivate_disables_demo_accounts(client, restore_users):
    from app.core.demo_accounts import rotate_demo_passwords
    out = rotate_demo_passwords(deactivate=True)
    assert OWNER in out and all(v is None for v in out.values())
    assert client.post(f"{API}/auth/login", json={"email": OWNER, "password": PASSWORD}).status_code in (401, 403)


def test_create_owner_validates_and_creates_a_working_login(client, restore_users, unique_email):
    from app.core.demo_accounts import create_owner
    email = "owner.r5." + uuid.uuid4().hex[:8] + "@example.com"
    for bad_pw in ("short1", "nodigitsatall", "Password@123"):
        with pytest.raises(ValueError):
            create_owner(email, "New Owner", "03001234567", bad_pw)
    with pytest.raises(ValueError):
        create_owner("not-an-email", "New Owner", "", "Str0ngPassw0rd")
    uid = create_owner(email, "New Owner", "03001234567", "Str0ngPassw0rd")
    assert uid
    with pytest.raises(ValueError):                                          # duplicate
        create_owner(email, "New Owner", "03001234567", "Str0ngPassw0rd")
    r = client.post(f"{API}/auth/login", json={"email": email, "password": "Str0ngPassw0rd"})
    assert r.status_code == 200 and r.json()["user"]["role"] == "OWNER"


def test_scripts_exist_and_compile():
    for name in ("rotate_demo_passwords.py", "create_owner.py"):
        p = BACKEND / "scripts" / name
        assert p.exists()
        compile(p.read_text(), str(p), "exec")


# ------------------------------------------------------------------ optional HttpOnly refresh cookie
@pytest.fixture()
def cookies_on(monkeypatch, client):
    from app.core.config import get_settings
    cfg = get_settings()
    monkeypatch.setattr(cfg, "AUTH_COOKIES", True)
    client.cookies.clear()
    yield cfg
    client.cookies.clear()


def test_cookie_mode_sets_httponly_cookie_and_body_still_works(client, cookies_on):
    r = client.post(f"{API}/auth/login", json={"email": COACH, "password": PASSWORD})
    assert r.status_code == 200 and r.json()["refresh_token"]                # JSON body unchanged
    sc = r.headers["set-cookie"].lower()
    assert "cams_refresh_token=" in sc and "cams_access_token=" in sc and "httponly" in sc and "samesite=lax" in sc and "path=/api/v1/auth" in sc
    assert "secure" not in sc                                                # DEBUG=true in tests; Secure follows DEBUG=false


def test_cookie_secure_flag_in_production_mode(cookies_on, monkeypatch):
    monkeypatch.setattr(cookies_on, "DEBUG", False)
    assert cookies_on.cookie_secure is True
    monkeypatch.setattr(cookies_on, "COOKIE_SECURE", False)
    assert cookies_on.cookie_secure is False


def test_refresh_and_logout_work_from_the_cookie_alone(client, cookies_on):
    login = client.post(f"{API}/auth/login", json={"email": COACH, "password": PASSWORD})
    old_refresh = login.json()["refresh_token"]
    r = client.post(f"{API}/auth/refresh", headers={"X-Requested-With": "CAMS"})   # no body: cookie is used
    assert r.status_code == 200 and r.json()["access_token"]
    assert r.json()["refresh_token"] != old_refresh                          # rotated, new cookie issued
    out = client.post(f"{API}/auth/logout", headers={"X-Requested-With": "CAMS"})
    assert out.status_code == 200
    client.cookies.clear()
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": r.json()["refresh_token"]}).status_code == 401  # revoked


def test_without_cookie_mode_nothing_changes(client, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "AUTH_COOKIES", False)
    client.cookies.clear()
    r = client.post(f"{API}/auth/login", json={"email": COACH, "password": PASSWORD})
    assert "set-cookie" not in r.headers
    assert client.post(f"{API}/auth/refresh").status_code == 422             # body (or cookie mode) required
    ok = client.post(f"{API}/auth/refresh", json={"refresh_token": r.json()["refresh_token"]})
    assert ok.status_code == 200
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": "nonsense"}).status_code == 401
