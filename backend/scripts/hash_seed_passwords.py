#!/usr/bin/env python3
"""
One-time helper: re-hash all seeded user passwords to a known value.
Run from backend/ after DB is imported and .env is configured:

    python scripts/hash_seed_passwords.py

Default password set for all users: Password@123
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import init_db_pool, execute_query, execute_write
from app.core.security import hash_password

DEFAULT_PASSWORD = "Password@123"


def main():
    init_db_pool()
    users = execute_query("SELECT user_id, email FROM users") or []
    if not users:
        print("No users found. Did you import sample_data.sql?")
        return
    hashed = hash_password(DEFAULT_PASSWORD)
    for u in users:
        execute_write(
            "UPDATE users SET password_hash = %s, failed_login_count = 0, locked_until = NULL WHERE user_id = %s",
            (hashed, u["user_id"]),
        )
        print(f"  Updated: {u['email']}")
    print(f"\nDone. All {len(users)} users now have password: {DEFAULT_PASSWORD}")


if __name__ == "__main__":
    main()
