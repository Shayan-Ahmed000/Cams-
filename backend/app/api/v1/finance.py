"""
Finance API Routes
Fees, Payments, Cash confirm, Online sandbox, Refunds, Receipts, Reconciliation, Inventory, COD Orders
"""

from datetime import date
from typing import Annotated, Optional
from fastapi import Header, APIRouter, Depends, Query

from app.core.deps import get_current_user, require_roles
from app.schemas.auth import CurrentUser
from app.schemas.finance import (
    FeeStructureCreate,
    PlayerFeeCreate,
    CashPaymentCreate,
    CashConfirmRequest,
    OnlinePaymentCreate,
    PaymentCallbackSandbox,
    SimulateSandboxRequest,
    RefundRequest,
    RefundAction,
    InventoryItemCreate,
    InventoryItemUpdate,
    EquipmentOrderCreate,
    OrderStatusUpdate,
    CODCollectRequest,
)
from app.services import finance_service as svc
from app.core.tz import today_local

router = APIRouter(prefix="/finance", tags=["Finance & Inventory"])


# ── Fee Structures ──────────────────────────────────────────────────────────

@router.get("/fee-structures")
def list_fee_structures(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
):
    return svc.list_fee_structures(current_user, branch_id)


@router.post("/fee-structures", status_code=201)
def create_fee_structure(
    body: FeeStructureCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
):
    return svc.create_fee_structure(body.model_dump(), current_user)


# ── Player Fees ─────────────────────────────────────────────────────────────

@router.get("/player-fees")
def list_player_fees(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
    player_id: Optional[int] = None,
    status: Optional[str] = None,
):
    return svc.list_player_fees(current_user, branch_id, player_id, status_filter=status)


@router.post("/player-fees", status_code=201)
def assign_player_fee(
    body: PlayerFeeCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
):
    return svc.assign_player_fee(body.model_dump(), current_user)


@router.get("/player-fees/{player_fee_id}")
def get_player_fee(
    player_fee_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    return svc.get_player_fee(player_fee_id, current_user)


# ── Cash at Academy ─────────────────────────────────────────────────────────

@router.post("/payments/cash", status_code=201)
def initiate_cash(
    body: CashPaymentCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
):
    """Create PENDING cash payment reference. Accountant confirms physical cash later."""
    return svc.initiate_cash_payment(body.model_dump(), current_user)


@router.post("/payments/{payment_id}/confirm-cash")
def confirm_cash(
    payment_id: int,
    body: CashConfirmRequest,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
):
    """Accountant confirms physical cash received → status PAID + receipt available."""
    return svc.confirm_cash_payment(payment_id, body.model_dump(), current_user)


# ── Easypaisa / JazzCash Sandbox ────────────────────────────────────────────

@router.post("/payments/online", status_code=201)
def initiate_online(
    body: OnlinePaymentCreate,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """
    Initiate Easypaisa or JazzCash payment (sandbox).
    Returns checkout payload. CAMS never collects or stores MPIN.
    """
    return svc.initiate_online_payment(body.model_dump(), current_user)


@router.post("/payments/callback/sandbox")
def sandbox_callback(body: PaymentCallbackSandbox, x_sandbox_signature: str | None = Header(default=None)):
    """
    Sandbox webhook simulation with optional signature secret, strict status check,
    amount verification, and idempotency. Never accepts MPIN.
    """
    payload = body.model_dump()
    if x_sandbox_signature and not payload.get("signature"):
        payload["signature"] = x_sandbox_signature
    return svc.process_sandbox_callback(payload)


@router.post("/payments/simulate-sandbox")
def simulate_sandbox(
    body: SimulateSandboxRequest,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Local demo only (404 unless DEBUG=true): the Fees page "Simulate success" button. Needs a login, no secret."""
    return svc.simulate_sandbox_payment(body.model_dump(), current_user)


# ── Payments list / detail / receipt ────────────────────────────────────────

@router.get("/payments")
def list_payments(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
    payment_status: Optional[str] = None,
    payment_method: Optional[str] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
):
    return svc.list_payments(current_user, branch_id, payment_status, payment_method, from_date, to_date)


@router.get("/payments/{payment_id}")
def get_payment(
    payment_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    return svc.get_payment(payment_id, current_user)


@router.get("/payments/{payment_id}/receipt")
def get_receipt(
    payment_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Printable receipt data for a PAID payment."""
    return svc.get_receipt(payment_id, current_user)


# ── Refunds ─────────────────────────────────────────────────────────────────

@router.post("/refunds", status_code=201)
def request_refund(
    body: RefundRequest,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
):
    return svc.request_refund(body.model_dump(), current_user)


@router.get("/refunds")
def list_refunds(
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
    branch_id: Optional[int] = None,
    status: Optional[str] = None,
):
    return svc.list_refunds(current_user, branch_id, status_filter=status)


@router.get("/refunds/{refund_id}")
def get_refund(
    refund_id: int,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
):
    return svc.get_refund(refund_id, current_user)


@router.post("/refunds/{refund_id}/action")
def process_refund(
    refund_id: int,
    body: RefundAction,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
):
    """Approve (→ PROCESSED) or Reject a refund request."""
    return svc.process_refund(refund_id, body.model_dump(), current_user)


# ── Inventory ───────────────────────────────────────────────────────────────

@router.get("/inventory")
def list_inventory(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
):
    return svc.list_inventory(current_user, branch_id)


@router.post("/inventory", status_code=201)
def create_inventory_item(
    body: InventoryItemCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
):
    return svc.create_inventory_item(body.model_dump(), current_user)


@router.patch("/inventory/{item_id}")
def update_inventory_item(
    item_id: int,
    body: InventoryItemUpdate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
):
    return svc.update_inventory_item(item_id, body.model_dump(exclude_unset=True), current_user)


# ── Equipment Orders (COD) ──────────────────────────────────────────────────

@router.post("/orders", status_code=201)
def create_order(
    body: EquipmentOrderCreate,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """
    Create equipment order. order_status=PENDING, payment_status=PENDING.
    Stock deducted only on COD collection / delivery confirmation.
    """
    return svc.create_equipment_order(body.model_dump(), current_user)


@router.get("/orders")
def list_orders(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
    order_status: Optional[str] = None,
):
    return svc.list_equipment_orders(current_user, branch_id, order_status)


@router.get("/orders/{order_id}")
def get_order(
    order_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    return svc.get_equipment_order(order_id, current_user)


@router.patch("/orders/{order_id}/status")
def update_order_status(
    order_id: int,
    body: OrderStatusUpdate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
):
    return svc.update_order_status(order_id, body.model_dump(), current_user)


@router.post("/orders/{order_id}/collect-cod")
def collect_cod(
    order_id: int,
    body: CODCollectRequest,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
):
    """
    Collect COD cash on delivery:
    - payment_status → PAID
    - order_status → DELIVERED
    - Atomic inventory stock deduction
    - Linked PAID payment record created
    """
    return svc.collect_cod_payment(order_id, body.model_dump(), current_user)


# ── Reconciliation ──────────────────────────────────────────────────────────

@router.get("/reconciliation")
def reconciliation(
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"))],
    from_date: Optional[date] = Query(None, description="Defaults to the first day of this month"),
    to_date: Optional[date] = Query(None, description="Defaults to today"),
    branch_id: Optional[int] = None,
):
    """
    Accountant reconciliation dashboard:
    Cash confirmed + Easypaisa + JazzCash + COD collected − Refunds = Net.
    Also shows pending cash awaiting confirmation.
    """
    today = today_local()
    return svc.reconciliation_report(current_user, from_date or today.replace(day=1), to_date or today, branch_id)


@router.get("/payment-integrity")
def payment_integrity(
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER"))],
    query_gateway: bool = Query(False, description="Also ask the payment provider about PENDING online payments"),
):
    """OWNER only, read-only drift check (payments vs refunds vs fees vs orders). Repairs: scripts/reconcile_payments.py --fix."""
    from app.services.reconciliation_service import run_reconciliation
    return run_reconciliation(fix=False, query_gateway=query_gateway)
