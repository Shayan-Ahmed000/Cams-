"""Create the Owner account on a clean database (database.sql only, no demo data).

    python scripts/create_owner.py --email you@example.com --name "Your Name" --phone 03001234567
    (the password is asked interactively, or taken from the CAMS_OWNER_PASSWORD environment variable)
"""
import argparse
import getpass
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import init_db_pool  # noqa: E402
from app.core.demo_accounts import create_owner  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--email", required=True)
    ap.add_argument("--name", required=True)
    ap.add_argument("--phone", default="")
    args = ap.parse_args()
    pw = os.environ.get("CAMS_OWNER_PASSWORD") or getpass.getpass("Owner password (min 8 characters, letters and digits): ")
    init_db_pool()
    try:
        uid = create_owner(args.email, args.name, args.phone, pw)
    except Exception as e:  # validation / duplicate
        sys.exit(f"Could not create owner: {getattr(e, 'detail', e)}")
    print(f"Owner created (user_id={uid}). Log in at the frontend with {args.email.strip().lower()}.")
