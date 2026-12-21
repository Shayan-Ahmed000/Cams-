"""
Finance, Fees, Payments, Inventory Pydantic schemas
"""

from datetime import date, datetime, timedelta
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator, model_validator
from decimal import Decimal

from app.utils.validators import validate_entity_name
from app.core.tz import today_local

MAX_AMOUNT = Decimal("10000000")   # Rs. 1 crore: sanity ceiling for any single amount


# ---------------------------------------------------------------------------
# Fee Structures
# ---------------------------------------------------------------------------

class FeeStructureCreate(BaseModel):
    branch_id: int
    name: str = Field(..., max_length=100)
    fee_type: str = Field(..., pattern="^(MONTHLY|ADMISSION|REGISTRATION|TOURNAMENT|EQUIPMENT|OTHER)$")
    amount: Decimal = Field(..., gt=0, le=MAX_AMOUNT, decimal_places=2)
    age_group_id: Optional[int] = None
    effective_from: date
    effective_to: Optional[date] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return validate_entity_name(v, max_len=100)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.effective_from.year < 2020:
            raise ValueError("effective_from is too far in the past.")
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("effective_to cannot be before effective_from.")
        return self


class FeeStructureOut(BaseModel):
    fee_structure_id: int
    branch_id: int
    name: str
    fee_type: str
    amount: Decimal
    age_group_id: Optional[int] = None
    is_active: bool
    effective_from: date
    effective_to: Optional[date] = None
    branch_name: Optional[str] = None
    age_group_name: Optional[str] = None


# ---------------------------------------------------------------------------
# Player Fees
# ---------------------------------------------------------------------------

class PlayerFeeCreate(BaseModel):
    player_id: int
    fee_structure_id: int
    due_date: date
    amount_due: Optional[Decimal] = Field(None, gt=0, le=MAX_AMOUNT, decimal_places=2)  # defaults to structure amount
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0, le=MAX_AMOUNT, decimal_places=2)
    notes: Optional[str] = Field(None, max_length=500)

    @field_validator("due_date")
    @classmethod
    def validate_due_date(cls, v: date) -> date:
        if v.year < 2020 or v > today_local() + timedelta(days=5 * 366):
            raise ValueError("Due date is out of the acceptable range.")
        return v


class PlayerFeeOut(BaseModel):
    player_fee_id: int
    player_id: int
    fee_structure_id: int
    due_date: date
    amount_due: Decimal
    amount_paid: Decimal
    discount_amount: Decimal
    status: str
    notes: Optional[str] = None
    player_name: Optional[str] = None
    fee_name: Optional[str] = None
    fee_type: Optional[str] = None
    balance: Optional[Decimal] = None


# ---------------------------------------------------------------------------
# Payments
# ---------------------------------------------------------------------------

class CashPaymentCreate(BaseModel):
    """Initiate a cash-at-academy payment (status = PENDING until accountant confirms)."""
    player_id: int
    player_fee_id: Optional[int] = None
    amount: Decimal = Field(..., gt=0, le=MAX_AMOUNT, decimal_places=2)
    notes: Optional[str] = Field(None, max_length=500)


class CashConfirmRequest(BaseModel):
    """Accountant confirms physical cash received."""
    notes: Optional[str] = Field(None, max_length=500)


class OnlinePaymentCreate(BaseModel):
    """Easypaisa / JazzCash sandbox initiation."""
    player_id: int
    player_fee_id: Optional[int] = None
    amount: Decimal = Field(..., gt=0, le=MAX_AMOUNT, decimal_places=2)
    payment_method: str = Field(..., pattern="^(EASYPAISA|JAZZCASH)$")
    customer_mobile: str = Field(..., pattern=r"^03[0-9]{9}$")
    notes: Optional[str] = Field(None, max_length=500)


class PaymentCallbackSandbox(BaseModel):
    """
    Sandbox callback simulation.
    In production this would be the provider's server-to-server webhook.
    NEVER accepts or stores MPIN.
    """
    transaction_ref: str
    provider_ref: str
    status: str = Field(..., pattern="^(SUCCESS|FAILED|CANCELLED)$")
    amount: Decimal = Field(..., gt=0)
    signature: Optional[str] = None  # sandbox accepts any / ignores


class SimulateSandboxRequest(BaseModel):
    """Demo-only (DEBUG=true): settle one of my own pending sandbox payments from the Fees page."""
    transaction_ref: str = Field(..., min_length=3, max_length=100)
    status: str = Field("SUCCESS", pattern="^(SUCCESS|FAILED|CANCELLED)$")


class PaymentOut(BaseModel):
    payment_id: int
    player_fee_id: Optional[int] = None
    player_id: int
    amount: Decimal
    payment_method: str
    payment_status: str
    transaction_ref: str
    provider_ref: Optional[str] = None
    paid_at: Optional[datetime] = None
    confirmed_by: Optional[int] = None
    notes: Optional[str] = None
    player_name: Optional[str] = None
    confirmed_by_name: Optional[str] = None
    created_at: Optional[datetime] = None


class ReceiptOut(BaseModel):
    """Printable receipt data."""
    receipt_number: str
    payment_id: int
    transaction_ref: str
    academy_name: str = "Shayan Cricket Academy"
    branch_name: Optional[str] = None
    player_name: str
    player_id: int
    amount: Decimal
    payment_method: str
    payment_status: str
    paid_at: Optional[datetime] = None
    fee_description: Optional[str] = None
    confirmed_by_name: Optional[str] = None
    issued_at: datetime


# ---------------------------------------------------------------------------
# Refunds
# ---------------------------------------------------------------------------

class RefundRequest(BaseModel):
    payment_id: int
    amount: Decimal = Field(..., gt=0, le=MAX_AMOUNT, decimal_places=2)
    reason: str = Field(..., min_length=5, max_length=500)


class RefundAction(BaseModel):
    action: str = Field(..., pattern="^(APPROVE|REJECT)$")
    notes: Optional[str] = None


class RefundOut(BaseModel):
    refund_id: int
    payment_id: int
    amount: Decimal
    reason: str
    status: str
    requested_by: int
    approved_by: Optional[int] = None
    processed_at: Optional[datetime] = None
    created_at: datetime
    requester_name: Optional[str] = None
    approver_name: Optional[str] = None
    player_name: Optional[str] = None


# ---------------------------------------------------------------------------
# Inventory & Equipment Orders (COD)
# ---------------------------------------------------------------------------

class InventoryItemCreate(BaseModel):
    branch_id: int
    name: str = Field(..., max_length=100)
    category: str = Field(..., pattern="^(BAT|BALL|GLOVES|PADS|HELMET|KIT|APPAREL|OTHER)$")
    sku: Optional[str] = Field(None, max_length=50, pattern=r"^[A-Za-z0-9._-]*$")
    unit_price: Decimal = Field(..., gt=0, le=MAX_AMOUNT, decimal_places=2)
    stock_quantity: int = Field(0, ge=0, le=100000)
    reorder_level: int = Field(5, ge=0, le=10000)

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return validate_entity_name(v, max_len=100)


class InventoryItemUpdate(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    unit_price: Optional[Decimal] = Field(None, gt=0, le=MAX_AMOUNT, decimal_places=2)
    stock_quantity: Optional[int] = Field(None, ge=0, le=100000)
    reorder_level: Optional[int] = Field(None, ge=0, le=10000)
    is_active: Optional[bool] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else validate_entity_name(v, max_len=100)


class InventoryItemOut(BaseModel):
    item_id: int
    branch_id: int
    name: str
    category: str
    sku: Optional[str] = None
    unit_price: Decimal
    stock_quantity: int
    reorder_level: int
    is_active: bool
    branch_name: Optional[str] = None
    low_stock: bool = False


class OrderItemIn(BaseModel):
    item_id: int
    quantity: int = Field(..., gt=0, le=1000)


class EquipmentOrderCreate(BaseModel):
    player_id: int
    branch_id: int
    items: List[OrderItemIn] = Field(..., min_length=1)
    payment_method: str = Field(default="COD", pattern="^(CASH|COD|EASYPAISA|JAZZCASH)$")
    notes: Optional[str] = Field(None, max_length=500)


class EquipmentOrderOut(BaseModel):
    order_id: int
    player_id: int
    branch_id: int
    order_status: str
    payment_status: str
    total_amount: Decimal
    payment_method: str
    payment_id: Optional[int] = None
    ordered_at: datetime
    delivered_at: Optional[datetime] = None
    notes: Optional[str] = None
    player_name: Optional[str] = None
    items: List[dict] = []


class OrderStatusUpdate(BaseModel):
    order_status: str = Field(..., pattern="^(CONFIRMED|SHIPPED|DELIVERED|CANCELLED)$")


class CODCollectRequest(BaseModel):
    """Mark COD cash collected on delivery → payment_status = PAID + stock deduction."""
    notes: Optional[str] = Field(None, max_length=500)


# ---------------------------------------------------------------------------
# Reconciliation
# ---------------------------------------------------------------------------

class ReconciliationSummary(BaseModel):
    branch_id: Optional[int] = None
    from_date: date
    to_date: date
    total_cash_confirmed: Decimal
    total_easypaisa: Decimal
    total_jazzcash: Decimal
    total_cod_collected: Decimal
    gross_collected: Decimal
    total_refunds: Decimal
    net_collected: Decimal
    pending_cash_count: int
    pending_cash_amount: Decimal
    payment_count_by_method: dict
    daily_breakdown: List[dict] = []
