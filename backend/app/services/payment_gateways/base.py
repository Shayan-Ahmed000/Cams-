"""Payment gateway adapter interface.

A provider (Easypaisa, JazzCash, a bank...) plugs in by subclassing ``PaymentGateway`` and registering it
with ``register_gateway``. The finance service only talks to this interface, so adding a real provider never
touches payment/fee logic. CAMS never collects or stores a wallet MPIN/PIN: ``initiate`` returns a redirect
payload and the customer authenticates at the provider.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from typing import Mapping, Optional


class GatewayError(Exception):
    """Raised by an adapter. ``status_code`` is the HTTP status the API layer should answer with."""

    def __init__(self, detail: str, status_code: int = 400):
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


@dataclass(frozen=True)
class GatewayStatus:
    """Provider-side view of one payment, returned by ``query_status`` (used by reconciliation)."""
    state: str                     # "SUCCESS" | "FAILED" | "CANCELLED" | "PENDING" | "UNKNOWN"
    provider_ref: Optional[str] = None
    amount: Optional[Decimal] = None


class PaymentGateway(ABC):
    #: provider key, e.g. "SANDBOX"
    name: str = ""
    #: True for adapters that never move real money. Sandbox adapters must refuse to run unprotected in production.
    is_sandbox: bool = True

    @abstractmethod
    def verify_callback(self, headers: Mapping[str, str], data: dict) -> None:
        """Authenticate a webhook. Return None when genuine; raise GatewayError(401/403) otherwise."""

    @abstractmethod
    def initiate(self, *, transaction_ref: str, amount: Decimal, method: str, customer_mobile: Optional[str]) -> dict:
        """Return the checkout payload for the front end (no secrets, no MPIN)."""

    @abstractmethod
    def query_status(self, transaction_ref: str) -> GatewayStatus:
        """Ask the provider what it thinks of a transaction. Must not raise for 'unknown' - return UNKNOWN."""
