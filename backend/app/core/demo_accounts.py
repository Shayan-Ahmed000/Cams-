"""
Idempotent helper that makes sure the documented demo logins exist and work.

Used by `scripts/ensure_demo_accounts.py` and (only when DEBUG=true and
ENSURE_DEMO_ACCOUNTS=true) at API start-up. It never touches real data: it only
creates missing demo users and resets the demo password hash.
"""

import logging

from app.core.database import execute_query, execute_write
import secrets

from app.core.security import hash_password, verify_password
from app.utils.validators import validate_password_strength

logger = logging.getLogger("cams.demo")

DEMO_PASSWORD = "Password@123"

# (email, full_name, phone, role, branch_id)
EXTRA_DEMO_USERS = [
    ("manager.nazimabad@shayancricket.pk", "Nazimabad Branch Manager", "03211234567", "BRANCH_MANAGER", 3),
    ("parent.ali@shayancricket.pk", "Raza Ali", "03221234567", "PARENT", None),
    ("parent.adeel@shayancricket.pk", "Chaudhry Tariq", "03231234567", "PARENT", None),
]

DEMO_EMAILS_TO_RESET = [
    "owner@shayancricket.pk", "manager.gulshan@shayancricket.pk", "manager.dha@shayancricket.pk",
    "manager.nnz@shayancricket.pk", "coach.asif@shayancricket.pk", "coach.hamza@shayancricket.pk",
    "coach.bilal@shayancricket.pk", "coach.saad@shayancricket.pk",
    "accounts.gulshan@shayancricket.pk", "accounts.dha@shayancricket.pk",
    "player.ahmed@email.com", "adeel.chaudhry@email.com", "parent.hassan@email.com", "parent.nadia@email.com",
] + [u[0] for u in EXTRA_DEMO_USERS]


def _infer_demo_role_and_branch(email: str, branches: list[int]) -> tuple[str, int | None]:
    first_branch = branches[0] if branches else None
    if email.startswith("owner@"):
        return "OWNER", None
    if email.startswith("manager.dha@"):
        return "BRANCH_MANAGER", 2 if 2 in branches else first_branch
    if email.startswith("manager.nnz@") or email.startswith("manager.nazimabad@"):
        return "BRANCH_MANAGER", 3 if 3 in branches else first_branch
    if email.startswith("manager."):
        return "BRANCH_MANAGER", 1 if 1 in branches else first_branch
    if email.startswith("coach.hamza@"):
        return "COACH", 2 if 2 in branches else first_branch
    if email.startswith("coach.saad@"):
        return "COACH", 3 if 3 in branches else first_branch
    if email.startswith("coach."):
        return "COACH", 1 if 1 in branches else first_branch
    if email.startswith("accounts.dha@"):
        return "ACCOUNTANT", 2 if 2 in branches else first_branch
    if email.startswith("accounts."):
        return "ACCOUNTANT", 1 if 1 in branches else first_branch
    if email.startswith("parent."):
        return "PARENT", None
    return "PLAYER", first_branch


def ensure_demo_accounts() -> dict:
    created, reset = [], []
    pw = hash_password(DEMO_PASSWORD)

    for email, name, phone, role, branch_id in EXTRA_DEMO_USERS:
        row = execute_query("SELECT user_id FROM users WHERE email = %s", (email,), fetch_one=True)
        if not row:
            execute_write(
                "INSERT INTO users (email, password_hash, full_name, phone, role, branch_id, is_email_verified, is_active) "
                "VALUES (%s, %s, %s, %s, %s, %s, TRUE, TRUE)",
                (
                    email,
                    pw,
                    name,
                    phone,
                    role,
                    branch_id
                    if branch_id is None
                    or execute_query(
                        "SELECT branch_id FROM branches WHERE branch_id = %s",
                        (branch_id,),
                        fetch_one=True,
                    )
                    else (
                        (execute_query("SELECT branch_id FROM branches ORDER BY branch_id ASC LIMIT 1", fetch_one=True) or {}).get("branch_id")
                    ),
                ),
            )
            created.append(email)

    # parent.ali -> linked to the player "Ali Raza"
    parent_user = execute_query("SELECT user_id FROM users WHERE email = 'parent.ali@shayancricket.pk'", fetch_one=True)
    if parent_user:
        parent = execute_query("SELECT parent_id FROM parents WHERE user_id = %s", (parent_user["user_id"],), fetch_one=True)
        if parent:
            parent_id = parent["parent_id"]
        else:
            parent_id = execute_write(
                "INSERT INTO parents (user_id, emergency_contact, relationship_notes) VALUES (%s, %s, %s)",
                (parent_user["user_id"], "03221234567", "Guardian of Ali Raza"),
                return_lastrowid=True,
            )
        player = execute_query(
            "SELECT p.player_id FROM players p JOIN users u ON u.user_id = p.user_id WHERE u.full_name = 'Ali Raza' ORDER BY p.player_id LIMIT 1",
            fetch_one=True,
        )
        if player:
            link = execute_query(
                "SELECT link_id FROM parent_player_links WHERE parent_id = %s AND player_id = %s",
                (parent_id, player["player_id"]), fetch_one=True,
            )
            if not link:
                execute_write(
                    "INSERT INTO parent_player_links (parent_id, player_id, relationship, is_primary) VALUES (%s, %s, 'GUARDIAN', 0)",
                    (parent_id, player["player_id"]),
                )

    # parent.adeel -> linked to the player "Adeel Chaudhry"
    adeel_parent_user = execute_query("SELECT user_id FROM users WHERE email = 'parent.adeel@shayancricket.pk'", fetch_one=True)
    if adeel_parent_user:
        adeel_parent = execute_query("SELECT parent_id FROM parents WHERE user_id = %s", (adeel_parent_user["user_id"],), fetch_one=True)
        if adeel_parent:
            adeel_parent_id = adeel_parent["parent_id"]
        else:
            adeel_parent_id = execute_write(
                "INSERT INTO parents (user_id, emergency_contact, relationship_notes) VALUES (%s, %s, %s)",
                (adeel_parent_user["user_id"], "03231234567", "Father of Adeel Chaudhry"),
                return_lastrowid=True,
            )
        adeel_player = execute_query(
            "SELECT p.player_id FROM players p JOIN users u ON u.user_id = p.user_id WHERE u.full_name = 'Adeel Chaudhry' ORDER BY p.player_id LIMIT 1",
            fetch_one=True,
        )
        if adeel_player:
            adeel_link = execute_query(
                "SELECT link_id FROM parent_player_links WHERE parent_id = %s AND player_id = %s",
                (adeel_parent_id, adeel_player["player_id"]), fetch_one=True,
            )
            if not adeel_link:
                execute_write(
                    "INSERT INTO parent_player_links (parent_id, player_id, relationship, is_primary) VALUES (%s, %s, 'FATHER', 1)",
                    (adeel_parent_id, adeel_player["player_id"]),
                )

    branch_rows = execute_query("SELECT branch_id FROM branches ORDER BY branch_id ASC") or []
    branch_ids = [r["branch_id"] for r in branch_rows if r.get("branch_id") is not None]

    for email in DEMO_EMAILS_TO_RESET:
        existing = execute_query("SELECT user_id FROM users WHERE email = %s", (email,), fetch_one=True)
        if not existing:
            role, branch_id = _infer_demo_role_and_branch(email, branch_ids)
            full_name = email.split("@")[0].replace(".", " ").title()
            execute_write(
                "INSERT IGNORE INTO users (email, password_hash, full_name, phone, role, branch_id, is_email_verified, is_active) "
                "VALUES (%s, %s, %s, %s, %s, %s, TRUE, TRUE)",
                (email, pw, full_name, "03000000000", role, branch_id),
            )
            created.append(email)
        expected_role, expected_branch = _infer_demo_role_and_branch(email, branch_ids)
        if email == "manager.gulshan@shayancricket.pk" and 1 in branch_ids:
            expected_branch = 1
        elif email == "accounts.gulshan@shayancricket.pk" and 1 in branch_ids:
            expected_branch = 1
        if expected_branch is not None:
            execute_write(
                "UPDATE users SET branch_id = %s WHERE email = %s AND (branch_id IS NULL OR branch_id <> %s)",
                (expected_branch, email, expected_branch),
            )
        n = execute_write(
            "UPDATE users SET password_hash = %s, is_email_verified = TRUE, is_active = TRUE, "
            "failed_login_count = 0, locked_until = NULL WHERE email = %s",
            (pw, email),
        )
        if n:
            reset.append(email)
    logger.info("Demo accounts ensured (created=%s)", created)
    return {"created": created, "reset": reset}


# ---------------------------------------------------------------------------
# Production safety: public demo password / owner bootstrap
# ---------------------------------------------------------------------------

class DemoCredentialsError(RuntimeError):
    """Raised at start-up (DEBUG=false) while a demo account still accepts the public demo password."""


def demo_credentials_in_use() -> list:
    """Emails of demo accounts whose password is still the public DEMO_PASSWORD."""
    found = []
    for email in DEMO_EMAILS_TO_RESET:
        row = execute_query("SELECT password_hash FROM users WHERE email = %s AND is_active = TRUE", (email,), fetch_one=True)
        if not row or not row.get("password_hash"):
            continue
        try:
            if verify_password(DEMO_PASSWORD, row["password_hash"]):
                found.append(email)
        except Exception:  # malformed / placeholder hash can never match
            continue
    return found


def assert_no_demo_credentials() -> None:
    bad = demo_credentials_in_use()
    if bad:
        raise DemoCredentialsError(
            f"Refusing to start with DEBUG=false: {len(bad)} demo account(s) still use the public password "
            f"'{DEMO_PASSWORD}' (e.g. {bad[0]}). Run `python scripts/rotate_demo_passwords.py`, or start from a clean "
            f"database.sql + `python scripts/create_owner.py`. (Private test server only: ALLOW_DEMO_CREDENTIALS=true.)"
        )


def _random_password() -> str:
    # Satisfies validate_password_strength: upper, lower, digit, symbol, 20+ chars
    return "Ab1!" + secrets.token_urlsafe(16).replace("_", "x").replace("-", "y")


def rotate_demo_passwords(deactivate: bool = False) -> dict:
    """Give every existing demo account a new random password (returned ONCE, never stored in clear),
    revoke their refresh tokens and unlock them. With deactivate=True the demo accounts are disabled instead."""
    out = {}
    for email in DEMO_EMAILS_TO_RESET:
        row = execute_query("SELECT user_id FROM users WHERE email = %s", (email,), fetch_one=True)
        if not row:
            continue
        pw = _random_password()
        execute_write(
            "UPDATE users SET password_hash = %s, failed_login_count = 0, locked_until = NULL, is_active = %s WHERE user_id = %s",
            (hash_password(pw), 0 if deactivate else 1, row["user_id"]),
        )
        execute_write("UPDATE refresh_tokens SET revoked_at = NOW() WHERE user_id = %s AND revoked_at IS NULL", (row["user_id"],))
        out[email] = None if deactivate else pw
    return out


def create_owner(email: str, full_name: str, phone: str, password: str) -> int:
    """Create the single OWNER account on a fresh database.sql install (no demo data). Returns user_id."""
    email = (email or "").strip().lower()
    if "@" not in email or len(email) > 150:
        raise ValueError("A valid email is required")
    validate_password_strength(password)
    if password == DEMO_PASSWORD:
        raise ValueError("Do not use the public demo password")
    if execute_query("SELECT user_id FROM users WHERE email = %s", (email,), fetch_one=True):
        raise ValueError("A user with this email already exists")
    return execute_write(
        "INSERT INTO users (email, password_hash, full_name, phone, role, branch_id, is_email_verified, is_active) "
        "VALUES (%s, %s, %s, %s, 'OWNER', NULL, TRUE, TRUE)",
        (email, hash_password(password), full_name.strip(), phone or None),
        return_lastrowid=True,
    )
