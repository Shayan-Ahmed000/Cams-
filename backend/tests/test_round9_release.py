"""Release hardening: CORS_ORIGINS parsing, single-use OTP, TESTING flag wiring."""
import concurrent.futures as cf

import pytest

API = "/api/v1"


# ------------------------------------------------------------------------- CORS_ORIGINS parser
@pytest.mark.parametrize("raw,expected", [
    ("http://localhost:5174", ["http://localhost:5174"]),                                    # single URL
    ("http://localhost:5173,http://127.0.0.1:5173", ["http://localhost:5173", "http://127.0.0.1:5173"]),
    ("  http://a.example.com , http://b.example.com  ", ["http://a.example.com", "http://b.example.com"]),
    ('["http://localhost:5173","http://127.0.0.1:5173"]', ["http://localhost:5173", "http://127.0.0.1:5173"]),
    ("[http://a.example.com,http://b.example.com]", ["http://a.example.com", "http://b.example.com"]),
    ("https://app.example.com/", ["https://app.example.com"]),                               # trailing slash dropped
    ("http://a.example.com,,http://a.example.com,", ["http://a.example.com"]),              # empties + duplicates
    ('"http://quoted.example.com"', ["http://quoted.example.com"]),
    ("", []),
    (None, []),
    (["http://x.example.com/", " http://y.example.com "], ["http://x.example.com", "http://y.example.com"]),
])
def test_parse_origins_accepts_url_csv_and_json(raw, expected):
    from app.core.config import parse_origins
    assert parse_origins(raw) == expected


def test_parse_origins_rejects_non_list_types():
    from app.core.config import parse_origins
    with pytest.raises(ValueError):
        parse_origins(123)


@pytest.mark.parametrize("raw,expected", [
    ("http://localhost:5174", ["http://localhost:5174"]),
    ("http://localhost:5173,http://localhost:5174", ["http://localhost:5173", "http://localhost:5174"]),
    ('["http://localhost:5173"]', ["http://localhost:5173"]),
])
def test_settings_load_cors_origins_from_the_environment_without_crashing(monkeypatch, raw, expected):
    from app.core.config import Settings
    monkeypatch.setenv("CORS_ORIGINS", raw)
    assert Settings(_env_file=None).CORS_ORIGINS == expected


def test_settings_load_cors_origins_from_a_dotenv_file(tmp_path, monkeypatch):
    from app.core.config import Settings
    monkeypatch.delenv("CORS_ORIGINS", raising=False)
    env = tmp_path / ".env"
    env.write_text("CORS_ORIGINS=http://localhost:5174\n", encoding="utf-8")
    assert Settings(_env_file=str(env)).CORS_ORIGINS == ["http://localhost:5174"]


def test_default_cors_origins_include_the_5174_dev_port():
    from app.core.config import Settings
    s = Settings(_env_file=None)
    assert "http://localhost:5174" in s.CORS_ORIGINS and "http://127.0.0.1:5174" in s.CORS_ORIGINS


# ------------------------------------------------------------------------- TESTING flag
def test_testing_flag_is_wired_by_the_test_setup():
    from app.core.config import get_settings
    assert get_settings().TESTING is True


def test_production_refuses_to_start_with_testing_enabled():
    from app.core import startup_checks as sc
    from test_round7_db import cfg as mk
    assert not [p for p in sc.production_problems(mk()) if "TESTING" in p]
    assert [p for p in sc.production_problems(mk(TESTING=True)) if "TESTING" in p]


# ------------------------------------------------------------------------- OTP single use
def _register(client, email):
    r = client.post(f"{API}/auth/register", json={"email": email, "password": "Abcdef12",
                                                  "full_name": "Otp Tester", "phone": "03001234567"})
    assert r.status_code in (200, 201), r.text
    return r.json()["dev_preview"]["verification_code"]


def _verified(email):
    from app.core.database import execute_query
    return bool(execute_query("SELECT is_email_verified v FROM users WHERE email=%s", (email,), fetch_one=True)["v"])


def test_otp_is_marked_used_after_the_first_successful_verification(client, unique_email):
    from app.core.database import execute_query
    email = unique_email("otp-once")
    code = _register(client, email)
    assert client.post(f"{API}/auth/verify-email", json={"email": email, "code": code}).status_code == 200
    rows = execute_query("SELECT v.is_used FROM email_verification_codes v JOIN users u ON u.user_id=v.user_id "
                         "WHERE u.email=%s", (email,))
    assert rows and all(r["is_used"] for r in rows)


def test_a_spent_otp_cannot_verify_again_even_when_a_racing_request_read_it_as_unused(client, unique_email, monkeypatch):
    """Compare-and-set guard: simulate request B having SELECTed the code before request A consumed it."""
    from app.services import auth_service as svc
    email = unique_email("otp-race")
    code = _register(client, email)
    assert client.post(f"{API}/auth/verify-email", json={"email": email, "code": code}).status_code == 200
    from app.core.database import execute_write
    execute_write("UPDATE users SET is_email_verified = FALSE WHERE email = %s", (email,))   # state B believed it saw

    real = svc.execute_query

    def stale(*a, **k):
        row = real(*a, **k)
        if isinstance(row, dict) and "verification_id" in row:
            row = {**row, "is_used": 0, "is_email_verified": 0}     # B's stale view: code still unused
        return row

    monkeypatch.setattr(svc, "execute_query", stale)
    r = client.post(f"{API}/auth/verify-email", json={"email": email, "code": code})
    assert r.status_code == 400 and "already been used" in r.json()["detail"]
    assert not _verified(email)                                     # the spent code did NOT verify the account


def test_parallel_requests_with_the_same_otp_verify_at_most_once(client, unique_email):
    email = unique_email("otp-par")
    code = _register(client, email)

    def hit():
        return client.post(f"{API}/auth/verify-email", json={"email": email, "code": code})

    with cf.ThreadPoolExecutor(6) as ex:
        results = [f.result() for f in [ex.submit(hit) for _ in range(6)]]
    assert all(r.status_code in (200, 400) for r in results), [r.status_code for r in results]
    assert sum(1 for r in results if r.status_code == 200 and "verified successfully" in r.json()["message"]) == 1
    assert _verified(email)


def test_a_new_code_invalidates_the_previous_one(client, unique_email):
    email = unique_email("otp-resend")
    old = _register(client, email)
    new = client.post(f"{API}/auth/resend-verification", json={"email": email}).json()["dev_preview"]["verification_code"]
    if old != new:
        r = client.post(f"{API}/auth/verify-email", json={"email": email, "code": old})
        assert r.status_code == 400
        assert not _verified(email)
    assert client.post(f"{API}/auth/verify-email", json={"email": email, "code": new}).status_code == 200


# ------------------------------------------------------------------------- payment callbacks / demo simulate button
def _pending_online(client, auth):
    from conftest import GULSHAN
    r = client.post(f"{API}/finance/payments/online", headers=auth(GULSHAN), json={
        "player_id": 1, "amount": 1500, "payment_method": "EASYPAISA", "customer_mobile": "03001234567"})
    assert r.status_code == 201, r.text
    return r.json()["checkout"]["transaction_ref"]


def _status(ref):
    from app.core.database import execute_query
    return execute_query("SELECT payment_status s FROM payments WHERE transaction_ref=%s", (ref,), fetch_one=True)["s"]


def test_public_webhook_stays_closed_without_a_secret_even_in_dev(client, auth, monkeypatch):
    from app.services import finance_service as fs
    ref = _pending_online(client, auth)
    monkeypatch.setattr(fs.settings, "SANDBOX_CALLBACK_SECRET", "", raising=False)
    monkeypatch.delenv("SANDBOX_CALLBACK_SECRET", raising=False)
    assert fs.settings.DEBUG is True
    r = client.post(f"{API}/finance/payments/callback/sandbox",
                    json={"transaction_ref": ref, "provider_ref": "PR-X", "status": "SUCCESS", "amount": "1500"})
    assert r.status_code == 403
    assert _status(ref) == "PENDING"


def test_simulate_button_settles_my_pending_payment_in_dev_without_any_secret(client, auth, monkeypatch):
    from conftest import PLAYER
    from app.services import finance_service as fs
    ref = _pending_online(client, auth)
    monkeypatch.setattr(fs.settings, "SANDBOX_CALLBACK_SECRET", "", raising=False)
    monkeypatch.delenv("SANDBOX_CALLBACK_SECRET", raising=False)
    r = client.post(f"{API}/finance/payments/simulate-sandbox", headers=auth(PLAYER), json={"transaction_ref": ref})
    assert r.status_code == 200, r.text
    assert r.json()["payment_status"] == "PAID" and _status(ref) == "PAID"
    again = client.post(f"{API}/finance/payments/simulate-sandbox", headers=auth(PLAYER), json={"transaction_ref": ref})
    assert again.status_code == 200 and again.json()["message"] == "Already processed"


def test_simulate_button_does_not_exist_outside_debug(client, auth, monkeypatch):
    from conftest import GULSHAN
    from app.services import finance_service as fs
    ref = _pending_online(client, auth)
    monkeypatch.setattr(fs.settings, "DEBUG", False)
    r = client.post(f"{API}/finance/payments/simulate-sandbox", headers=auth(GULSHAN), json={"transaction_ref": ref})
    assert r.status_code == 404
    assert _status(ref) == "PENDING"


def test_simulate_button_respects_access_rules_and_needs_a_login(client, auth):
    from conftest import COACH, DHA
    ref = _pending_online(client, auth)
    assert client.post(f"{API}/finance/payments/simulate-sandbox", json={"transaction_ref": ref}).status_code == 401
    assert client.post(f"{API}/finance/payments/simulate-sandbox", headers=auth(COACH),
                       json={"transaction_ref": ref}).status_code == 403
    assert client.post(f"{API}/finance/payments/simulate-sandbox", headers=auth(DHA),
                       json={"transaction_ref": ref}).status_code in (403, 404)       # other branch's manager
    assert client.post(f"{API}/finance/payments/simulate-sandbox", headers=auth(DHA),
                       json={"transaction_ref": "NOPE-0000"}).status_code == 404
    assert _status(ref) == "PENDING"
