#!/usr/bin/env python3
"""One-time helper: move legacy DATETIME values to the application time zone (Asia/Karachi, +05:00).

Why it may be needed
  * TIMESTAMP columns (created_at, updated_at, application_date, ...) store an absolute instant, so they are
    already correct: the app now reads them in +05:00 and nothing has to be converted.
  * DATETIME columns (paid_at, processed_at, delivered_at, evaluated_at, last_login_at, expires_at, locked_until,
    revoked_at) store a wall-clock literal. Rows written BEFORE this release carry the wall-clock of whatever zone
    the server/app used then (UTC on most hosts). If that was not Karachi time, shift them once.
  * A database that was already running on Karachi time (e.g. a Windows PC set to Pakistan time) needs NOTHING.
  * Fresh installs and the demo snapshot need nothing either: nothing is changed unless you run this with --apply.

Usage (from backend/, same .env as the app):
  python scripts/normalize_timestamps.py                      # dry run: lists columns, row counts, a before/after sample
  python scripts/normalize_timestamps.py --from-offset +00:00 --apply      # shift +00:00 -> APP_TIMEZONE, ONCE
Back up first. A marker table (app_timezone_migration) blocks a second run; --force overrides it.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import get_cursor          # noqa: E402
from app.core.tz import mysql_offset              # noqa: E402

MARKER = "app_timezone_migration"


def datetime_columns(cur):
    cur.execute(
        "SELECT TABLE_NAME t, COLUMN_NAME c FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND DATA_TYPE = 'datetime' AND TABLE_NAME <> %s "
        "AND TABLE_NAME IN (SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE') "
        "ORDER BY TABLE_NAME, ORDINAL_POSITION", (MARKER,))
    return [(r["t"], r["c"]) for r in cur.fetchall()]


def normalize(from_offset: str, to_offset: str, apply: bool = False, force: bool = False) -> dict:
    """Return {'columns': [(table, column, rows)], 'applied': bool}. Dry run unless apply=True."""
    if from_offset == to_offset:
        return {"columns": [], "applied": False, "note": "source and target offsets are identical: nothing to do"}
    with get_cursor() as cur:
        cur.execute(f"CREATE TABLE IF NOT EXISTS {MARKER} (id INT AUTO_INCREMENT PRIMARY KEY, "
                    "from_offset VARCHAR(8) NOT NULL, to_offset VARCHAR(8) NOT NULL, "
                    "applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB")
        cur.execute(f"SELECT from_offset f, to_offset t, applied_at a FROM {MARKER} ORDER BY id DESC LIMIT 1")
        done = cur.fetchone()
        if apply and done and not force:
            raise SystemExit(f"Already normalised once ({done['f']} -> {done['t']} at {done['a']}). "
                             "Running it again would shift the data twice. Use --force only if you are sure.")
        out = []
        for table, column in datetime_columns(cur):
            cur.execute(f"SELECT COUNT(*) n FROM `{table}` WHERE `{column}` IS NOT NULL")
            rows = cur.fetchone()["n"]
            out.append((table, column, rows))
            if apply and rows:
                cur.execute("SELECT 1 FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                            "AND TABLE_NAME = %s AND COLUMN_NAME = 'updated_at'", (table,))
                keep = ", `updated_at` = `updated_at`" if cur.fetchone() else ""     # do not bump updated_at
                cur.execute(f"UPDATE `{table}` SET `{column}` = CONVERT_TZ(`{column}`, %s, %s){keep} "
                            f"WHERE `{column}` IS NOT NULL", (from_offset, to_offset))
        if apply:
            cur.execute(f"INSERT INTO {MARKER} (from_offset, to_offset) VALUES (%s, %s)", (from_offset, to_offset))
    return {"columns": out, "applied": apply}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from-offset", default="+00:00", help="zone the old DATETIME values were written in (default +00:00)")
    ap.add_argument("--to-offset", default=None, help="target (default: current APP_TIMEZONE offset, e.g. +05:00)")
    ap.add_argument("--apply", action="store_true", help="really change the data (default is a dry run)")
    ap.add_argument("--force", action="store_true", help="allow a second run")
    a = ap.parse_args(argv)
    to_offset = a.to_offset or mysql_offset()
    res = normalize(a.from_offset, to_offset, apply=a.apply, force=a.force)
    print(f"{'APPLIED' if res['applied'] else 'DRY RUN'}: DATETIME columns {a.from_offset} -> {to_offset}")
    if res.get("note"):
        print(res["note"])
    for table, column, rows in res["columns"]:
        print(f"  {table}.{column:<16} {rows:>6} row(s)")
    if not a.apply:
        print("Nothing changed. Back up, then add --apply to shift these columns once.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
