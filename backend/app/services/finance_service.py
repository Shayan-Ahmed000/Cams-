"""
Finance Service
Fees, Cash confirmation, Online sandbox payments, COD orders,
Refunds, Receipts, Reconciliation, Inventory.
Pure mysql-connector-python — no ORM.
"""

import secrets
import logging
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Optional, List

from fastapi import HTTPException
from mysql.connector import Error as MySQLError

from app.core.config import get_settings
from app.core.database import execute_query, execute_write, get_cursor
from app.core.deps import enforce_branch_access, get_effective_branch_id
from app.schemas.auth import CurrentUser
from app.services.audit import log_action
from app.services.payment_gateways import (
    GatewayError, get_gateway, sandbox_callback_secret,
)
from app.services.notification_events import (
    notify_payment_confirmed, notify_payment_failed, notify_refund_decided,
)
from app.core.tz import now_local_naive, today_local

logger = logging.getLogger(__name__)
settings = get_settings()


def _gen_txn_ref(prefix: str = "TXN") -> str:
    ts = now_local_naive().strftime("%Y%m%d%H%M%S")
    rnd = secrets.token_hex(3).upper()
    return f"{prefix}-{ts}-{rnd}"


def _to_decimal(v) -> Decimal:
    if v is None:
        return Decimal("0.00")
    return Decimal(str(v))


def _now() -> datetime:
    """Naive local time - consistent with MySQL CURRENT_TIMESTAMP / CURDATE()."""
    return now_local_naive()


def _player_scope_sql(current_user: CurrentUser, alias: str = "p"):
    """Extra WHERE fragment so PLAYER sees only self and PARENT only their linked children."""
    if current_user.role == "PLAYER":
        return f" AND {alias}.user_id = %s", [current_user.user_id]
    if current_user.role == "PARENT":
        return (
            f""" AND EXISTS (SELECT 1 FROM parent_player_links pl JOIN parents pr ON pr.parent_id = pl.parent_id
                              WHERE pl.player_id = {alias}.player_id AND pr.user_id = %s)""",
            [current_user.user_id],
        )
    return "", []


def _deny_coach(current_user: CurrentUser) -> None:
    """Coaches have no business with money data."""
    if current_user.role == "COACH":
        raise HTTPException(status_code=403, detail="Coaches cannot access finance data")


def _assert_player_access(current_user: CurrentUser, player_id: int, branch_id: int) -> None:
    """Single-record access rule shared by fees / payments / orders / receipts."""
    role = current_user.role
    if role == "COACH":
        raise HTTPException(status_code=403, detail="Coaches cannot access finance data")
    if role == "OWNER":
        return
    if role == "PLAYER":
        row = execute_query("SELECT user_id FROM players WHERE player_id = %s", (player_id,), fetch_one=True)
        if not row or row["user_id"] != current_user.user_id:
            raise HTTPException(status_code=403, detail="Access denied")
        return
    if role == "PARENT":
        row = execute_query(
            """SELECT 1 FROM parent_player_links pl JOIN parents pr ON pr.parent_id = pl.parent_id
               WHERE pl.player_id = %s AND pr.user_id = %s""",
            (player_id, current_user.user_id), fetch_one=True,
        )
        if not row:
            raise HTTPException(status_code=403, detail="Access denied")
        return
    enforce_branch_access(current_user, branch_id)


def _apply_fee_delta(cur, player_fee_id: int, delta: Decimal) -> None:
    """Add/subtract a paid amount on a fee inside the caller's transaction and fix its status."""
    cur.execute(
        "SELECT amount_due, amount_paid, discount_amount, status, due_date FROM player_fees WHERE player_fee_id = %s FOR UPDATE",
        (player_fee_id,),
    )
    fee = cur.fetchone()
    if not fee:
        return
    new_paid = _to_decimal(fee["amount_paid"]) + delta
    if new_paid < 0:
        new_paid = Decimal("0.00")
    effective_due = _to_decimal(fee["amount_due"]) - _to_decimal(fee["discount_amount"])
    if new_paid >= effective_due:
        status_val = "PAID"
    elif new_paid > 0:
        status_val = "PARTIAL"
    else:
        status_val = "PENDING"
    if status_val != "PAID" and fee["due_date"] < today_local():
        status_val = "OVERDUE"
    cur.execute(
        "UPDATE player_fees SET amount_paid = %s, status = %s WHERE player_fee_id = %s",
        (new_paid, status_val, player_fee_id),
    )


def _check_fee_for_payment(player_id: int, player_fee_id: int, amount: Decimal, cur=None) -> dict:
    """Validate a payment against its fee.

    Pass `cur` (an open transaction cursor) to lock the fee row with SELECT ... FOR UPDATE: the balance is then
    checked and the payment applied under the same lock, so concurrent confirmations cannot overpay a fee.
    """
    sql = ("SELECT player_id, amount_due, amount_paid, discount_amount, status FROM player_fees "
           "WHERE player_fee_id = %s")
    if cur is not None:
        cur.execute(sql + " FOR UPDATE", (player_fee_id,))
        fee = cur.fetchone()
    else:
        fee = execute_query(sql, (player_fee_id,), fetch_one=True)
    if not fee:
        raise HTTPException(status_code=404, detail="Player fee not found")
    if fee["player_id"] != player_id:
        raise HTTPException(status_code=400, detail="This fee does not belong to the selected player")
    if fee["status"] in ("PAID", "WAIVED"):
        raise HTTPException(status_code=400, detail=f"This fee is already {fee['status']}")
    balance = _to_decimal(fee["amount_due"]) - _to_decimal(fee["amount_paid"]) - _to_decimal(fee["discount_amount"])
    if _to_decimal(amount) > balance:
        raise HTTPException(status_code=422, detail=f"Amount exceeds the outstanding balance of Rs. {balance:,.2f}")
    return {**fee, "balance": balance}


def _expire_stale_online_payments(cur) -> int:
    """Cancel PENDING Easypaisa/JazzCash payments older than ONLINE_PAYMENT_EXPIRE_MINUTES (they stop reserving the fee).
    A provider SUCCESS callback that arrives after expiry is answered as 'Already processed' and needs manual reconciliation."""
    cur.execute(
        "UPDATE payments SET payment_status = 'CANCELLED', "
        "notes = CONCAT(COALESCE(CONCAT(notes, ' | '), ''), 'Expired: no provider confirmation') "
        "WHERE payment_status = 'PENDING' AND payment_method IN ('EASYPAISA','JAZZCASH') "
        "AND created_at < (NOW() - INTERVAL %s MINUTE)",
        (int(settings.ONLINE_PAYMENT_EXPIRE_MINUTES),),
    )
    return cur.rowcount


def expire_stale_online_payments() -> int:
    """Public helper (also called before listing payments and by scripts/tests)."""
    with get_cursor() as cur:
        return _expire_stale_online_payments(cur)


# ============================================================================
# FEE STRUCTURES
# ============================================================================

def list_fee_structures(current_user: CurrentUser, branch_id: Optional[int] = None) -> List[dict]:
    _deny_coach(current_user)
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["fs.is_active = TRUE"], []
    if effective is not None:
        conditions.append("fs.branch_id = %s")
        params.append(effective)
    where = " AND ".join(conditions)
    return execute_query(
        f"""
        SELECT fs.*, b.name AS branch_name, ag.name AS age_group_name
        FROM fee_structures fs
        JOIN branches b ON b.branch_id = fs.branch_id
        LEFT JOIN age_groups ag ON ag.age_group_id = fs.age_group_id
        WHERE {where}
        ORDER BY fs.branch_id, fs.fee_type, fs.name
        """,
        tuple(params),
    ) or []


def create_fee_structure(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    enforce_branch_access(current_user, data["branch_id"])
    new_id = execute_write(
        """
        INSERT INTO fee_structures
            (branch_id, name, fee_type, amount, age_group_id, effective_from, effective_to, is_active)
        VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
        """,
        (
            data["branch_id"], data["name"], data["fee_type"], data["amount"],
            data.get("age_group_id"), data["effective_from"], data.get("effective_to"),
        ),
        return_lastrowid=True,
    )
    log_action(current_user.user_id, "FEE_STRUCTURE_CREATED", "fee_structure", new_id, data["branch_id"],
               new={"name": data["name"], "amount": data["amount"], "type": data["fee_type"]})
    rows = list_fee_structures(current_user, data["branch_id"])
    return next((r for r in rows if r["fee_structure_id"] == new_id), {"fee_structure_id": new_id})


# ============================================================================
# PLAYER FEES
# ============================================================================

def assign_player_fee(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    player = execute_query(
        "SELECT player_id, branch_id FROM players WHERE player_id = %s",
        (data["player_id"],), fetch_one=True,
    )
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    enforce_branch_access(current_user, player["branch_id"])

    structure = execute_query(
        "SELECT * FROM fee_structures WHERE fee_structure_id = %s AND is_active = TRUE",
        (data["fee_structure_id"],), fetch_one=True,
    )
    if not structure:
        raise HTTPException(status_code=404, detail="Fee structure not found")
    if structure["branch_id"] != player["branch_id"]:
        raise HTTPException(status_code=400, detail="Fee structure belongs to a different branch than the player")

    amount_due = _to_decimal(data.get("amount_due") or structure["amount"])
    discount = _to_decimal(data.get("discount_amount"))
    if discount > amount_due:
        raise HTTPException(status_code=422, detail="Discount cannot exceed amount due")

    dup = execute_query(
        """SELECT player_fee_id FROM player_fees
           WHERE player_id = %s AND fee_structure_id = %s AND due_date = %s""",
        (data["player_id"], data["fee_structure_id"], data["due_date"]), fetch_one=True,
    )
    if dup:
        raise HTTPException(status_code=409, detail="This fee is already assigned to the player for that due date")

    new_id = execute_write(
        """
        INSERT INTO player_fees
            (player_id, fee_structure_id, due_date, amount_due, amount_paid, discount_amount, status, notes)
        VALUES (%s, %s, %s, %s, 0.00, %s, 'PENDING', %s)
        """,
        (
            data["player_id"], data["fee_structure_id"], data["due_date"],
            amount_due, discount, data.get("notes"),
        ),
        return_lastrowid=True,
    )
    log_action(current_user.user_id, "FEE_ASSIGNED", "player_fee", new_id, player["branch_id"],
               new={"player_id": data["player_id"], "fee": structure["name"], "amount_due": amount_due,
                    "discount": discount, "due_date": data["due_date"]})
    return get_player_fee(new_id, current_user)


def get_player_fee(player_fee_id: int, current_user: CurrentUser) -> dict:
    row = execute_query(
        """
        SELECT pf.*, u.full_name AS player_name, fs.name AS fee_name, fs.fee_type,
               p.branch_id
        FROM player_fees pf
        JOIN players p ON p.player_id = pf.player_id
        JOIN users u ON u.user_id = p.user_id
        JOIN fee_structures fs ON fs.fee_structure_id = pf.fee_structure_id
        WHERE pf.player_fee_id = %s
        """,
        (player_fee_id,), fetch_one=True,
    )
    if not row:
        raise HTTPException(status_code=404, detail="Player fee not found")
    _assert_player_access(current_user, row["player_id"], row["branch_id"])
    row["balance"] = _to_decimal(row["amount_due"]) - _to_decimal(row["amount_paid"]) - _to_decimal(row["discount_amount"])
    return row


def list_player_fees(
    current_user: CurrentUser,
    branch_id: Optional[int] = None,
    player_id: Optional[int] = None,
    status_filter: Optional[str] = None,
) -> List[dict]:
    _deny_coach(current_user)
    expire_stale_online_payments()
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["1=1"], []
    if effective is not None:
        conditions.append("p.branch_id = %s")
        params.append(effective)
    if player_id:
        conditions.append("pf.player_id = %s")
        params.append(player_id)
    if status_filter:
        conditions.append("pf.status = %s")
        params.append(status_filter)
    scope_sql, scope_params = _player_scope_sql(current_user)
    # Auto-mark overdue
    execute_write(
        """
        UPDATE player_fees SET status = 'OVERDUE'
        WHERE status IN ('PENDING', 'PARTIAL') AND due_date < CURDATE()
        """
    )
    where = " AND ".join(conditions) + scope_sql
    rows = execute_query(
        f"""
        SELECT pf.*, u.full_name AS player_name, fs.name AS fee_name, fs.fee_type, p.branch_id
        FROM player_fees pf
        JOIN players p ON p.player_id = pf.player_id
        JOIN users u ON u.user_id = p.user_id
        JOIN fee_structures fs ON fs.fee_structure_id = pf.fee_structure_id
        WHERE {where}
        ORDER BY pf.due_date DESC, pf.player_fee_id DESC
        """,
        tuple(params + scope_params),
    ) or []
    for r in rows:
        r["balance"] = _to_decimal(r["amount_due"]) - _to_decimal(r["amount_paid"]) - _to_decimal(r["discount_amount"])
    return rows


def _update_fee_status_after_payment(player_fee_id: int, amount_paid_delta: Decimal) -> None:
    """Recalculate amount_paid and status for a player_fee."""
    fee = execute_query(
        "SELECT amount_due, amount_paid, discount_amount FROM player_fees WHERE player_fee_id = %s",
        (player_fee_id,), fetch_one=True,
    )
    if not fee:
        return
    new_paid = _to_decimal(fee["amount_paid"]) + amount_paid_delta
    due = _to_decimal(fee["amount_due"])
    discount = _to_decimal(fee["discount_amount"])
    effective_due = due - discount
    if new_paid >= effective_due:
        status_val = "PAID"
    elif new_paid > 0:
        status_val = "PARTIAL"
    else:
        status_val = "PENDING"
    execute_write(
        "UPDATE player_fees SET amount_paid = %s, status = %s WHERE player_fee_id = %s",
        (new_paid, status_val, player_fee_id),
    )


# ============================================================================
# CASH AT ACADEMY
# ============================================================================

def initiate_cash_payment(data: dict, current_user: CurrentUser) -> dict:
    """Create PENDING cash payment. Accountant must confirm."""
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    player = execute_query(
        "SELECT player_id, branch_id FROM players WHERE player_id = %s",
        (data["player_id"],), fetch_one=True,
    )
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    enforce_branch_access(current_user, player["branch_id"])

    if data.get("player_fee_id"):
        get_player_fee(data["player_fee_id"], current_user)  # validates access
        _check_fee_for_payment(data["player_id"], data["player_fee_id"], data["amount"])

    ref = _gen_txn_ref("CASH")
    new_id = execute_write(
        """
        INSERT INTO payments
            (player_fee_id, player_id, amount, payment_method, payment_status, transaction_ref, notes)
        VALUES (%s, %s, %s, 'CASH', 'PENDING', %s, %s)
        """,
        (data.get("player_fee_id"), data["player_id"], data["amount"], ref, data.get("notes")),
        return_lastrowid=True,
    )
    log_action(current_user.user_id, "PAYMENT_RECORDED", "payment", new_id, player["branch_id"],
               new={"method": "CASH", "amount": data["amount"], "status": "PENDING", "ref": ref,
                    "player_fee_id": data.get("player_fee_id")})
    return get_payment(new_id, current_user)


def confirm_cash_payment(payment_id: int, data: dict, current_user: CurrentUser) -> dict:
    """Accountant confirms physical cash → PAID + fee update + audit, in ONE transaction."""
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Only Accountant / Manager can confirm cash")

    payment = get_payment(payment_id, current_user)
    if payment["payment_method"] != "CASH":
        raise HTTPException(status_code=400, detail="Only CASH payments can be confirmed this way")
    if payment["payment_status"] != "PENDING":
        raise HTTPException(status_code=400, detail=f"Payment is already {payment['payment_status']}")

    notes = data.get("notes") or payment.get("notes")
    with get_cursor() as cur:
        if payment.get("player_fee_id"):
            # Lock the fee row FIRST, then check the remaining balance under the lock (race-safe).
            _check_fee_for_payment(payment["player_id"], payment["player_fee_id"], payment["amount"], cur=cur)
        cur.execute(
            """
            UPDATE payments
            SET payment_status = 'PAID', paid_at = %s, confirmed_by = %s, notes = %s
            WHERE payment_id = %s AND payment_status = 'PENDING'
            """,
            (_now(), current_user.user_id, notes, payment_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=409, detail="Payment was already processed")
        if payment.get("player_fee_id"):
            _apply_fee_delta(cur, payment["player_fee_id"], _to_decimal(payment["amount"]))

    log_action(current_user.user_id, "CASH_CONFIRMED", "payment", payment_id, payment["branch_id"],
               old={"status": "PENDING"}, new={"status": "PAID", "amount": payment["amount"], "ref": payment["transaction_ref"]})
    notify_payment_confirmed(payment_id, payment["player_id"], payment["amount"],
                             payment["payment_method"], payment.get("transaction_ref"))
    return get_payment(payment_id, current_user)


# ============================================================================
# EASYPAISA / JAZZCASH SANDBOX
# ============================================================================

def initiate_online_payment(data: dict, current_user: CurrentUser) -> dict:
    """
    Create a PENDING online payment with unique internal transaction_ref.
    Returns checkout payload for sandbox. NEVER collects or stores MPIN.
    """
    player = execute_query(
        "SELECT player_id, branch_id FROM players WHERE player_id = %s",
        (data["player_id"],), fetch_one=True,
    )
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    # Player pays own fees, parent pays for linked child, staff for players in their branch
    if current_user.role == "COACH":
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    _assert_player_access(current_user, data["player_id"], player["branch_id"])

    method = data["payment_method"]
    prefix = "EP" if method == "EASYPAISA" else "JC"
    ref = _gen_txn_ref(prefix)
    try:  # resolve the adapter BEFORE writing anything, so a missing live gateway leaves no orphan PENDING row
        gateway = get_gateway(method)
    except GatewayError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)

    with get_cursor() as cur:
        _expire_stale_online_payments(cur)
        if data.get("player_fee_id"):
            # Lock the fee row, then check the balance MINUS what other live PENDING online payments already reserve.
            # Two parallel initiations therefore serialise here and cannot together exceed the fee balance.
            fee = _check_fee_for_payment(data["player_id"], data["player_fee_id"], data["amount"], cur=cur)
            cur.execute(
                "SELECT COALESCE(SUM(amount), 0) AS reserved FROM payments WHERE player_fee_id = %s "
                "AND payment_status = 'PENDING' AND payment_method IN ('EASYPAISA','JAZZCASH')",
                (data["player_fee_id"],),
            )
            reserved = _to_decimal(cur.fetchone()["reserved"])
            free = fee["balance"] - reserved
            if _to_decimal(data["amount"]) > free:
                raise HTTPException(
                    status_code=422,
                    detail=(f"Amount exceeds the balance still available for online payment (Rs. {max(free, Decimal('0')):,.2f}); "
                            f"Rs. {reserved:,.2f} is reserved by other pending online payments "
                            f"(they expire after {settings.ONLINE_PAYMENT_EXPIRE_MINUTES} minutes)."),
                )
        cur.execute(
            """
            INSERT INTO payments
                (player_fee_id, player_id, amount, payment_method, payment_status, transaction_ref, notes)
            VALUES (%s, %s, %s, %s, 'PENDING', %s, %s)
            """,
            (data.get("player_fee_id"), data["player_id"], data["amount"], method, ref, data.get("notes")),
        )
        new_id = cur.lastrowid
    log_action(current_user.user_id, "PAYMENT_INITIATED", "payment", new_id, player["branch_id"],
               new={"method": method, "amount": data["amount"], "status": "PENDING", "ref": ref})
    payment = get_payment(new_id, current_user)

    try:
        checkout = gateway.initiate(transaction_ref=ref, amount=_to_decimal(data["amount"]), method=method,
                                    customer_mobile=data.get("customer_mobile"))
    except GatewayError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return {"payment": payment, "sandbox_mode": gateway.is_sandbox, "checkout": checkout}


_sandbox_callback_secret = sandbox_callback_secret  # kept for older imports/tests


def process_sandbox_callback(data: dict) -> dict:
    """
    Idempotent sandbox callback verification.
    Order: signature (only if a secret is configured) -> input shape -> payment lookup
    -> replay of an already-final payment (200) -> amount check -> duplicate provider_ref (409)
    -> guarded UPDATE. A repeated callback for the same transaction never returns 409.
    """
    try:
        get_gateway("SANDBOX").verify_callback({"x-sandbox-signature": str(data.get("signature") or "")}, data)
    except GatewayError as e:
        raise HTTPException(status_code=e.status_code, detail=e.detail)
    return _apply_sandbox_callback(data)


def simulate_sandbox_payment(data: dict, current_user: CurrentUser) -> dict:
    """Demo helper behind the "Simulate success" button. It exists ONLY while DEBUG=true and the gateway is the sandbox.

    The public webhook (process_sandbox_callback) stays closed without SANDBOX_CALLBACK_SECRET; this authenticated
    path lets a logged-in user who may pay for that player settle THEIR OWN pending sandbox payment in local demos.
    With DEBUG=false it answers 404, as if the route did not exist."""
    if not settings.DEBUG or str(settings.PAYMENT_GATEWAY_MODE).lower() != "sandbox":
        raise HTTPException(status_code=404, detail="Not found")
    if current_user.role == "COACH":
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    ref = str(data.get("transaction_ref") or "").strip()
    payment = execute_query(
        "SELECT pay.*, p.branch_id FROM payments pay JOIN players p ON p.player_id = pay.player_id "
        "WHERE pay.transaction_ref = %s", (ref,), fetch_one=True)
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found for transaction_ref")
    _assert_player_access(current_user, payment["player_id"], payment["branch_id"])
    if payment["payment_method"] not in ("EASYPAISA", "JAZZCASH"):
        raise HTTPException(status_code=400, detail="Only online (Easypaisa / JazzCash) payments can be simulated")
    return _apply_sandbox_callback({
        "transaction_ref": ref,
        "provider_ref": "SBX-" + secrets.token_hex(8).upper(),
        "status": str(data.get("status") or "SUCCESS").upper(),
        "amount": payment["amount"],
    })


def _apply_sandbox_callback(data: dict) -> dict:
    """Everything after authentication: validate input, idempotent state change, notifications."""
    ref = str(data.get("transaction_ref") or "").strip()
    if not ref:
        raise HTTPException(status_code=400, detail="transaction_ref is required")

    cb_status = str(data.get("status") or "").strip().upper()
    if cb_status not in ("SUCCESS", "FAILED", "CANCELLED"):
        raise HTTPException(status_code=400, detail="Invalid callback status")

    provider_ref = str(data.get("provider_ref") or "").strip()
    if not provider_ref:
        raise HTTPException(status_code=400, detail="provider_ref is required")
    if len(provider_ref) > 150:
        raise HTTPException(status_code=400, detail="provider_ref is too long (max 150 characters)")

    raw_amount = data.get("amount")
    try:
        cb_amount = Decimal(str(raw_amount)) if raw_amount is not None else None
    except (InvalidOperation, ValueError, TypeError):
        cb_amount = None
    if cb_amount is None or not cb_amount.is_finite() or cb_amount <= 0:
        raise HTTPException(status_code=400, detail="amount must be a positive number")

    payment = execute_query(
        """SELECT pay.*, p.branch_id FROM payments pay JOIN players p ON p.player_id = pay.player_id
           WHERE pay.transaction_ref = %s""", (ref,), fetch_one=True
    )
    if not payment:
        raise HTTPException(status_code=404, detail="Payment not found for transaction_ref")

    final_states = ("PAID", "REFUNDED", "CANCELLED", "FAILED")

    def _already(status: str) -> dict:
        return {
            "message": "Already processed",
            "payment_id": payment["payment_id"],
            "payment_status": status,
            "transaction_ref": ref,
        }

    # Replay: an already-final payment is answered with 200 before any amount/provider_ref check.
    if payment["payment_status"] in final_states:
        if cb_status == "SUCCESS" and payment["payment_status"] in ("CANCELLED", "FAILED"):
            # Money may have left the payer after we gave up (expired/failed): leave a trail for reconciliation.
            log_action(None, "ONLINE_PAYMENT_LATE_SUCCESS", "payment", payment["payment_id"], payment["branch_id"],
                       old={"status": payment["payment_status"]}, new={"provider_ref": provider_ref, "ref": ref})
        return _already(payment["payment_status"])

    if payment["payment_status"] != "PENDING":
        raise HTTPException(status_code=400, detail=f"Cannot process status {payment['payment_status']}")

    if cb_amount != _to_decimal(payment["amount"]):
        raise HTTPException(
            status_code=400,
            detail=f"Amount mismatch: expected {payment['amount']}, got {cb_amount}",
        )

    dup = execute_query(
        "SELECT payment_id FROM payments WHERE provider_ref = %s AND payment_id <> %s LIMIT 1",
        (provider_ref, payment["payment_id"]), fetch_one=True,
    )
    if dup:
        raise HTTPException(status_code=409, detail="provider_ref already used by another payment")

    status_out = "PAID" if cb_status == "SUCCESS" else cb_status
    updated = False
    overpay_rejected = False
    try:
        with get_cursor() as cur:
            if cb_status == "SUCCESS" and payment.get("player_fee_id"):
                # Lock the fee row FIRST; the remaining balance is then checked and applied under the same lock,
                # so simultaneous callbacks (or a cash confirmation) can never push amount_paid above the fee.
                cur.execute(
                    "SELECT amount_due, amount_paid, discount_amount FROM player_fees WHERE player_fee_id = %s FOR UPDATE",
                    (payment["player_fee_id"],),
                )
                fee = cur.fetchone()
                if fee:
                    balance = (_to_decimal(fee["amount_due"]) - _to_decimal(fee["amount_paid"])
                               - _to_decimal(fee["discount_amount"]))
                    if _to_decimal(payment["amount"]) > balance:
                        overpay_rejected = True
                        status_out = "FAILED"
            if overpay_rejected:
                cur.execute(
                    "UPDATE payments SET payment_status = 'FAILED', provider_ref = %s, "
                    "notes = CONCAT(COALESCE(CONCAT(notes, ' | '), ''), "
                    "'Provider reported SUCCESS but the fee was already settled: return the money to the payer manually') "
                    "WHERE payment_id = %s AND payment_status = 'PENDING'",
                    (provider_ref, payment["payment_id"]),
                )
            elif cb_status == "SUCCESS":
                cur.execute(
                    """
                    UPDATE payments
                    SET payment_status = 'PAID', provider_ref = %s, paid_at = %s
                    WHERE payment_id = %s AND payment_status = 'PENDING'
                    """,
                    (provider_ref, _now(), payment["payment_id"]),
                )
            else:
                cur.execute(
                    "UPDATE payments SET payment_status = %s, provider_ref = %s "
                    "WHERE payment_id = %s AND payment_status = 'PENDING'",
                    (status_out, provider_ref, payment["payment_id"]),
                )
            updated = cur.rowcount == 1
            if updated and cb_status == "SUCCESS" and not overpay_rejected and payment.get("player_fee_id"):
                _apply_fee_delta(cur, payment["player_fee_id"], _to_decimal(payment["amount"]))
    except MySQLError as e:
        if getattr(e, "errno", None) == 1062:  # UNIQUE(provider_ref): another payment won the race
            raise HTTPException(status_code=409, detail="provider_ref already used by another payment")
        raise

    if not updated:
        # Lost a race with an identical concurrent callback: report the final state, not a 409.
        latest = execute_query(
            "SELECT payment_status FROM payments WHERE payment_id = %s",
            (payment["payment_id"],), fetch_one=True,
        )
        return _already((latest or {}).get("payment_status", "PAID"))

    log_action(None, "ONLINE_PAYMENT_" + ("OVERPAY_REJECTED" if overpay_rejected else status_out), "payment",
               payment["payment_id"], payment["branch_id"],
               old={"status": "PENDING"}, new={"status": status_out, "provider_ref": provider_ref, "ref": ref})
    if status_out == "PAID":
        notify_payment_confirmed(payment["payment_id"], payment["player_id"], payment["amount"],
                                 payment.get("payment_method") or "ONLINE", ref)
    else:
        notify_payment_failed(payment["payment_id"], payment["player_id"], payment["amount"], status_out, ref)

    if overpay_rejected:
        return {
            "message": "Fee already settled: payment marked FAILED and must be returned to the payer",
            "payment_id": payment["payment_id"],
            "payment_status": "FAILED",
            "transaction_ref": ref,
        }
    return {
        "message": f"Sandbox callback processed: {status_out}",
        "payment_id": payment["payment_id"],
        "payment_status": status_out,
        "transaction_ref": ref,
    }


# ============================================================================
# PAYMENTS LIST / GET / RECEIPT
# ============================================================================

def get_payment(payment_id: int, current_user: CurrentUser) -> dict:
    row = execute_query(
        """
        SELECT pay.*, u.full_name AS player_name, cu.full_name AS confirmed_by_name, p.branch_id,
               eo.order_id AS linked_order_id, fs.name AS linked_fee_name,
               CASE
                 WHEN eo.order_id IS NOT NULL THEN CONCAT('Equipment order #', eo.order_id)
                 WHEN fs.name IS NOT NULL THEN CONCAT('Fee: ', fs.name)
                 ELSE 'Unlinked payment'
               END AS linked_to
        FROM payments pay
        JOIN players p ON p.player_id = pay.player_id
        JOIN users u ON u.user_id = p.user_id
        LEFT JOIN users cu ON cu.user_id = pay.confirmed_by
        LEFT JOIN equipment_orders eo ON eo.payment_id = pay.payment_id
        LEFT JOIN player_fees pfx ON pfx.player_fee_id = pay.player_fee_id
        LEFT JOIN fee_structures fs ON fs.fee_structure_id = pfx.fee_structure_id
        WHERE pay.payment_id = %s
        """,
        (payment_id,), fetch_one=True,
    )
    if not row:
        raise HTTPException(status_code=404, detail="Payment not found")
    _assert_player_access(current_user, row["player_id"], row["branch_id"])
    return row


def list_payments(
    current_user: CurrentUser,
    branch_id: Optional[int] = None,
    payment_status: Optional[str] = None,
    payment_method: Optional[str] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
) -> List[dict]:
    _deny_coach(current_user)
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["1=1"], []
    if effective is not None:
        conditions.append("p.branch_id = %s")
        params.append(effective)
    if payment_status:
        conditions.append("pay.payment_status = %s")
        params.append(payment_status)
    if payment_method:
        conditions.append("pay.payment_method = %s")
        params.append(payment_method)
    if from_date:
        conditions.append("DATE(pay.created_at) >= %s")
        params.append(from_date)
    if to_date:
        conditions.append("DATE(pay.created_at) <= %s")
        params.append(to_date)
    scope_sql, scope_params = _player_scope_sql(current_user)
    where = " AND ".join(conditions) + scope_sql
    return execute_query(
        f"""
        SELECT pay.*, u.full_name AS player_name, cu.full_name AS confirmed_by_name, p.branch_id,
               eo.order_id AS linked_order_id, fs.name AS linked_fee_name,
               CASE
                 WHEN eo.order_id IS NOT NULL THEN CONCAT('Equipment order #', eo.order_id)
                 WHEN fs.name IS NOT NULL THEN CONCAT('Fee: ', fs.name)
                 ELSE 'Unlinked payment'
               END AS linked_to
        FROM payments pay
        JOIN players p ON p.player_id = pay.player_id
        JOIN users u ON u.user_id = p.user_id
        LEFT JOIN users cu ON cu.user_id = pay.confirmed_by
        LEFT JOIN equipment_orders eo ON eo.payment_id = pay.payment_id
        LEFT JOIN player_fees pfx ON pfx.player_fee_id = pay.player_fee_id
        LEFT JOIN fee_structures fs ON fs.fee_structure_id = pfx.fee_structure_id
        WHERE {where}
        ORDER BY pay.created_at DESC, pay.payment_id DESC
        """,
        tuple(params + scope_params),
    ) or []


def get_receipt(payment_id: int, current_user: CurrentUser) -> dict:
    payment = get_payment(payment_id, current_user)
    if payment["payment_status"] != "PAID":
        raise HTTPException(status_code=400, detail="Receipt only available for PAID payments")

    branch_name = None
    fee_desc = None
    player = execute_query(
        """
        SELECT p.player_id, p.branch_id, u.full_name, b.name AS branch_name
        FROM players p
        JOIN users u ON u.user_id = p.user_id
        JOIN branches b ON b.branch_id = p.branch_id
        WHERE p.player_id = %s
        """,
        (payment["player_id"],), fetch_one=True,
    )
    if player:
        branch_name = player.get("branch_name")
    if payment.get("player_fee_id"):
        fee = execute_query(
            """
            SELECT fs.name, fs.fee_type FROM player_fees pf
            JOIN fee_structures fs ON fs.fee_structure_id = pf.fee_structure_id
            WHERE pf.player_fee_id = %s
            """,
            (payment["player_fee_id"],), fetch_one=True,
        )
        if fee:
            fee_desc = f"{fee['name']} ({fee['fee_type']})"

    return {
        "receipt_number": f"RCP-{payment['transaction_ref']}",
        "payment_id": payment["payment_id"],
        "transaction_ref": payment["transaction_ref"],
        "academy_name": "Shayan Cricket Academy",
        "branch_name": branch_name,
        "player_name": payment.get("player_name") or (player["full_name"] if player else "—"),
        "player_id": payment["player_id"],
        "amount": payment["amount"],
        "payment_method": payment["payment_method"],
        "payment_status": payment["payment_status"],
        "paid_at": payment.get("paid_at"),
        "fee_description": fee_desc,
        "confirmed_by_name": payment.get("confirmed_by_name"),
        "issued_at": _now(),
    }


# ============================================================================
# REFUNDS (approval-based)
# ============================================================================

def request_refund(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    payment = get_payment(data["payment_id"], current_user)
    if payment["payment_status"] not in ("PAID",):
        raise HTTPException(status_code=400, detail="Can only refund PAID payments")
    if _to_decimal(data["amount"]) > _to_decimal(payment["amount"]):
        raise HTTPException(status_code=422, detail="Refund amount exceeds payment amount")

    # Lock the payment row, then check the refund total and insert in ONE transaction: two parallel requests can no longer
    # both pass the "total refunds <= payment" check and together refund more than was paid.
    with get_cursor() as cur:
        cur.execute("SELECT amount, payment_status FROM payments WHERE payment_id = %s FOR UPDATE", (data["payment_id"],))
        locked = cur.fetchone()
        if not locked or locked["payment_status"] != "PAID":
            raise HTTPException(status_code=400, detail="Can only refund PAID payments")
        cur.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM refunds WHERE payment_id = %s AND status IN ('REQUESTED', 'APPROVED', 'PROCESSED')",
            (data["payment_id"],),
        )
        already = _to_decimal(cur.fetchone()["total"])
        if already + _to_decimal(data["amount"]) > _to_decimal(locked["amount"]):
            raise HTTPException(status_code=422, detail="Total refunds would exceed payment amount")
        cur.execute(
            "INSERT INTO refunds (payment_id, amount, reason, status, requested_by) VALUES (%s, %s, %s, 'REQUESTED', %s)",
            (data["payment_id"], data["amount"], data["reason"], current_user.user_id),
        )
        new_id = cur.lastrowid
    log_action(current_user.user_id, "REFUND_REQUESTED", "refund", new_id, payment["branch_id"],
               new={"payment_id": data["payment_id"], "amount": data["amount"], "reason": data["reason"]})
    return get_refund(new_id, current_user)


def get_refund(refund_id: int, current_user: CurrentUser) -> dict:
    row = execute_query(
        """
        SELECT r.*, ru.full_name AS requester_name, au.full_name AS approver_name,
               u.full_name AS player_name, pay.player_id, p.branch_id
        FROM refunds r
        JOIN payments pay ON pay.payment_id = r.payment_id
        JOIN players p ON p.player_id = pay.player_id
        JOIN users u ON u.user_id = p.user_id
        JOIN users ru ON ru.user_id = r.requested_by
        LEFT JOIN users au ON au.user_id = r.approved_by
        WHERE r.refund_id = %s
        """,
        (refund_id,), fetch_one=True,
    )
    if not row:
        raise HTTPException(status_code=404, detail="Refund not found")
    if current_user.role != "OWNER":
        enforce_branch_access(current_user, row["branch_id"])
    return row


def list_refunds(
    current_user: CurrentUser,
    branch_id: Optional[int] = None,
    status_filter: Optional[str] = None,
) -> List[dict]:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["1=1"], []
    if effective is not None:
        conditions.append("p.branch_id = %s")
        params.append(effective)
    if status_filter:
        conditions.append("r.status = %s")
        params.append(status_filter)
    where = " AND ".join(conditions)
    return execute_query(
        f"""
        SELECT r.*, ru.full_name AS requester_name, au.full_name AS approver_name,
               u.full_name AS player_name
        FROM refunds r
        JOIN payments pay ON pay.payment_id = r.payment_id
        JOIN players p ON p.player_id = pay.player_id
        JOIN users u ON u.user_id = p.user_id
        JOIN users ru ON ru.user_id = r.requested_by
        LEFT JOIN users au ON au.user_id = r.approved_by
        WHERE {where}
        ORDER BY r.created_at DESC
        """,
        tuple(params),
    ) or []


def process_refund(refund_id: int, data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Only Owner or Branch Manager can approve/reject refunds")

    refund = get_refund(refund_id, current_user)
    if refund["status"] != "REQUESTED":
        raise HTTPException(status_code=400, detail=f"Refund is already {refund['status']}")

    if data["action"] == "REJECT":
        if not execute_write(
            "UPDATE refunds SET status = 'REJECTED', approved_by = %s, processed_at = %s WHERE refund_id = %s AND status = 'REQUESTED'",
            (current_user.user_id, _now(), refund_id),
        ):
            raise HTTPException(status_code=409, detail="Refund was already handled")
        log_action(current_user.user_id, "REFUND_REJECTED", "refund", refund_id, refund["branch_id"],
                   old={"status": "REQUESTED"}, new={"status": "REJECTED", "notes": data.get("notes")})
        notify_refund_decided(refund_id, refund["payment_id"], refund["amount"], False, data.get("notes"))
        return get_refund(refund_id, current_user)

    # APPROVE → PROCESSED  (refund row + payment status + fee reversal in ONE transaction)
    with get_cursor() as cur:
        # Lock order: payment row first (same as request_refund / cash confirm), then the refund row.
        cur.execute("SELECT amount, player_fee_id FROM payments WHERE payment_id = %s FOR UPDATE", (refund["payment_id"],))
        pay = cur.fetchone()
        cur.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM refunds WHERE payment_id = %s AND status = 'PROCESSED'",
            (refund["payment_id"],),
        )
        if pay and _to_decimal(cur.fetchone()["total"]) + _to_decimal(refund["amount"]) > _to_decimal(pay["amount"]):
            raise HTTPException(status_code=409, detail="Approving this refund would refund more than the payment amount")
        cur.execute(
            """
            UPDATE refunds SET status = 'PROCESSED', approved_by = %s, processed_at = %s
            WHERE refund_id = %s AND status = 'REQUESTED'
            """,
            (current_user.user_id, _now(), refund_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=409, detail="Refund was already handled")
        cur.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM refunds WHERE payment_id = %s AND status = 'PROCESSED'",
            (refund["payment_id"],),
        )
        total = _to_decimal(cur.fetchone()["total"])  # includes this refund (same transaction)
        if pay and total >= _to_decimal(pay["amount"]):
            cur.execute("UPDATE payments SET payment_status = 'REFUNDED' WHERE payment_id = %s", (refund["payment_id"],))
        if pay and pay.get("player_fee_id"):
            _apply_fee_delta(cur, pay["player_fee_id"], -_to_decimal(refund["amount"]))

    log_action(current_user.user_id, "REFUND_PROCESSED", "refund", refund_id, refund["branch_id"],
               old={"status": "REQUESTED"},
               new={"status": "PROCESSED", "amount": refund["amount"], "payment_id": refund["payment_id"]})
    notify_refund_decided(refund_id, refund["payment_id"], refund["amount"], True, data.get("notes"))
    return get_refund(refund_id, current_user)


# ============================================================================
# INVENTORY
# ============================================================================

def list_inventory(current_user: CurrentUser, branch_id: Optional[int] = None) -> List[dict]:
    _deny_coach(current_user)
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["i.is_active = TRUE"], []
    if effective is not None:
        conditions.append("i.branch_id = %s")
        params.append(effective)
    where = " AND ".join(conditions)
    rows = execute_query(
        f"""
        SELECT i.*, b.name AS branch_name
        FROM inventory_items i
        JOIN branches b ON b.branch_id = i.branch_id
        WHERE {where}
        ORDER BY i.category, i.name
        """,
        tuple(params),
    ) or []
    for r in rows:
        r["low_stock"] = r["stock_quantity"] <= r["reorder_level"]
    return rows


def create_inventory_item(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    enforce_branch_access(current_user, data["branch_id"])
    new_id = execute_write(
        """
        INSERT INTO inventory_items
            (branch_id, name, category, sku, unit_price, stock_quantity, reorder_level, is_active)
        VALUES (%s, %s, %s, %s, %s, %s, %s, TRUE)
        """,
        (
            data["branch_id"], data["name"], data["category"], data.get("sku"),
            data["unit_price"], data.get("stock_quantity", 0), data.get("reorder_level", 5),
        ),
        return_lastrowid=True,
    )
    log_action(current_user.user_id, "INVENTORY_ITEM_CREATED", "inventory_item", new_id, data["branch_id"],
               new={"name": data["name"], "stock": data.get("stock_quantity", 0), "price": data["unit_price"]})
    rows = list_inventory(current_user, data["branch_id"])
    return next((r for r in rows if r["item_id"] == new_id), {"item_id": new_id})


def update_inventory_item(item_id: int, data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    item = execute_query("SELECT * FROM inventory_items WHERE item_id = %s", (item_id,), fetch_one=True)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    enforce_branch_access(current_user, item["branch_id"])
    fields, vals = [], []
    for k in ("name", "unit_price", "stock_quantity", "reorder_level", "is_active"):
        if k in data and data[k] is not None:
            fields.append(f"{k} = %s")
            vals.append(data[k])
    if fields:
        vals.append(item_id)
        execute_write(f"UPDATE inventory_items SET {', '.join(fields)} WHERE item_id = %s", tuple(vals))
        changed = {k: data[k] for k in data if data[k] is not None}
        log_action(current_user.user_id, "INVENTORY_UPDATED", "inventory_item", item_id, item["branch_id"],
                   old={k: item.get(k) for k in changed}, new=changed)
    rows = list_inventory(current_user, item["branch_id"])
    return next((r for r in rows if r["item_id"] == item_id), item)


# ============================================================================
# EQUIPMENT ORDERS (COD)
# ============================================================================

def create_equipment_order(data: dict, current_user: CurrentUser) -> dict:
    """
    Create order with order_status=PENDING, payment_status=PENDING.
    Stock is NOT deducted until COD collection / delivery confirmation.
    """
    player = execute_query(
        "SELECT player_id, branch_id FROM players WHERE player_id = %s",
        (data["player_id"],), fetch_one=True,
    )
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    if current_user.role == "COACH":
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    # PLAYER: self only · PARENT: linked child only · staff: own branch
    _assert_player_access(current_user, data["player_id"], player["branch_id"])
    if player["branch_id"] != data["branch_id"]:
        raise HTTPException(status_code=400, detail="Order branch must match the player's branch")
    if not data.get("items"):
        raise HTTPException(status_code=422, detail="Order needs at least one item")

    # Validate items & compute total
    total = Decimal("0.00")
    line_items = []
    seen = set()
    for li in data["items"]:
        if li["item_id"] in seen:
            raise HTTPException(status_code=422, detail="Each item may appear only once per order")
        seen.add(li["item_id"])
        item = execute_query(
            "SELECT * FROM inventory_items WHERE item_id = %s AND branch_id = %s AND is_active = TRUE",
            (li["item_id"], data["branch_id"]), fetch_one=True,
        )
        if not item:
            raise HTTPException(status_code=404, detail=f"Item {li['item_id']} not found in branch")
        if item["stock_quantity"] < li["quantity"]:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for '{item['name']}': available {item['stock_quantity']}, requested {li['quantity']}",
            )
        line_total = _to_decimal(item["unit_price"]) * li["quantity"]
        total += line_total
        line_items.append({
            "item_id": li["item_id"],
            "quantity": li["quantity"],
            "unit_price": item["unit_price"],
            "name": item["name"],
        })

    with get_cursor() as cur:
        cur.execute(
            """
            INSERT INTO equipment_orders
                (player_id, branch_id, order_status, payment_status, total_amount, payment_method, notes)
            VALUES (%s, %s, 'PENDING', 'PENDING', %s, %s, %s)
            """,
            (
                data["player_id"], data["branch_id"], total,
                data.get("payment_method", "COD"), data.get("notes"),
            ),
        )
        order_id = cur.lastrowid
        for li in line_items:
            cur.execute(
                """
                INSERT INTO order_items (order_id, item_id, quantity, unit_price)
                VALUES (%s, %s, %s, %s)
                """,
                (order_id, li["item_id"], li["quantity"], li["unit_price"]),
            )
    log_action(current_user.user_id, "ORDER_CREATED", "equipment_order", order_id, data["branch_id"],
               new={"player_id": data["player_id"], "total": total,
                    "items": [{"item": li["name"], "qty": li["quantity"]} for li in line_items]})
    return get_equipment_order(order_id, current_user)


def get_equipment_order(order_id: int, current_user: CurrentUser) -> dict:
    row = execute_query(
        """
        SELECT o.*, u.full_name AS player_name
        FROM equipment_orders o
        JOIN players p ON p.player_id = o.player_id
        JOIN users u ON u.user_id = p.user_id
        WHERE o.order_id = %s
        """,
        (order_id,), fetch_one=True,
    )
    if not row:
        raise HTTPException(status_code=404, detail="Order not found")
    _assert_player_access(current_user, row["player_id"], row["branch_id"])
    items = execute_query(
        """
        SELECT oi.*, i.name, i.category
        FROM order_items oi
        JOIN inventory_items i ON i.item_id = oi.item_id
        WHERE oi.order_id = %s
        """,
        (order_id,),
    ) or []
    row["items"] = items
    return row


def list_equipment_orders(
    current_user: CurrentUser,
    branch_id: Optional[int] = None,
    order_status: Optional[str] = None,
) -> List[dict]:
    _deny_coach(current_user)
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["1=1"], []
    if effective is not None:
        conditions.append("o.branch_id = %s")
        params.append(effective)
    if order_status:
        conditions.append("o.order_status = %s")
        params.append(order_status)
    scope_sql, scope_params = _player_scope_sql(current_user)
    where = " AND ".join(conditions) + scope_sql
    rows = execute_query(
        f"""
        SELECT o.*, u.full_name AS player_name
        FROM equipment_orders o
        JOIN players p ON p.player_id = o.player_id
        JOIN users u ON u.user_id = p.user_id
        WHERE {where}
        ORDER BY o.ordered_at DESC, o.order_id DESC
        """,
        tuple(params + scope_params),
    ) or []
    for r in rows:
        r["items"] = execute_query(
            """SELECT oi.item_id, oi.quantity, oi.unit_price, i.name FROM order_items oi
               JOIN inventory_items i ON i.item_id = oi.item_id WHERE oi.order_id = %s""",
            (r["order_id"],),
        ) or []
    return rows


def update_order_status(order_id: int, data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    order = get_equipment_order(order_id, current_user)
    new_status = data["order_status"]
    if order["order_status"] in ("DELIVERED", "CANCELLED"):
        raise HTTPException(status_code=409, detail=f"Order is already {order['order_status']} and can no longer change")
    if new_status == "DELIVERED":
        raise HTTPException(status_code=400, detail="Use 'Collect COD' to deliver an order - it records payment and deducts stock")
    if new_status == "CANCELLED" and order["payment_status"] == "PAID":
        raise HTTPException(status_code=400, detail="A paid order cannot be cancelled; request a refund instead")
    # One conditional UPDATE: a COD collection / cancellation that wins the race cannot be overwritten afterwards
    # (e.g. a PAID + DELIVERED order silently turned into CANCELLED).
    if not execute_write(
        """
        UPDATE equipment_orders SET order_status = %s
        WHERE order_id = %s AND order_status NOT IN ('DELIVERED', 'CANCELLED')
          AND NOT (%s = 'CANCELLED' AND payment_status = 'PAID')
        """,
        (new_status, order_id, new_status),
    ):
        raise HTTPException(status_code=409, detail="Order was changed by someone else (delivered, paid or cancelled). Reload it.")
    log_action(current_user.user_id, "ORDER_STATUS_CHANGED", "equipment_order", order_id, order["branch_id"],
               old={"status": order["order_status"]}, new={"status": new_status})
    return get_equipment_order(order_id, current_user)


def collect_cod_payment(order_id: int, data: dict, current_user: CurrentUser) -> dict:
    """
    COD cash collected on delivery:
    - payment_status → PAID
    - order_status → DELIVERED (if not already)
    - Atomic stock deduction
    - Creates a linked PAID payment record
    """
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    order = get_equipment_order(order_id, current_user)
    if order["payment_method"] != "COD":
        raise HTTPException(status_code=400, detail="Only COD orders use this endpoint")
    if order["payment_status"] == "PAID":
        raise HTTPException(status_code=400, detail="Payment already collected")
    if order["order_status"] == "CANCELLED":
        raise HTTPException(status_code=400, detail="Order is cancelled")

    ref = _gen_txn_ref("COD")
    now = _now()

    with get_cursor() as cur:
        # Re-check inside the transaction so a double click cannot collect twice
        cur.execute("SELECT payment_status, order_status FROM equipment_orders WHERE order_id = %s FOR UPDATE", (order_id,))
        cur_state = cur.fetchone()
        if cur_state["payment_status"] == "PAID" or cur_state["order_status"] == "CANCELLED":
            raise HTTPException(status_code=409, detail="Order was already processed")

        # 1. Create PAID payment
        cur.execute(
            """
            INSERT INTO payments
                (player_id, amount, payment_method, payment_status, transaction_ref, paid_at, confirmed_by, notes)
            VALUES (%s, %s, 'COD', 'PAID', %s, %s, %s, %s)
            """,
            (
                order["player_id"], order["total_amount"], ref, now,
                current_user.user_id, data.get("notes") or "COD collected on delivery",
            ),
        )
        payment_id = cur.lastrowid

        # 2. Update order
        cur.execute(
            """
            UPDATE equipment_orders
            SET payment_status = 'PAID', order_status = 'DELIVERED',
                payment_id = %s, delivered_at = %s
            WHERE order_id = %s
            """,
            (payment_id, now, order_id),
        )

        # 3. Atomic stock deduction per line item
        cur.execute("SELECT item_id, quantity FROM order_items WHERE order_id = %s", (order_id,))
        for li in cur.fetchall():
            cur.execute(
                """
                UPDATE inventory_items
                SET stock_quantity = stock_quantity - %s
                WHERE item_id = %s AND stock_quantity >= %s
                """,
                (li["quantity"], li["item_id"], li["quantity"]),
            )
            if cur.rowcount == 0:
                raise HTTPException(
                    status_code=409,
                    detail=f"Not enough stock left for item_id={li['item_id']}. Nothing was collected.",
                )

    log_action(current_user.user_id, "COD_COLLECTED", "equipment_order", order_id, order["branch_id"],
               old={"payment_status": "PENDING", "order_status": order["order_status"]},
               new={"payment_status": "PAID", "order_status": "DELIVERED", "payment_id": payment_id,
                    "ref": ref, "amount": order["total_amount"]})
    notify_payment_confirmed(payment_id, order["player_id"], order["total_amount"], "COD", ref)
    return get_equipment_order(order_id, current_user)


# ============================================================================
# RECONCILIATION
# ============================================================================

def reconciliation_report(
    current_user: CurrentUser,
    from_date: date,
    to_date: date,
    branch_id: Optional[int] = None,
) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    if from_date > to_date:
        raise HTTPException(status_code=422, detail="from_date must not be after to_date")
    effective = get_effective_branch_id(current_user, branch_id)

    conditions = [
        "pay.payment_status IN ('PAID', 'REFUNDED')",  # refunded payments were collected first; refunds are deducted below
        "DATE(pay.paid_at) >= %s",
        "DATE(pay.paid_at) <= %s",
    ]
    params: list = [from_date, to_date]
    if effective is not None:
        conditions.append("p.branch_id = %s")
        params.append(effective)
    where = " AND ".join(conditions)

    # Totals by method
    method_rows = execute_query(
        f"""
        SELECT pay.payment_method, COALESCE(SUM(pay.amount), 0) AS total, COUNT(*) AS cnt
        FROM payments pay
        JOIN players p ON p.player_id = pay.player_id
        WHERE {where}
        GROUP BY pay.payment_method
        """,
        tuple(params),
    ) or []
    by_method = {r["payment_method"]: {"total": _to_decimal(r["total"]), "count": r["cnt"]} for r in method_rows}

    def _m(method: str) -> Decimal:
        return by_method.get(method, {}).get("total", Decimal("0.00"))

    # Refunds in period
    refund_conditions = [
        "r.status = 'PROCESSED'",
        "DATE(r.processed_at) >= %s",
        "DATE(r.processed_at) <= %s",
    ]
    refund_params: list = [from_date, to_date]
    if effective is not None:
        refund_conditions.append("p.branch_id = %s")
        refund_params.append(effective)
    refund_where = " AND ".join(refund_conditions)
    refund_row = execute_query(
        f"""
        SELECT COALESCE(SUM(r.amount), 0) AS total
        FROM refunds r
        JOIN payments pay ON pay.payment_id = r.payment_id
        JOIN players p ON p.player_id = pay.player_id
        WHERE {refund_where}
        """,
        tuple(refund_params),
        fetch_one=True,
    )
    total_refunds = _to_decimal(refund_row["total"]) if refund_row else Decimal("0.00")

    # Pending cash
    pending_conditions = ["pay.payment_method = 'CASH'", "pay.payment_status = 'PENDING'"]
    pending_params: list = []
    if effective is not None:
        pending_conditions.append("p.branch_id = %s")
        pending_params.append(effective)
    pending_where = " AND ".join(pending_conditions)
    pending = execute_query(
        f"""
        SELECT COUNT(*) AS cnt, COALESCE(SUM(pay.amount), 0) AS total
        FROM payments pay
        JOIN players p ON p.player_id = pay.player_id
        WHERE {pending_where}
        """,
        tuple(pending_params),
        fetch_one=True,
    )

    # Daily breakdown
    daily = execute_query(
        f"""
        SELECT DATE(pay.paid_at) AS day, pay.payment_method,
               COALESCE(SUM(pay.amount), 0) AS total, COUNT(*) AS cnt
        FROM payments pay
        JOIN players p ON p.player_id = pay.player_id
        WHERE {where}
        GROUP BY DATE(pay.paid_at), pay.payment_method
        ORDER BY day, pay.payment_method
        """,
        tuple(params),
    ) or []

    cash = _m("CASH")
    ep = _m("EASYPAISA")
    jc = _m("JAZZCASH")
    cod = _m("COD")
    gross = cash + ep + jc + cod
    net = gross - total_refunds

    return {
        "branch_id": effective,
        "from_date": from_date,
        "to_date": to_date,
        "total_cash_confirmed": cash,
        "total_easypaisa": ep,
        "total_jazzcash": jc,
        "total_cod_collected": cod,
        "gross_collected": gross,
        "total_refunds": total_refunds,
        "net_collected": net,
        "pending_cash_count": pending["cnt"] if pending else 0,
        "pending_cash_amount": _to_decimal(pending["total"]) if pending else Decimal("0.00"),
        "payment_count_by_method": {k: v["count"] for k, v in by_method.items()},
        "daily_breakdown": daily,
    }
