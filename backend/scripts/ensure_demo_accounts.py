"""Create/repair the documented demo logins (password: Password@123).

Run from the backend folder:   python scripts/ensure_demo_accounts.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import init_db_pool  # noqa: E402
from app.core.demo_accounts import ensure_demo_accounts  # noqa: E402

if __name__ == "__main__":
    init_db_pool()
    result = ensure_demo_accounts()
    print("Created:", result["created"] or "nothing new")
    print("Passwords reset for", len(result["reset"]), "demo accounts")
