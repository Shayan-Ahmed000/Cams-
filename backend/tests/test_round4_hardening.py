"""
Round-4 hardening tests: cash-confirmation race, security headers, DEBUG default.
"""
import concurrent.futures as cf
import os
import subprocess
import sys
from pathlib import Path

from conftest import GULSHAN, ACCOUNTANT, OWNER
from test_finance import _assign

API = "/api/v1"
BACKEND = Path(__file__).resolve().parent.parent


def _pending_cash(client, h_acc, player_id, fee_id, amount):
    r = client.post(f"{API}/finance/payments/cash", headers=h_acc,
                    json={"player_id": player_id, "player_fee_id": fee_id, "amount": amount})
    assert r.status_code == 201, r.text
    return r.json()["payment_id"]


def test_concurrent_cash_confirmations_cannot_overpay(client, auth):
    """4 pending cash payments of Rs.800 on a Rs.1000 fee: exactly ONE may be confirmed, never more."""
    hm, ha = auth(GULSHAN), auth(ACCOUNTANT)
    for _ in range(3):                                  # repeat: a race is probabilistic
        fee_id = _assign(client, hm, player_id=1, amount=1000)
        ids = [_pending_cash(client, ha, 1, fee_id, 800) for _ in range(4)]
        with cf.ThreadPoolExecutor(4) as ex:
            codes = list(ex.map(lambda i: client.post(f"{API}/finance/payments/{i}/confirm-cash",
                                                      headers=hm, json={}).status_code, ids))
        assert codes.count(200) == 1, codes
        assert all(c in (200, 409, 422) for c in codes), codes
        fee = client.get(f"{API}/finance/player-fees/{fee_id}", headers=hm).json()
        assert float(fee["amount_paid"]) == 800.0 and float(fee["amount_paid"]) <= float(fee["amount_due"]), fee


def test_sequential_overpay_still_blocked_and_exact_balance_allowed(client, auth):
    hm, ha = auth(GULSHAN), auth(ACCOUNTANT)
    fee_id = _assign(client, hm, player_id=1, amount=1000)
    a = _pending_cash(client, ha, 1, fee_id, 600)
    b = _pending_cash(client, ha, 1, fee_id, 400)
    c = _pending_cash(client, ha, 1, fee_id, 600)
    assert client.post(f"{API}/finance/payments/{a}/confirm-cash", headers=hm, json={}).status_code == 200
    assert client.post(f"{API}/finance/payments/{c}/confirm-cash", headers=hm, json={}).status_code == 422
    assert client.post(f"{API}/finance/payments/{b}/confirm-cash", headers=hm, json={}).status_code == 200
    fee = client.get(f"{API}/finance/player-fees/{fee_id}", headers=hm).json()
    assert float(fee["amount_paid"]) == 1000.0 and fee["status"] == "PAID"
    # the rejected payment stays PENDING (rolled back), it is not half-applied
    assert client.get(f"{API}/finance/payments/{c}", headers=hm).json()["payment_status"] == "PENDING"
    assert client.post(f"{API}/finance/payments/{a}/confirm-cash", headers=hm, json={}).status_code == 400


def test_security_headers_on_api_errors_and_health(client, auth):
    expected = {"x-content-type-options": "nosniff", "x-frame-options": "DENY", "x-xss-protection": "0"}
    for r in (client.get("/health"), client.get("/"), client.get(f"{API}/auth/me"),                 # 401
              client.get(f"{API}/players/abc", headers=auth(OWNER)),                                 # 422
              client.get("/does-not-exist")):                                                        # 404
        for k, v in expected.items():
            assert r.headers.get(k) == v, (r.request.url, k, dict(r.headers))
        assert "referrer-policy" in r.headers and "permissions-policy" in r.headers


def test_security_headers_do_not_break_cors(client):
    r = client.options(f"{API}/auth/login", headers={"Origin": "http://localhost:5173",
                                                      "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert r.headers.get("x-content-type-options") == "nosniff"
    evil = client.options(f"{API}/auth/login", headers={"Origin": "http://evil.example",
                                                         "Access-Control-Request-Method": "POST"})
    assert evil.headers.get("access-control-allow-origin") not in ("*", "http://evil.example")


def test_debug_defaults_to_false_in_code():
    """Fresh process, no DEBUG env var, no .env file: DEBUG must be False (docs say so)."""
    env = {k: v for k, v in os.environ.items() if k.upper() != "DEBUG"}
    env["ENV_FILE"] = os.devnull
    code = ("from app.core.config import Settings; s = Settings(_env_file=None); "
            "print(s.DEBUG, s.ENSURE_DEMO_ACCOUNTS)")
    out = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, r'{BACKEND}'); {code}"],
                         capture_output=True, text=True, env=env, cwd=str(BACKEND))
    assert out.stdout.strip() == "False False", (out.stdout, out.stderr[-300:])


def test_debug_default_matches_documentation():
    root = BACKEND.parent
    cfg = (BACKEND / "app" / "core" / "config.py").read_text()
    assert "DEBUG: bool = False" in cfg
    for doc in ("README.md", "RUN_INSTRUCTIONS.md", "docs/FIXED_AND_REMAINING.md", "backend/.env.example",
                "backend/.env.production.example"):
        text = (root / doc).read_text()
        assert "default is true" not in text.lower(), doc
        assert "debug default `true`" not in text.lower(), doc


# ----------------------------------------------------------------- notifications: unread count + mark as read
def test_notifications_unread_count_and_mark_read(client, auth):
    from app.core.database import execute_query, execute_write
    from conftest import COACH
    uid = execute_query("SELECT user_id FROM users WHERE email = %s", (COACH,), fetch_one=True)["user_id"]
    execute_write("DELETE FROM notifications WHERE user_id = %s", (uid,))
    ids = [execute_write("INSERT INTO notifications (user_id, title, message, priority, category) VALUES (%s, %s, 'm', 'MEDIUM', 'GENERAL')",
                         (uid, t), return_lastrowid=True) for t in ("one", "two", "three")]
    h = auth(COACH)
    data = client.get(f"{API}/notifications", headers=h).json()
    assert data["total"] == 3 and data["unread"] == 3
    assert client.patch(f"{API}/notifications/{ids[0]}/read", headers=h).status_code == 200
    assert client.patch(f"{API}/notifications/{ids[0]}/read", headers=h).status_code == 200      # idempotent
    data = client.get(f"{API}/notifications", headers=h).json()
    assert data["unread"] == 2 and data["total"] == 3
    assert len(client.get(f"{API}/notifications?unread_only=true", headers=h).json()["items"]) == 2
    assert client.post(f"{API}/notifications/read-all", headers=h).json()["marked_read"] == 2
    assert client.get(f"{API}/notifications", headers=h).json()["unread"] == 0


def test_cannot_mark_someone_elses_notification_or_garbage_ids(client, auth):
    from app.core.database import execute_query, execute_write
    from conftest import COACH
    uid = execute_query("SELECT user_id FROM users WHERE email = %s", (OWNER,), fetch_one=True)["user_id"]
    nid = execute_write("INSERT INTO notifications (user_id, title, message, priority, category) VALUES (%s, 'private', 'm', 'LOW', 'GENERAL')",
                        (uid,), return_lastrowid=True)
    assert client.patch(f"{API}/notifications/{nid}/read", headers=auth(COACH)).status_code == 404
    assert execute_query("SELECT is_read FROM notifications WHERE notification_id = %s", (nid,), fetch_one=True)["is_read"] == 0
    assert client.patch(f"{API}/notifications/{nid}/read").status_code == 401
    assert client.post(f"{API}/notifications/read-all").status_code == 401
    for bad in ("0", "-3", "abc", "99999999999999"):
        assert client.patch(f"{API}/notifications/{bad}/read", headers=auth(COACH)).status_code in (404, 422), bad
