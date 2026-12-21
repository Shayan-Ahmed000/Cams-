"""
In-app notification events (payment confirmed, refund decided, trial result).

Design rules
* Best effort: a notification failure is logged and swallowed - it must never break the
  payment / refund / trial action that triggered it (same rule as audit.log_action).
* Called AFTER the business transaction has committed, never inside it.
* Rows land in `notifications` and are served by GET /notifications through the priority
  queue (HIGH first, newest first inside a priority).
* In-app only: no e-mail is sent from here, so tests and demos can never mail real people.
"""

import logging
from typing import Iterable, List, Optional

from app.core.database import execute_query, execute_write

logger = logging.getLogger(__name__)

VALID_PRIORITIES = ("HIGH", "MEDIUM", "LOW")


def _money(amount) -> str:
    try:
        return f"Rs. {float(amount):,.0f}"
    except (TypeError, ValueError):
        return f"Rs. {amount}"


def _insert(user_ids: Iterable[int], title: str, message: str, priority: str, category: str,
            entity_type: Optional[str], entity_id: Optional[int]) -> int:
    """Insert one notification per distinct user id; returns how many rows were written."""
    if priority not in VALID_PRIORITIES:
        priority = "MEDIUM"
    sent = 0
    for uid in dict.fromkeys(u for u in user_ids if u):        # de-duplicate, keep order, drop None
        execute_write(
            """INSERT INTO notifications
                   (user_id, title, message, priority, category, related_entity_type, related_entity_id)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (uid, title[:200], message, priority, category, entity_type, entity_id),
        )
        sent += 1
    return sent


def player_audience(player_id: int) -> List[int]:
    """The player's own login plus every linked parent login."""
    ids: List[int] = []
    row = execute_query("SELECT user_id FROM players WHERE player_id = %s", (player_id,), fetch_one=True)
    if row and row.get("user_id"):
        ids.append(row["user_id"])
    parents = execute_query(
        """SELECT pr.user_id FROM parent_player_links pl
           JOIN parents pr ON pr.parent_id = pl.parent_id
           WHERE pl.player_id = %s""", (player_id,)) or []
    ids.extend(p["user_id"] for p in parents if p.get("user_id"))
    return ids


def notify_payment_confirmed(payment_id: int, player_id: int, amount, method: str,
                             transaction_ref: Optional[str] = None) -> int:
    """Cash confirmed by the accountant, or an online/COD payment that succeeded."""
    try:
        ref = f" (ref {transaction_ref})" if transaction_ref else ""
        return _insert(
            player_audience(player_id),
            "Payment received",
            f"Your {str(method).replace('_', ' ').title()} payment of {_money(amount)} was confirmed{ref}.",
            "MEDIUM", "FEE", "payment", payment_id,
        )
    except Exception:
        logger.exception("notify_payment_confirmed failed for payment %s", payment_id)
        return 0


def notify_payment_failed(payment_id: int, player_id: int, amount, status: str,
                          transaction_ref: Optional[str] = None) -> int:
    """Online payment reported FAILED / CANCELLED by the provider callback."""
    try:
        ref = f" (ref {transaction_ref})" if transaction_ref else ""
        return _insert(
            player_audience(player_id),
            "Payment not completed",
            f"Your online payment of {_money(amount)} was {str(status).lower()}{ref}. "
            "No money was taken by CAMS - please try again or pay cash at the academy.",
            "HIGH", "FEE", "payment", payment_id,
        )
    except Exception:
        logger.exception("notify_payment_failed failed for payment %s", payment_id)
        return 0


def notify_refund_decided(refund_id: int, payment_id: int, amount, approved: bool,
                          notes: Optional[str] = None) -> int:
    """Refund approved (PROCESSED) or rejected - tells the player/parents."""
    try:
        pay = execute_query("SELECT player_id FROM payments WHERE payment_id = %s", (payment_id,), fetch_one=True)
        if not pay:
            return 0
        if approved:
            title, msg, prio = "Refund approved", f"Your refund of {_money(amount)} was approved and processed.", "MEDIUM"
        else:
            title, prio = "Refund declined", "MEDIUM"
            msg = f"Your refund request of {_money(amount)} was declined."
            if notes:
                msg += f" Note: {notes}"
        return _insert(player_audience(pay["player_id"]), title, msg, prio, "FEE", "refund", refund_id)
    except Exception:
        logger.exception("notify_refund_decided failed for refund %s", refund_id)
        return 0


FINAL_TRIAL_RESULTS = {
    "ACCEPTED": ("Trial result: accepted", "has been accepted"),
    "REJECTED": ("Trial result: not selected", "was not selected"),
    "WAITLISTED": ("Trial result: waitlisted", "has been waitlisted"),
}


def notify_trial_result(application_id: int, status: str, branch_id: int, applicant_name: str,
                        applicant_email: Optional[str] = None, actor_user_id: Optional[int] = None) -> int:
    """
    Final trial outcomes only (ACCEPTED / REJECTED / WAITLISTED).
    Recipients: active managers of the trial's branch (except the person who made the decision)
    and, if the applicant already has a CAMS login with the same e-mail, that account.
    """
    try:
        if status not in FINAL_TRIAL_RESULTS:
            return 0
        title, phrase = FINAL_TRIAL_RESULTS[status]
        ids: List[int] = []
        managers = execute_query(
            "SELECT user_id FROM users WHERE role = 'BRANCH_MANAGER' AND branch_id = %s AND is_active = TRUE",
            (branch_id,)) or []
        ids.extend(m["user_id"] for m in managers if m["user_id"] != actor_user_id)
        if applicant_email:
            acct = execute_query("SELECT user_id FROM users WHERE email = %s AND is_active = TRUE",
                                 (applicant_email,), fetch_one=True)
            if acct:
                ids.append(acct["user_id"])
        return _insert(ids, title, f"Trial applicant {applicant_name} {phrase}.",
                       "MEDIUM", "GENERAL", "trial_application", application_id)
    except Exception:
        logger.exception("notify_trial_result failed for application %s", application_id)
        return 0
