"""Rotate (or disable) every demo account so the public password `Password@123` stops working.

Run from the backend folder AFTER importing the demo snapshot on any server that is not a private demo:

    python scripts/rotate_demo_passwords.py              # new random passwords, printed once
    python scripts/rotate_demo_passwords.py --deactivate # disable all demo accounts instead
    python scripts/rotate_demo_passwords.py --out new_passwords.txt   # also write them to a file (chmod 600)

Then create your real Owner with scripts/create_owner.py (or log in with one of the rotated accounts).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import init_db_pool  # noqa: E402
from app.core.demo_accounts import rotate_demo_passwords  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--deactivate", action="store_true", help="disable the demo accounts instead of rotating")
    ap.add_argument("--out", help="also write the new passwords to this file (owner-only permissions)")
    args = ap.parse_args()
    init_db_pool()
    result = rotate_demo_passwords(deactivate=args.deactivate)
    if not result:
        print("No demo accounts found - nothing to do.")
    elif args.deactivate:
        print(f"Deactivated {len(result)} demo accounts.")
    else:
        lines = [f"{email}\t{pw}" for email, pw in result.items()]
        print("New passwords (shown once, store them safely):\n" + "\n".join(lines))
        if args.out:
            fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as fh:
                fh.write("\n".join(lines) + "\n")
            print(f"Also written to {args.out}")
