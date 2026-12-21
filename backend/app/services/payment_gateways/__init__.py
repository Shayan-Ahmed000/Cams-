"""Pluggable payment gateway layer (see base.PaymentGateway)."""
from __future__ import annotations

from typing import Dict

from app.core.config import get_settings
from .base import GatewayError, GatewayStatus, PaymentGateway
from .sandbox import SandboxGateway, callback_signature, sandbox_callback_secret

_REGISTRY: Dict[str, PaymentGateway] = {}


def register_gateway(method: str, gateway: PaymentGateway) -> None:
    """Bind a payment_method (EASYPAISA, JAZZCASH...) to an adapter. Used by deployments with real merchant keys."""
    _REGISTRY[method.upper()] = gateway


def unregister_gateway(method: str) -> None:
    _REGISTRY.pop(method.upper(), None)


def get_gateway(method: str) -> PaymentGateway:
    """Adapter for a payment method.

    PAYMENT_GATEWAY_MODE=sandbox (default): every online method uses the sandbox adapter unless a real adapter was registered.
    PAYMENT_GATEWAY_MODE=live: a real adapter MUST be registered, otherwise we refuse instead of silently simulating.
    """
    gw = _REGISTRY.get(method.upper())
    if gw is not None:
        return gw
    if str(getattr(get_settings(), "PAYMENT_GATEWAY_MODE", "sandbox")).lower() == "live":
        raise GatewayError(f"No live payment gateway is configured for {method}", 503)
    return _SANDBOX


_SANDBOX = SandboxGateway()

__all__ = ["PaymentGateway", "GatewayError", "GatewayStatus", "SandboxGateway", "register_gateway",
           "unregister_gateway", "get_gateway", "callback_signature", "sandbox_callback_secret"]
