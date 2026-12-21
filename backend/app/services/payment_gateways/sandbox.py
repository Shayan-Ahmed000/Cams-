"""Sandbox gateway: HMAC-signed simulated webhook. Never moves real money."""
from __future__ import annotations

import hmac
import os
from decimal import Decimal
from typing import Mapping, Optional

from app.core.config import get_settings
from .base import GatewayError, GatewayStatus, PaymentGateway


def sandbox_callback_secret() -> str:
    """Shared secret for the sandbox webhook. Empty means 'not configured'."""
    settings = get_settings()
    raw = getattr(settings, "SANDBOX_CALLBACK_SECRET", None) or os.getenv("SANDBOX_CALLBACK_SECRET") or ""
    return str(raw).strip()


def callback_signature(secret: str, data: dict) -> str:
    """hex HMAC-SHA256(secret, "transaction_ref|provider_ref|STATUS|amount") - what a real provider would sign."""
    msg = "|".join([str(data.get("transaction_ref") or ""), str(data.get("provider_ref") or ""),
                    str(data.get("status") or "").upper(),
                    str(data.get("amount") if data.get("amount") is not None else "")])
    return hmac.new(secret.encode("utf-8"), msg.encode("utf-8"), "sha256").hexdigest()


class SandboxGateway(PaymentGateway):
    name = "SANDBOX"
    is_sandbox = True

    def verify_callback(self, headers: Mapping[str, str], data: dict) -> None:
        secret = sandbox_callback_secret()
        if not secret:
            # Fail closed in EVERY mode (dev included): a callback that can mark payments PAID is never open.
            raise GatewayError("Payment callbacks are disabled: set SANDBOX_CALLBACK_SECRET "
                               "(or register a real provider gateway)", 403)
        provided = str(data.get("signature") or headers.get("x-sandbox-signature") or "").strip()
        signed = callback_signature(secret, data)
        # Per-callback HMAC cannot be replayed for another payment; the plain shared secret still works for the demo.
        if not (hmac.compare_digest(provided.encode("utf-8"), signed.encode("utf-8"))
                or hmac.compare_digest(provided.encode("utf-8"), secret.encode("utf-8"))):
            raise GatewayError("Invalid sandbox callback signature", 401)

    def initiate(self, *, transaction_ref: str, amount: Decimal, method: str, customer_mobile: Optional[str]) -> dict:
        return {
            "transaction_ref": transaction_ref,
            "amount": str(amount),
            "currency": "PKR",
            "payment_method": method,
            "customer_mobile": customer_mobile,
            "callback_url": "/api/v1/finance/payments/callback/sandbox",
            "message": ("SANDBOX MODE: No real merchant keys configured. "
                        "Use POST /api/v1/finance/payments/callback/sandbox with "
                        "transaction_ref, provider_ref, status=SUCCESS|FAILED, amount to simulate."),
            "note": "CAMS never collects or stores MPIN / PIN. Redirect user to provider checkout only.",
        }

    def query_status(self, transaction_ref: str) -> GatewayStatus:
        # The sandbox has no remote system to ask.
        return GatewayStatus(state="UNKNOWN")
