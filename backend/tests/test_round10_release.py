"""Release round 2: Asia/Karachi time zone, login anti-enumeration, public-form rate limit, OTP replay, missing .env."""
import concurrent.futures as cf
import os
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from conftest import GULSHAN

API = "/api/v1"
BACKEND = Path(__file__).resolve().parent.parent


# =========================================================================== 1. time zone (Asia/Karachi, +05:00)
def test_default_timezone_is_karachi_plus_five():
    from app.core.config import Settings
    from app.core.tz import mysql_offset, now_local, resolve_timezone
    assert Settings(_env_file=None).APP_TIMEZONE == "Asia/Karachi"
    assert mysql_offset() == "+05:00"
    assert now_local().utcoffset() == timedelta(hours=5)
    assert resolve_timezone("+05:30").utcoffset(None) == timedelta(hours=5, minutes=30)
    assert resolve_timezone("-04:00").utcoffset(None) == timedelta(hours=-4)


def test_invalid_timezone_is_rejected_at_startup(monkeypatch):
    from app.core.config import Settings
    monkeypatch.setenv("APP_TIMEZONE", "Mars/Olympus_Mons")
    with pytest.raises(Exception) as e:
        Settings(_env_file=None)
    assert "APP_TIMEZONE" in str(e.value) or "time zone" in str(e.value)


def test_other_zones_give_their_own_mysql_offset(monkeypatch):
    from app.core import tz
    monkeypatch.setenv("APP_TIMEZONE", "Asia/Dubai")
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "APP_TIMEZONE", "Asia/Dubai")
    assert tz.mysql_offset() == "+04:00"


def test_localize_labels_naive_values_and_converts_aware_ones():
    from datetime import timezone
    from app.core.tz import localize
    naive = datetime(2026, 12, 20, 9, 30)
    assert localize(naive).isoformat() == "2026-12-20T09:30:00+05:00"                       # label only, no shift
    assert localize(datetime(2026, 12, 20, 4, 30, tzinfo=timezone.utc)).isoformat() == "2026-12-20T09:30:00+05:00"


def test_every_pooled_connection_runs_in_the_app_timezone():
    from app.core.database import execute_query
    for _ in range(25):            # > pool size: also covers connections that were reset when returned to the pool
        row = execute_query("SELECT @@session.time_zone tz, TIMESTAMPDIFF(MINUTE, UTC_TIMESTAMP(), NOW()) off", fetch_one=True)
        assert row["tz"] == "+05:00" and row["off"] == 300           # NOW() is exactly UTC+5, whatever the MySQL server's own zone


def test_mysql_now_and_curdate_match_python_karachi_time():
    from app.core.database import execute_query
    from app.core.tz import now_local_naive, today_local
    row = execute_query("SELECT NOW() n, CURDATE() d", fetch_one=True)
    assert row["n"].tzinfo is not None and row["n"].utcoffset() == timedelta(hours=5)
    assert abs(row["n"].replace(tzinfo=None) - now_local_naive()) < timedelta(seconds=120)
    assert row["d"] == today_local() or abs((row["d"] - today_local()).days) <= 1      # only differs across midnight


def test_existing_records_are_not_shifted(client):
    """TIMESTAMP columns keep their instant; DATETIME columns keep their stored wall-clock - only the label is new."""
    from app.core.database import execute_query
    rows = execute_query("SELECT application_date a, UNIX_TIMESTAMP(application_date) u FROM trial_applications LIMIT 20")
    assert rows
    for r in rows:
        assert r["a"].utcoffset() == timedelta(hours=5) and int(r["a"].timestamp()) == int(r["u"])
    paid = execute_query("SELECT paid_at, CAST(paid_at AS CHAR) lit FROM payments WHERE paid_at IS NOT NULL LIMIT 20")
    for r in paid:
        assert r["paid_at"].replace(tzinfo=None).strftime("%Y-%m-%d %H:%M:%S") == str(r["lit"])[:19]


def test_naive_datetimes_in_json_carry_the_offset():
    from fastapi.encoders import jsonable_encoder
    from app import main
    assert main._install_datetime_encoder is not None            # imported => encoder installed
    assert jsonable_encoder({"t": datetime(2026, 12, 20, 9, 30, 15)})["t"] == "2026-12-20T09:30:15+05:00"


def _pending_online(client, auth):
    r = client.post(f"{API}/finance/payments/online", headers=auth(GULSHAN), json={
        "player_id": 1, "amount": 1500, "payment_method": "EASYPAISA", "customer_mobile": "03001234567"})
    assert r.status_code == 201, r.text
    return r.json()["checkout"]["transaction_ref"]


def test_paid_at_and_receipt_times_are_karachi_with_explicit_offset(client, auth):
    from app.core.database import execute_query
    from app.core.tz import now_local
    ref = _pending_online(client, auth)
    r = client.post(f"{API}/finance/payments/simulate-sandbox", headers=auth(GULSHAN), json={"transaction_ref": ref})
    assert r.status_code == 200, r.text
    pid = execute_query("SELECT payment_id FROM payments WHERE transaction_ref=%s", (ref,), fetch_one=True)["payment_id"]
    rc = client.get(f"{API}/finance/payments/{pid}/receipt", headers=auth(GULSHAN))
    assert rc.status_code == 200, rc.text
    for key in ("paid_at", "issued_at"):
        value = rc.json()[key]
        assert value.endswith("+05:00"), (key, value)
        assert abs(datetime.fromisoformat(value) - now_local()) < timedelta(seconds=120), (key, value)
    detail = client.get(f"{API}/finance/payments/{pid}", headers=auth(GULSHAN)).json()
    assert str(detail["paid_at"]).endswith("+05:00") and str(detail["created_at"]).endswith("+05:00")


def test_overdue_uses_the_karachi_calendar_day(client, auth):
    """A fee due yesterday (Karachi calendar) turns OVERDUE; one due today does not."""
    from datetime import timedelta as td
    from app.core.database import execute_query, execute_write
    from app.core.tz import today_local
    fs_id = execute_query("SELECT fee_structure_id i FROM fee_structures LIMIT 1", fetch_one=True)["i"]
    ids = []
    for due in (today_local() - td(days=1), today_local()):
        ids.append(execute_write(
            "INSERT INTO player_fees (player_id, fee_structure_id, due_date, amount_due, status) VALUES (1, %s, %s, 500, 'PENDING')",
            (fs_id, due), return_lastrowid=True))
    try:
        r = client.get(f"{API}/finance/player-fees", headers=auth(GULSHAN), params={"player_id": 1})
        assert r.status_code == 200, r.text
        status = {row["player_fee_id"]: row["status"] for row in r.json()}
        assert status[ids[0]] == "OVERDUE" and status[ids[1]] == "PENDING", status
    finally:
        execute_write("DELETE FROM player_fees WHERE player_fee_id IN (%s, %s)", tuple(ids))


# =========================================================================== 2. login anti-enumeration
def _register(client, email, password="Abcdef12"):
    r = client.post(f"{API}/auth/register", json={"email": email, "password": password,
                                                  "full_name": "Enum Tester", "phone": "03001234567"})
    assert r.status_code in (200, 201), r.text
    return r.json()["dev_preview"]["verification_code"]


def _verified_user(client, unique_email, tag):
    email = unique_email(tag)
    code = _register(client, email)
    assert client.post(f"{API}/auth/verify-email", json={"email": email, "code": code}).status_code == 200
    return email


def _login(client, email, password):
    client.cookies.clear()
    return client.post(f"{API}/auth/login", json={"email": email, "password": password})


UNIFORM = {"detail": "Invalid email or password"}


def test_unknown_email_and_wrong_password_look_identical(client, unique_email):
    email = _verified_user(client, unique_email, "enum1")
    unknown = _login(client, unique_email("ghost"), "Abcdef12")
    wrong = _login(client, email, "Wrong-pass9")
    assert unknown.status_code == wrong.status_code == 401
    assert unknown.json() == wrong.json() == UNIFORM
    assert "set-cookie" not in unknown.headers and "set-cookie" not in wrong.headers


def test_unverified_account_hint_needs_the_correct_password(client, unique_email):
    email = unique_email("enum-unv")
    _register(client, email)
    bad = _login(client, email, "Wrong-pass9")
    assert bad.status_code == 401 and bad.json() == UNIFORM
    good = _login(client, email, "Abcdef12")
    assert good.status_code == 403 and "verify your email" in good.json()["detail"].lower()


def test_deactivated_account_hint_needs_the_correct_password(client, unique_email):
    from app.core.database import execute_write
    email = _verified_user(client, unique_email, "enum-off")
    try:
        execute_write("UPDATE users SET is_active = FALSE WHERE email = %s", (email,))
        bad = _login(client, email, "Wrong-pass9")
        assert bad.status_code == 401 and bad.json() == UNIFORM
        good = _login(client, email, "Abcdef12")
        assert good.status_code == 403 and "deactivated" in good.json()["detail"].lower()
    finally:
        execute_write("UPDATE users SET is_active = TRUE WHERE email = %s", (email,))


def test_lock_hint_needs_the_correct_password_and_a_locked_account_never_logs_in(client, unique_email):
    from app.core.config import get_settings
    email = _verified_user(client, unique_email, "enum-lock")
    for _ in range(get_settings().MAX_FAILED_LOGINS):
        assert _login(client, email, "Wrong-pass9").status_code == 401
    still_wrong = _login(client, email, "Wrong-pass9")
    assert still_wrong.status_code == 401 and still_wrong.json() == UNIFORM        # no "locked" hint without the password
    right = _login(client, email, "Abcdef12")
    assert right.status_code == 403 and "temporarily locked" in right.json()["detail"].lower()
    assert "access_token" not in right.json() and "set-cookie" not in right.headers  # lock holds even for the right password


def test_google_only_account_gets_the_uniform_401(client, unique_email):
    from app.core.database import execute_query, execute_write
    email = _verified_user(client, unique_email, "enum-goog")
    orig = execute_query("SELECT password_hash FROM users WHERE email = %s", (email,), fetch_one=True)
    try:
        execute_write("UPDATE users SET password_hash = NULL WHERE email = %s", (email,))
        r = _login(client, email, "Abcdef12")
        assert r.status_code == 401 and r.json() == UNIFORM
    finally:
        if orig and orig.get("password_hash"):
            execute_write("UPDATE users SET password_hash = %s WHERE email = %s", (orig["password_hash"], email))


def test_failed_logins_still_count_towards_the_lockout(client, unique_email):
    from app.core.database import execute_query
    email = _verified_user(client, unique_email, "enum-count")
    _login(client, email, "Wrong-pass9")
    _login(client, email, "Wrong-pass9")
    n = execute_query("SELECT failed_login_count n FROM users WHERE email=%s", (email,), fetch_one=True)["n"]
    assert n == 2
    assert _login(client, email, "Abcdef12").status_code == 200                      # success resets the counter
    assert execute_query("SELECT failed_login_count n FROM users WHERE email=%s", (email,), fetch_one=True)["n"] == 0


def test_unknown_email_still_does_a_password_hash_check(client, monkeypatch, unique_email):
    """Timing equaliser: a missing account must cost one bcrypt verification, like a wrong password."""
    from app.services import auth_service as svc
    calls = []
    real = svc.verify_password
    monkeypatch.setattr(svc, "verify_password", lambda p, h: calls.append(h) or real(p, h))
    assert _login(client, unique_email("nobody"), "Abcdef12").status_code == 401
    assert len(calls) == 1


# =========================================================================== 3. public trial form: rate limit + dedupe
def _alpha(i):
    """Letters-only unique token (the API rejects digits in names): 0 -> 'Aa', 27 -> 'Bb' ..."""
    out = ""
    for _ in range(3):
        out += chr(97 + i % 26)
        i //= 26
    return out.capitalize()


def _trial(i, **over):
    body = {"full_name": f"Spam Kid{_alpha(i)}", "date_of_birth": "2012-05-01", "preferred_role": "BATSMAN",
            "branch_id": 1, "phone": f"03{(5550000 + i):09d}", "parent_name": "Ali Khan", "parent_phone": "03001234567",
            "guardian_phone": "03001234567"}
    body.update(over)
    return body


@pytest.fixture
def limited_trials(monkeypatch):
    from app.core import rate_limit as rl
    from app.core.config import get_settings
    cfg = get_settings()
    monkeypatch.setattr(cfg, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(cfg, "RATE_LIMIT_TRIAL_PER_MIN", 5)
    rl.reset_rate_limits()
    yield
    rl.reset_rate_limits()


def test_25_rapid_trial_submissions_are_throttled_with_429(client, limited_trials):
    codes = [client.post(f"{API}/trials/apply", json=_trial(i)).status_code for i in range(25)]
    assert codes[:5] == [201] * 5, codes
    assert codes[5:] == [429] * 20, codes
    r = client.post(f"{API}/trials/apply", json=_trial(99))
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_trial_limit_is_configurable_and_zero_disables_it(client, limited_trials, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "RATE_LIMIT_TRIAL_PER_MIN", 0)
    assert [client.post(f"{API}/trials/apply", json=_trial(200 + i)).status_code for i in range(8)] == [201] * 8


def test_trial_limit_does_not_touch_other_public_buckets(client, limited_trials):
    for i in range(6):
        client.post(f"{API}/trials/apply", json=_trial(300 + i))
    r = client.post(f"{API}/auth/login", json={"email": "nobody@example.com", "password": "Wrong-pass9"})
    assert r.status_code == 401                                         # login bucket is separate


def test_same_child_resent_with_another_dob_is_deduplicated_but_siblings_are_not(client):
    first = client.post(f"{API}/trials/apply", json=_trial(400, full_name="Bilal Dedupe"))
    assert first.status_code == 201, first.text
    again = client.post(f"{API}/trials/apply", json=_trial(400, full_name="  bilal DEDUPE ", date_of_birth="2011-02-02"))
    assert again.status_code == 409
    sibling = client.post(f"{API}/trials/apply", json=_trial(400, full_name="Hamza Dedupe"))
    assert sibling.status_code == 201, sibling.text                      # same parent phone, different child


def test_dedupe_window_can_be_switched_off(client, monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "TRIAL_DEDUPE_MINUTES", 0)
    a = client.post(f"{API}/trials/apply", json=_trial(500, full_name="Zed Window"))
    b = client.post(f"{API}/trials/apply", json=_trial(500, full_name="Zed Window", date_of_birth="2011-02-02"))
    assert a.status_code == 201 and b.status_code == 201


# =========================================================================== 4. OTP replay / already-verified contract
def test_replaying_a_consumed_otp_never_returns_success(client, unique_email):
    email = unique_email("otp-replay")
    code = _register(client, email)
    first = client.post(f"{API}/auth/verify-email", json={"email": email, "code": code})
    assert first.status_code == 200 and "verified successfully" in first.json()["message"]
    for _ in range(3):
        again = client.post(f"{API}/auth/verify-email", json={"email": email, "code": code})
        assert again.status_code == 400, again.text
        assert "already" in again.json()["detail"].lower()


def test_already_verified_account_gets_400_even_with_a_wrong_code(client, unique_email):
    email = _verified_user(client, unique_email, "otp-verified")
    for code in ("000000", "123456", "not-a-code"):
        r = client.post(f"{API}/auth/verify-email", json={"email": email, "code": code})
        assert r.status_code in (400, 422), r.text
        assert r.status_code != 200


def test_parallel_duplicate_otp_requests_succeed_exactly_once(client, unique_email):
    email = unique_email("otp-race10")
    code = _register(client, email)

    def hit():
        return client.post(f"{API}/auth/verify-email", json={"email": email, "code": code})

    with cf.ThreadPoolExecutor(8) as ex:
        results = [f.result() for f in [ex.submit(hit) for _ in range(8)]]
    assert sorted(r.status_code for r in results) == [200] + [400] * 7, [r.status_code for r in results]
    assert _login(client, email, "Abcdef12").status_code == 200


def test_spent_code_with_a_stale_read_cannot_re_verify(client, unique_email, monkeypatch):
    from app.core.database import execute_write
    from app.services import auth_service as svc
    email = unique_email("otp-stale10")
    code = _register(client, email)
    assert client.post(f"{API}/auth/verify-email", json={"email": email, "code": code}).status_code == 200
    execute_write("UPDATE users SET is_email_verified = FALSE WHERE email = %s", (email,))
    real = svc.execute_query

    def stale(*a, **k):
        row = real(*a, **k)
        if isinstance(row, dict) and "verification_id" in row:
            row = {**row, "is_used": 0, "is_email_verified": 0}
        return row

    monkeypatch.setattr(svc, "execute_query", stale)
    r = client.post(f"{API}/auth/verify-email", json={"email": email, "code": code})
    assert r.status_code == 400 and "already been used" in r.json()["detail"]


# =========================================================================== 5. missing backend/.env
def test_missing_env_message_points_to_the_example_file(tmp_path):
    from app.core.startup_checks import missing_env_problem
    msg = missing_env_problem(tmp_path / ".env", environ={})
    assert msg and ".env.example" in msg and "cp .env.example .env" in msg and "copy .env.example .env" in msg
    assert "JWT_SECRET_KEY" in msg and "MYSQL_PASSWORD" in msg and "QUICKSTART.md" in msg


def test_env_file_or_real_environment_variables_satisfy_the_check(tmp_path):
    from app.core.startup_checks import missing_env_problem
    f = tmp_path / ".env"
    f.write_text("DEBUG=true\n", encoding="utf-8")
    assert missing_env_problem(f, environ={}) is None
    assert missing_env_problem(tmp_path / "nope", environ={"MYSQL_PASSWORD": "x", "JWT_SECRET_KEY": "y"}) is None
    assert missing_env_problem(tmp_path / "nope", environ={"MYSQL_PASSWORD": "x"}) is not None


def test_server_start_fails_fast_without_env_file(tmp_path, monkeypatch):
    import asyncio
    from app import main
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
    monkeypatch.setattr(main.settings, "TESTING", False)

    async def go():
        async with main.lifespan(main.app):
            pass

    with pytest.raises(RuntimeError) as e:
        asyncio.run(go())
    assert ".env.example" in str(e.value)


def test_run_py_exits_with_the_actionable_message(tmp_path):
    env = {k: v for k, v in os.environ.items() if k not in ("TESTING", "JWT_SECRET_KEY", "MYSQL_PASSWORD")}
    env["PYTHONPATH"] = str(BACKEND)
    p = subprocess.run([sys.executable, str(BACKEND / "run.py")], cwd=tmp_path, env=env,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode != 0
    assert ".env.example" in p.stderr and "cp .env.example .env" in p.stderr


# =========================================================================== 1b. legacy DATETIME normalisation helper
def test_normalize_timestamps_is_dry_by_default_and_shifts_exactly_once():
    from app.core.database import execute_query, execute_write
    from scripts import normalize_timestamps as nt
    execute_write(f"DROP TABLE IF EXISTS {nt.MARKER}")
    pid = execute_query("SELECT payment_id i, CAST(paid_at AS CHAR) orig FROM payments WHERE paid_at IS NOT NULL LIMIT 1", fetch_one=True)
    execute_write("UPDATE payments SET paid_at = '2026-01-10 10:00:00' WHERE payment_id = %s", (pid["i"],))

    def literal():
        return execute_query("SELECT CAST(paid_at AS CHAR) v FROM payments WHERE payment_id=%s", (pid["i"],), fetch_one=True)["v"]

    try:
        dry = nt.normalize("+00:00", "+05:00")
        assert dry["applied"] is False and literal() == "2026-01-10 10:00:00"                 # dry run changes nothing
        assert any(t == "payments" and c == "paid_at" for t, c, _ in dry["columns"])
        assert nt.normalize("+00:00", "+05:00", apply=True)["applied"] is True
        assert literal() == "2026-01-10 15:00:00"                                             # UTC literal -> Karachi
        with pytest.raises(SystemExit):
            nt.normalize("+00:00", "+05:00", apply=True)                                       # second run refused
        assert literal() == "2026-01-10 15:00:00"
        assert nt.normalize("+05:00", "+05:00")["applied"] is False
    finally:
        execute_write(f"DROP TABLE IF EXISTS {nt.MARKER}")
        execute_write("UPDATE payments SET paid_at = %s WHERE payment_id = %s", (str(pid["orig"])[:19], pid["i"]))     # restore
