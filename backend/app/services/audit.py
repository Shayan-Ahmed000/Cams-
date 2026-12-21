"""
Activity / audit trail helper.
Every important user action writes one row to `audit_logs` (who, what, which record,
which branch, old/new values, when). Logging must never break the business action,
so failures are swallowed and logged.
"""

import json
import logging
from typing import Any, Optional

from app.core.database import execute_write

logger = logging.getLogger(__name__)


def log_action(
    user_id: Optional[int],
    action: str,
    entity_type: Optional[str] = None,
    entity_id: Optional[int] = None,
    branch_id: Optional[int] = None,
    old: Optional[Any] = None,
    new: Optional[Any] = None,
) -> None:
    try:
        execute_write(
            """
            INSERT INTO audit_logs (user_id, action, entity_type, entity_id, branch_id, old_values, new_values)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                user_id, action, entity_type, entity_id, branch_id,
                json.dumps(old, default=str) if old is not None else None,
                json.dumps(new, default=str) if new is not None else None,
            ),
        )
    except Exception:  # pragma: no cover - never break the main action
        logger.exception("Could not write audit log for %s", action)
