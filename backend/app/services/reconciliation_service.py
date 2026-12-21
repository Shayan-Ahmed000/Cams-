"""Payment reconciliation: finds (and for recomputable values, repairs) drift between payments, refunds, fees and orders.

Read-only by default. ``fix=True`` only ever does two safe things:
  * expire stale PENDING online payments (same rule as the API uses), and
  * recompute player_fees.amount_paid/status from the payment ledger for fees that HAVE a ledger.
Everything else (missing provider_ref, money received for an expired payment, refund totals) needs a human, so it is
reported, never auto-changed. Run from a script (scripts/reconcile_payments.py) or the OWNER-only API route.
"""
from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import List, Optional

from app.core.config import get_settings
from app.core.database import execute_query, get_cursor
from app.services.payment_gateways import GatewayError, get_gateway
from app.services.audit import log_action
from app.core.tz import today_local

logger = logging.getLogger(__name__)
settings = get_settings()
ONLINE = ("EASYPAISA", "JAZZCASH")


def _d(v) -> Decimal:
    return Decimal(str(v if v is not None else 0))


def _f(findings: list, code: str, severity: str, detail: str, fixable: bool = False, **ids) -> None:
    findings.append({"code": code, "severity": severity, "detail": detail, "fixable": fixable, **ids})


def _fee_status(paid: Decimal, due: Decimal, discount: Decimal, due_date, current: str) -> str:
    if current == "WAIVED":
        return "WAIVED"
    eff = due - discount
    st = "PAID" if paid >= eff else ("PARTIAL" if paid > 0 else "PENDING")
    if st != "PAID" and due_date < today_local():
        st = "OVERDUE"
    return st


def _status_is_stale(current: str, expected_without_overdue: str) -> bool:
    """OVERDUE is time-driven (a past-due unpaid fee), so it is fine whenever the fee is not fully paid."""
    if current == "OVERDUE":
        return expected_without_overdue == "PAID"
    return current != expected_without_overdue


def run_reconciliation(fix: bool = False, query_gateway: bool = False, actor_user_id: Optional[int] = None) -> dict:
    findings: List[dict] = []
    fixed: List[dict] = []

    # 1. stale PENDING online payments
    stale = execute_query(
        "SELECT payment_id, transaction_ref FROM payments WHERE payment_status='PENDING' AND payment_method IN ('EASYPAISA','JAZZCASH') "
        "AND created_at < (NOW() - INTERVAL %s MINUTE)", (int(settings.ONLINE_PAYMENT_EXPIRE_MINUTES),)) or []
    for r in stale:
        _f(findings, "STALE_PENDING_ONLINE", "warn",
           f"Online payment {r['transaction_ref']} is still PENDING after {settings.ONLINE_PAYMENT_EXPIRE_MINUTES} min",
           True, payment_id=r["payment_id"])

    # 1b. provider status check for live PENDING online payments (adapter decides what it can answer)
    if query_gateway:
        pend = execute_query("SELECT payment_id, transaction_ref, payment_method, amount FROM payments "
                             "WHERE payment_status='PENDING' AND payment_method IN ('EASYPAISA','JAZZCASH')") or []
        for r in pend:
            try:
                st = get_gateway(r["payment_method"]).query_status(r["transaction_ref"])
            except GatewayError as e:
                _f(findings, "GATEWAY_UNAVAILABLE", "warn", e.detail, False, payment_id=r["payment_id"])
                continue
            except Exception as e:  # a provider outage must not abort the whole run
                logger.warning("gateway query failed for %s: %s", r["transaction_ref"], e)
                _f(findings, "GATEWAY_QUERY_ERROR", "warn", f"{r['transaction_ref']}: {type(e).__name__}", False,
                   payment_id=r["payment_id"])
                continue
            if st.state == "SUCCESS":
                _f(findings, "PROVIDER_SUCCESS_LOCAL_PENDING", "error",
                   f"Provider says {r['transaction_ref']} succeeded (provider_ref={st.provider_ref}) but it is PENDING here",
                   False, payment_id=r["payment_id"])
            elif st.state in ("FAILED", "CANCELLED"):
                _f(findings, "PROVIDER_FAILED_LOCAL_PENDING", "warn",
                   f"Provider says {r['transaction_ref']} is {st.state}; it is PENDING here", False, payment_id=r["payment_id"])

    # 2. money received after expiry (callback said SUCCESS for a CANCELLED/FAILED payment)
    late = execute_query(
        "SELECT entity_id AS payment_id FROM audit_logs WHERE action = 'ONLINE_PAYMENT_LATE_SUCCESS'") or []
    for r in late:
        pay = execute_query("SELECT payment_status FROM payments WHERE payment_id=%s", (r["payment_id"],), fetch_one=True)
        if pay and pay["payment_status"] in ("CANCELLED", "FAILED"):
            _f(findings, "LATE_SUCCESS_NEEDS_REVIEW", "error",
               "Provider reported SUCCESS after the payment was cancelled/failed: refund the payer or re-apply manually",
               False, payment_id=r["payment_id"])

    # 3. per-payment integrity
    for r in execute_query(
            "SELECT payment_id, transaction_ref FROM payments WHERE payment_status='PAID' AND payment_method IN ('EASYPAISA','JAZZCASH') "
            "AND (provider_ref IS NULL OR provider_ref='')") or []:
        _f(findings, "PAID_ONLINE_NO_PROVIDER_REF", "error", f"{r['transaction_ref']} is PAID without provider_ref", False, payment_id=r["payment_id"])
    for r in execute_query(
            "SELECT payment_id, transaction_ref FROM payments WHERE payment_status='PAID' AND paid_at IS NULL") or []:
        _f(findings, "PAID_NO_PAID_AT", "warn", f"{r['transaction_ref']} is PAID without paid_at", False, payment_id=r["payment_id"])
    for r in execute_query(
            "SELECT payment_id, transaction_ref FROM payments WHERE payment_status='PAID' AND payment_method='CASH' AND confirmed_by IS NULL") or []:
        _f(findings, "PAID_CASH_NO_CONFIRMER", "warn", f"{r['transaction_ref']} is CASH PAID with no confirming staff member", False, payment_id=r["payment_id"])
    for r in execute_query(
            "SELECT payment_id, transaction_ref FROM payments WHERE payment_status='PENDING' AND payment_method IN ('EASYPAISA','JAZZCASH') "
            "AND provider_ref IS NOT NULL") or []:
        _f(findings, "PENDING_WITH_PROVIDER_REF", "warn", f"{r['transaction_ref']} is PENDING but already has a provider_ref", False, payment_id=r["payment_id"])

    # 4. refund totals vs payment status
    for r in execute_query(
            """SELECT p.payment_id, p.transaction_ref, p.amount, p.payment_status, COALESCE(SUM(r.amount),0) AS refunded
               FROM payments p JOIN refunds r ON r.payment_id = p.payment_id AND r.status='PROCESSED'
               GROUP BY p.payment_id, p.transaction_ref, p.amount, p.payment_status""") or []:
        amt, ref = _d(r["amount"]), _d(r["refunded"])
        if ref > amt:
            _f(findings, "REFUND_EXCEEDS_PAYMENT", "error", f"{r['transaction_ref']}: refunded {ref} > paid {amt}", False, payment_id=r["payment_id"])
        elif ref == amt and r["payment_status"] != "REFUNDED":
            _f(findings, "FULLY_REFUNDED_STATUS_WRONG", "error", f"{r['transaction_ref']} is fully refunded but status={r['payment_status']}", False, payment_id=r["payment_id"])
        elif ref < amt and r["payment_status"] == "REFUNDED":
            _f(findings, "REFUNDED_STATUS_TOO_EARLY", "error", f"{r['transaction_ref']} marked REFUNDED but only {ref} of {amt} refunded", False, payment_id=r["payment_id"])
    for r in execute_query(
            """SELECT p.payment_id, p.transaction_ref FROM payments p WHERE p.payment_status='REFUNDED'
               AND NOT EXISTS (SELECT 1 FROM refunds r WHERE r.payment_id=p.payment_id AND r.status='PROCESSED')""") or []:
        _f(findings, "REFUNDED_WITHOUT_REFUND_ROW", "error", f"{r['transaction_ref']} is REFUNDED with no PROCESSED refund", False, payment_id=r["payment_id"])

    # 5. fee ledger: amount_paid must equal PAID/REFUNDED payments minus PROCESSED refunds
    fees = execute_query(
        """SELECT f.player_fee_id, f.amount_due, f.amount_paid, f.discount_amount, f.status, f.due_date,
                  (SELECT COUNT(*) FROM payments p WHERE p.player_fee_id=f.player_fee_id) AS n_pay,
                  (SELECT COALESCE(SUM(p.amount),0) FROM payments p WHERE p.player_fee_id=f.player_fee_id
                     AND p.payment_status IN ('PAID','REFUNDED')) AS gross,
                  (SELECT COALESCE(SUM(r.amount),0) FROM refunds r JOIN payments p ON p.payment_id=r.payment_id
                     WHERE p.player_fee_id=f.player_fee_id AND r.status='PROCESSED') AS refunded
           FROM player_fees f""") or []
    repairs = []
    for f in fees:
        due, disc, paid = _d(f["amount_due"]), _d(f["discount_amount"]), _d(f["amount_paid"])
        if paid > due - disc and f["status"] != "WAIVED":
            _f(findings, "FEE_OVERPAID", "error", f"fee {f['player_fee_id']}: paid {paid} > payable {due - disc}", False, player_fee_id=f["player_fee_id"])
        if f["n_pay"] == 0:
            continue  # legacy/seed fee with no payment rows: nothing to reconcile against
        expected = max(_d(f["gross"]) - _d(f["refunded"]), Decimal("0"))
        if expected != paid:
            _f(findings, "FEE_PAID_MISMATCH", "error",
               f"fee {f['player_fee_id']}: amount_paid={paid} but ledger says {expected}", True, player_fee_id=f["player_fee_id"])
            repairs.append((f, expected))
        elif f["status"] != "WAIVED" and _status_is_stale(f["status"], _fee_status(paid, due, disc, date.max, f["status"])):
            _f(findings, "FEE_STATUS_STALE", "warn",
               f"fee {f['player_fee_id']}: status {f['status']} does not match amount_paid", True, player_fee_id=f["player_fee_id"])
            repairs.append((f, paid))

    # 6. equipment orders
    for r in execute_query(
            """SELECT o.order_id FROM equipment_orders o LEFT JOIN payments p ON p.payment_id=o.payment_id
               WHERE o.payment_status='PAID' AND (o.payment_id IS NULL OR p.payment_status NOT IN ('PAID','REFUNDED'))""") or []:
        _f(findings, "ORDER_PAID_WITHOUT_PAYMENT", "error", f"order {r['order_id']} is PAID without a PAID payment", False, order_id=r["order_id"])
    for r in execute_query(
            "SELECT order_id FROM equipment_orders WHERE order_status='DELIVERED' AND payment_method='COD' AND payment_status<>'PAID'") or []:
        _f(findings, "COD_DELIVERED_NOT_COLLECTED", "warn", f"COD order {r['order_id']} delivered but cash not collected", False, order_id=r["order_id"])

    if fix:
        if stale:
            with get_cursor() as cur:
                cur.execute(
                    "UPDATE payments SET payment_status='CANCELLED', notes=CONCAT(COALESCE(CONCAT(notes,' | '),''),'Expired by reconciliation') "
                    "WHERE payment_status='PENDING' AND payment_method IN ('EASYPAISA','JAZZCASH') "
                    "AND created_at < (NOW() - INTERVAL %s MINUTE)", (int(settings.ONLINE_PAYMENT_EXPIRE_MINUTES),))
                fixed.append({"code": "STALE_PENDING_ONLINE", "count": cur.rowcount})
        for f, target in repairs:
            with get_cursor() as cur:
                cur.execute("SELECT amount_due, discount_amount, due_date, status FROM player_fees WHERE player_fee_id=%s FOR UPDATE",
                            (f["player_fee_id"],))
                row = cur.fetchone()
                if not row:
                    continue
                st = _fee_status(target, _d(row["amount_due"]), _d(row["discount_amount"]), row["due_date"], row["status"])
                cur.execute("UPDATE player_fees SET amount_paid=%s, status=%s WHERE player_fee_id=%s", (target, st, f["player_fee_id"]))
            log_action(actor_user_id, "RECONCILIATION_FEE_REPAIRED", "player_fee", f["player_fee_id"], None,
                       old={"amount_paid": str(f["amount_paid"]), "status": f["status"]}, new={"amount_paid": str(target), "status": st})
            fixed.append({"code": "FEE_REPAIRED", "player_fee_id": f["player_fee_id"], "amount_paid": str(target)})

    summary = {"errors": sum(1 for x in findings if x["severity"] == "error"),
               "warnings": sum(1 for x in findings if x["severity"] == "warn"),
               "fixable": sum(1 for x in findings if x["fixable"])}
    return {"ok": summary["errors"] == 0 and summary["warnings"] == 0, "summary": summary, "findings": findings, "fixed": fixed}
