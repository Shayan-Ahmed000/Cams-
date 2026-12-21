"""v5: gateway adapter layer, reconciliation, and payment edge cases."""
import concurrent.futures as cf
import uuid

import pytest

from conftest import OWNER, GULSHAN, ACCOUNTANT, PLAYER, signed_callback
from test_finance import _assign

API = "/api/v1"


def _db():
    from app.core import database
    return database


def _pending_online(fee, amount, method="EASYPAISA", player=1):
    ref = "EP-R8-" + uuid.uuid4().hex[:10].upper()
    _db().execute_write("INSERT INTO payments (player_fee_id, player_id, amount, payment_method, payment_status, transaction_ref) "
                        "VALUES (%s,%s,%s,%s,'PENDING',%s)", (fee, player, amount, method, ref))
    return ref


def _cb(client, ref, provider_ref=None, status="SUCCESS", amount="100", **extra):
    body = {"transaction_ref": ref, "provider_ref": provider_ref or "PR-" + uuid.uuid4().hex[:10],
            "status": status, "amount": amount}
    return client.post(f"{API}/finance/payments/callback/sandbox", json={**signed_callback(body), **extra})


# -------------------------------------------------------------- adapter layer
def test_registry_defaults_to_sandbox_and_live_mode_refuses_without_adapter(monkeypatch):
    from app.services import payment_gateways as pg
    assert isinstance(pg.get_gateway("EASYPAISA"), pg.SandboxGateway)
    monkeypatch.setattr(pg.get_settings(), "PAYMENT_GATEWAY_MODE", "live", raising=False)
    with pytest.raises(pg.GatewayError) as e:
        pg.get_gateway("JAZZCASH")
    assert e.value.status_code == 503


def test_custom_adapter_can_be_registered_and_is_used(monkeypatch):
    from app.services import payment_gateways as pg

    class Fake(pg.PaymentGateway):
        name, is_sandbox = "FAKE", False

        def verify_callback(self, headers, data):
            if headers.get("x-sig") != "ok":
                raise pg.GatewayError("bad", 401)

        def initiate(self, **kw):
            return {"redirect_url": "https://pay.example/" + kw["transaction_ref"]}

        def query_status(self, ref):
            return pg.GatewayStatus(state="SUCCESS", provider_ref="X")

    pg.register_gateway("JAZZCASH", Fake())
    try:
        assert pg.get_gateway("jazzcash").name == "FAKE"
        assert pg.get_gateway("EASYPAISA").name == "SANDBOX"
    finally:
        pg.unregister_gateway("JAZZCASH")
    assert pg.get_gateway("JAZZCASH").name == "SANDBOX"


def test_live_mode_without_adapter_leaves_no_orphan_pending_row(client, auth, monkeypatch):
    from app.services import payment_gateways as pg
    hm = auth(GULSHAN)
    fee = _assign(client, hm, player_id=1, amount=700)
    monkeypatch.setattr(pg.get_settings(), "PAYMENT_GATEWAY_MODE", "live", raising=False)
    r = client.post(f"{API}/finance/payments/online", headers=hm,
                    json={"player_id": 1, "player_fee_id": fee, "amount": 700, "payment_method": "EASYPAISA", "customer_mobile": "03001234567"})
    assert r.status_code == 503
    assert _db().execute_query("SELECT COUNT(*) AS n FROM payments WHERE player_fee_id=%s", (fee,), fetch_one=True)["n"] == 0


def test_online_initiation_reports_sandbox_mode(client, auth):
    hm = auth(GULSHAN)
    fee = _assign(client, hm, player_id=1, amount=500)
    r = client.post(f"{API}/finance/payments/online", headers=hm,
                    json={"player_id": 1, "player_fee_id": fee, "amount": 500, "payment_method": "JAZZCASH", "customer_mobile": "03001234567"})
    assert r.status_code in (200, 201), r.text
    body = r.json()
    assert body["sandbox_mode"] is True and body["checkout"]["currency"] == "PKR"
    assert "mpin" not in str(body).lower().replace("never collects or stores mpin", "")


# -------------------------------------------------------------- callbacks
def test_late_success_after_expiry_is_flagged_not_applied(client, auth):
    hm = auth(GULSHAN)
    fee = _assign(client, hm, player_id=1, amount=800)
    ref = _pending_online(fee, 800)
    _db().execute_write("UPDATE payments SET payment_status='CANCELLED' WHERE transaction_ref=%s", (ref,))
    r = _cb(client, ref, amount="800")
    assert r.status_code == 200 and r.json()["payment_status"] == "CANCELLED"
    assert _db().execute_query("SELECT amount_paid FROM player_fees WHERE player_fee_id=%s", (fee,), fetch_one=True)["amount_paid"] == 0
    pid = _db().execute_query("SELECT payment_id FROM payments WHERE transaction_ref=%s", (ref,), fetch_one=True)["payment_id"]
    codes = [f["code"] for f in client.get(f"{API}/finance/payment-integrity", headers=auth(OWNER)).json()["findings"]
             if f.get("payment_id") == pid]
    assert "LATE_SUCCESS_NEEDS_REVIEW" in codes


def test_provider_ref_unique_across_parallel_callbacks_for_different_payments(client, auth):
    hm = auth(GULSHAN)
    refs = [_pending_online(_assign(client, hm, player_id=1, amount=300), 300) for _ in range(4)]
    shared = "PR-SHARED-" + uuid.uuid4().hex[:8]
    with cf.ThreadPoolExecutor(4) as ex:
        codes = list(ex.map(lambda r: _cb(client, r, provider_ref=shared, amount="300").status_code, refs))
    assert codes.count(200) == 1 and codes.count(409) == 3, codes
    assert _db().execute_query("SELECT COUNT(*) AS n FROM payments WHERE provider_ref=%s", (shared,), fetch_one=True)["n"] == 1


def test_cash_and_online_cannot_together_overpay_a_fee(client, auth):
    hm, ha = auth(GULSHAN), auth(ACCOUNTANT)
    fee = _assign(client, hm, player_id=1, amount=1000)
    cash = client.post(f"{API}/finance/payments/cash", headers=ha,
                       json={"player_id": 1, "player_fee_id": fee, "amount": 1000}).json()["payment_id"]
    ref = _pending_online(fee, 1000)

    def go(i):
        if i == 0:
            return client.post(f"{API}/finance/payments/{cash}/confirm-cash", headers=hm, json={}).status_code
        return _cb(client, ref, amount="1000").status_code
    with cf.ThreadPoolExecutor(2) as ex:
        list(ex.map(go, range(2)))
    row = _db().execute_query("SELECT amount_paid, status FROM player_fees WHERE player_fee_id=%s", (fee,), fetch_one=True)
    assert row["amount_paid"] == 1000 and row["status"] == "PAID"
    assert _db().execute_query("SELECT COUNT(*) AS n FROM payments WHERE player_fee_id=%s AND payment_status='PAID'",
                               (fee,), fetch_one=True)["n"] == 1


# -------------------------------------------------------------- reconciliation
def _findings(client, auth, **ids):
    body = client.get(f"{API}/finance/payment-integrity", headers=auth(OWNER)).json()
    return [f for f in body["findings"] if all(f.get(k) == v for k, v in ids.items())]


def test_integrity_route_is_owner_only(client, auth):
    assert client.get(f"{API}/finance/payment-integrity", headers=auth(OWNER)).status_code == 200
    for who in (GULSHAN, ACCOUNTANT, PLAYER):
        assert client.get(f"{API}/finance/payment-integrity", headers=auth(who)).status_code == 403
    assert client.get(f"{API}/finance/payment-integrity").status_code in (401, 403)


def test_reconciliation_detects_and_repairs_fee_drift(client, auth):
    from app.services.reconciliation_service import run_reconciliation
    hm, ha = auth(GULSHAN), auth(ACCOUNTANT)
    fee = _assign(client, hm, player_id=1, amount=1000)
    pid = client.post(f"{API}/finance/payments/cash", headers=ha,
                      json={"player_id": 1, "player_fee_id": fee, "amount": 600}).json()["payment_id"]
    assert client.post(f"{API}/finance/payments/{pid}/confirm-cash", headers=hm, json={}).status_code == 200
    assert not _findings(client, auth, player_fee_id=fee)            # healthy ledger -> no finding
    _db().execute_write("UPDATE player_fees SET amount_paid = 900 WHERE player_fee_id=%s", (fee,))   # silent drift
    assert [f["code"] for f in _findings(client, auth, player_fee_id=fee)] == ["FEE_PAID_MISMATCH"]
    # report-only run must not change anything
    run_reconciliation(fix=False)
    assert _db().execute_query("SELECT amount_paid FROM player_fees WHERE player_fee_id=%s", (fee,), fetch_one=True)["amount_paid"] == 900
    res = run_reconciliation(fix=True)
    assert any(x.get("player_fee_id") == fee for x in res["fixed"])
    row = _db().execute_query("SELECT amount_paid, status FROM player_fees WHERE player_fee_id=%s", (fee,), fetch_one=True)
    assert row["amount_paid"] == 600 and row["status"] in ("PARTIAL", "OVERDUE")
    assert not _findings(client, auth, player_fee_id=fee)
    # a second fix run is a no-op (idempotent)
    assert not [x for x in run_reconciliation(fix=True)["fixed"] if x.get("player_fee_id") == fee]


def test_reconciliation_accounts_for_partial_refunds(client, auth):
    hm, ha = auth(GULSHAN), auth(ACCOUNTANT)
    fee = _assign(client, hm, player_id=1, amount=1000)
    pid = client.post(f"{API}/finance/payments/cash", headers=ha,
                      json={"player_id": 1, "player_fee_id": fee, "amount": 1000}).json()["payment_id"]
    client.post(f"{API}/finance/payments/{pid}/confirm-cash", headers=hm, json={})
    rid = client.post(f"{API}/finance/refunds", headers=ha, json={"payment_id": pid, "amount": 250, "reason": "partial"}).json()["refund_id"]
    assert client.post(f"{API}/finance/refunds/{rid}/action", headers=hm, json={"action": "APPROVE"}).status_code == 200
    assert not _findings(client, auth, player_fee_id=fee) and not _findings(client, auth, payment_id=pid)


def test_reconciliation_flags_and_expires_stale_pending_and_other_drift(client, auth):
    from app.services.reconciliation_service import run_reconciliation
    hm = auth(GULSHAN)
    fee = _assign(client, hm, player_id=1, amount=400)
    ref = _pending_online(fee, 400)
    pid = _db().execute_query("SELECT payment_id FROM payments WHERE transaction_ref=%s", (ref,), fetch_one=True)["payment_id"]
    assert not _findings(client, auth, payment_id=pid)               # fresh pending is fine
    _db().execute_write("UPDATE payments SET created_at = NOW() - INTERVAL 3 HOUR WHERE payment_id=%s", (pid,))
    assert [f["code"] for f in _findings(client, auth, payment_id=pid)] == ["STALE_PENDING_ONLINE"]
    run_reconciliation(fix=True)
    assert _db().execute_query("SELECT payment_status FROM payments WHERE payment_id=%s", (pid,), fetch_one=True)["payment_status"] == "CANCELLED"
    # PAID online payment with no provider_ref is reported but never auto-"fixed"
    ref2 = _pending_online(fee, 100, "JAZZCASH")
    _db().execute_write("UPDATE payments SET payment_status='PAID', paid_at=NOW() WHERE transaction_ref=%s", (ref2,))
    pid2 = _db().execute_query("SELECT payment_id FROM payments WHERE transaction_ref=%s", (ref2,), fetch_one=True)["payment_id"]
    assert "PAID_ONLINE_NO_PROVIDER_REF" in [f["code"] for f in _findings(client, auth, payment_id=pid2)]
    run_reconciliation(fix=True)
    assert "PAID_ONLINE_NO_PROVIDER_REF" in [f["code"] for f in _findings(client, auth, payment_id=pid2)]
    _db().execute_write("UPDATE payments SET payment_status='CANCELLED' WHERE payment_id=%s", (pid2,))


def test_gateway_status_check_flags_provider_success_and_survives_outage():
    from app.services import payment_gateways as pg
    from app.services.reconciliation_service import run_reconciliation

    state = {"mode": "ok"}

    class G(pg.SandboxGateway):
        def query_status(self, ref):
            if state["mode"] == "boom":
                raise RuntimeError("timeout")
            return pg.GatewayStatus(state="SUCCESS", provider_ref="P1")

    fee = None
    ref = _pending_online(fee, 50, "EASYPAISA")
    pg.register_gateway("EASYPAISA", G())
    try:
        codes = {f["code"] for f in run_reconciliation(query_gateway=True)["findings"]}
        assert "PROVIDER_SUCCESS_LOCAL_PENDING" in codes
        state["mode"] = "boom"
        codes = {f["code"] for f in run_reconciliation(query_gateway=True)["findings"]}
        assert "GATEWAY_QUERY_ERROR" in codes
    finally:
        pg.unregister_gateway("EASYPAISA")
        _db().execute_write("UPDATE payments SET payment_status='CANCELLED' WHERE transaction_ref=%s", (ref,))


def test_reconcile_script_runs():
    import subprocess, sys, pathlib
    root = pathlib.Path(__file__).resolve().parents[1]
    out = subprocess.run([sys.executable, "scripts/reconcile_payments.py", "--json"], cwd=root, capture_output=True, text=True)
    assert out.returncode in (0, 1), out.stderr
    import json
    assert "summary" in json.loads(out.stdout)


def test_past_due_unpaid_fee_is_not_reported_as_stale_status():
    from app.services.reconciliation_service import _status_is_stale
    assert _status_is_stale("OVERDUE", "PARTIAL") is False
    assert _status_is_stale("OVERDUE", "PENDING") is False
    assert _status_is_stale("OVERDUE", "PAID") is True       # fully paid but still OVERDUE
    assert _status_is_stale("PENDING", "PARTIAL") is True
    assert _status_is_stale("PAID", "PAID") is False
