"""Find (and optionally repair) payment/fee/refund/order drift.

    python scripts/reconcile_payments.py                 # report only, exit 1 if anything is found
    python scripts/reconcile_payments.py --fix           # also expire stale PENDING online payments + recompute fee totals
    python scripts/reconcile_payments.py --query-gateway # additionally ask the payment provider about PENDING payments
    python scripts/reconcile_payments.py --json

Run it from cron/Task Scheduler (e.g. hourly). Take a backup before using --fix on a real database.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.reconciliation_service import run_reconciliation  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fix", action="store_true")
    ap.add_argument("--query-gateway", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    res = run_reconciliation(fix=a.fix, query_gateway=a.query_gateway)
    if a.json:
        print(json.dumps(res, indent=2, default=str))
    else:
        s = res["summary"]
        print(f"errors={s['errors']} warnings={s['warnings']} fixable={s['fixable']}")
        for f in res["findings"]:
            print(f"  [{f['severity'].upper():5}] {f['code']}: {f['detail']}")
        for f in res["fixed"]:
            print(f"  fixed: {f}")
    remaining = [f for f in res["findings"] if not (a.fix and f["fixable"])]
    return 1 if remaining else 0


if __name__ == "__main__":
    sys.exit(main())
