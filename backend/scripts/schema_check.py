"""Verify a CAMS database. Usage (from backend/):
    python scripts/schema_check.py            # check the configured database (exit 1 on any problem)
    python scripts/schema_check.py --parity   # load database.sql and the demo snapshot into scratch DBs and compare them
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

EXPECTED_TABLES, EXPECTED_TRIGGERS = 35, 8
INFO_SQL = """
SELECT 'col' k, table_name a, column_name b, column_type c, is_nullable d, COALESCE(column_default,'~') e FROM information_schema.columns WHERE table_schema=%(d)s
UNION ALL SELECT 'idx', table_name, index_name, GROUP_CONCAT(column_name ORDER BY seq_in_index), non_unique, '' FROM information_schema.statistics WHERE table_schema=%(d)s GROUP BY table_name, index_name, non_unique
UNION ALL SELECT 'fk', table_name, constraint_name, CONCAT(column_name,'->',referenced_table_name,'.',referenced_column_name), '', '' FROM information_schema.key_column_usage WHERE table_schema=%(d)s AND referenced_table_name IS NOT NULL
UNION ALL SELECT 'trg', trigger_name, event_object_table, action_timing, event_manipulation, '' FROM information_schema.triggers WHERE trigger_schema=%(d)s
UNION ALL SELECT 'chk', constraint_name, '', '', '', '' FROM information_schema.check_constraints WHERE constraint_schema=%(d)s
"""


def table_names_in(sql_path: Path):
    return re.findall(r"CREATE TABLE (?:IF NOT EXISTS )?`?(\w+)`?", sql_path.read_text(encoding="utf-8"))


def check(cur) -> list:
    """Return a list of problems for the current database."""
    problems = []
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema=DATABASE() AND table_type='BASE TABLE'")
    have = {r["table_name"] if "table_name" in r else r["TABLE_NAME"] for r in cur.fetchall()}
    want = set(table_names_in(ROOT / "database" / "database.sql"))
    problems += [f"missing table: {t}" for t in sorted(want - have)]
    cur.execute("SELECT COUNT(*) n FROM information_schema.triggers WHERE trigger_schema=DATABASE()")
    n = cur.fetchone()["n"]
    if n != EXPECTED_TRIGGERS:
        problems.append(f"expected {EXPECTED_TRIGGERS} triggers, found {n}")
    cur.execute("SELECT COUNT(*) n FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name='payments' "
                "AND column_name='provider_ref' AND non_unique=0 AND index_name<>'PRIMARY'")
    if not cur.fetchone()["n"]:
        problems.append("payments.provider_ref is not UNIQUE (run: python scripts/migrate.py up --i-have-a-backup)")
    cur.execute("SELECT COUNT(*) n FROM information_schema.referential_constraints WHERE constraint_schema=DATABASE()")
    if cur.fetchone()["n"] < 40:
        problems.append("foreign keys are missing")
    return problems


def _mysql(db, sql_text):
    from app.core.config import get_settings
    s = get_settings()
    cmd = ["mysql", f"-h{s.MYSQL_HOST}", f"-P{s.MYSQL_PORT}", f"-u{s.MYSQL_USER}", f"-p{s.MYSQL_PASSWORD}", db]
    r = subprocess.run(cmd, input=sql_text, text=True, capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:500])


def parity() -> list:
    """Differences between database.sql and the demo snapshot (columns, indexes, FKs, triggers, checks)."""
    import mysql.connector
    from app.core.config import get_settings
    s = get_settings()
    out = {}
    snap_path = ROOT / "database" / "cams_shayan_demo_snapshot.sql"
    if not snap_path.exists():
        print("PARITY OK (snapshot absent, skipped)")
        return []
    for tag, path in (("a", ROOT / "database" / "database.sql"), ("b", snap_path)):
        db = f"cams_parity_{tag}"
        _mysql("", f"DROP DATABASE IF EXISTS {db}; CREATE DATABASE {db} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;")
        text = re.sub(r"cams_shayan", db, path.read_text(encoding="utf-8"))
        _mysql(db, text)
        con = mysql.connector.connect(host=s.MYSQL_HOST, port=s.MYSQL_PORT, user=s.MYSQL_USER, password=s.MYSQL_PASSWORD, database=db)
        cur = con.cursor()
        cur.execute(INFO_SQL, {"d": db})
        out[tag] = {tuple(str(x) for x in row) for row in cur.fetchall()}
        con.close()
        _mysql("", f"DROP DATABASE {db};")
    return [("only in database.sql", r) for r in sorted(out["a"] - out["b"])] + [("only in snapshot", r) for r in sorted(out["b"] - out["a"])]


if __name__ == "__main__":
    if "--parity" in sys.argv:
        diff = parity()
        for side, row in diff:
            print(side, row)
        print("PARITY OK" if not diff else f"{len(diff)} differences")
        sys.exit(1 if diff else 0)
    from app.core.database import get_cursor, init_db_pool
    init_db_pool()
    with get_cursor() as cur:
        probs = check(cur)
    print("\n".join(probs) or "SCHEMA OK")
    sys.exit(1 if probs else 0)
