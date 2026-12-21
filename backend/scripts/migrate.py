"""Versioned schema upgrades. Usage (from backend/):
    python scripts/migrate.py status
    python scripts/migrate.py baseline                 # DB created from the latest database.sql: record all as applied
    python scripts/migrate.py up --dry-run             # show what would run and flag destructive statements
    python scripts/migrate.py up --i-have-a-backup     # apply pending migrations in order
    python scripts/migrate.py up --i-have-a-backup --allow-destructive   # needed when a pending file drops/truncates/deletes

Safety: a migration that fails is NOT recorded and stops the run (later files are not attempted). MySQL commits DDL
(ALTER/CREATE/DROP) implicitly, so a failed DDL step cannot be rolled back - that is why a backup is mandatory and why
migration files must be idempotent (re-running a fixed file is safe). Two runners racing cannot both record a version (PRIMARY KEY on schema_migrations).
"""
import argparse
import hashlib
import importlib.util
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.database import get_cursor, init_db_pool  # noqa: E402

MIGRATIONS = Path(__file__).resolve().parents[2] / "database" / "migrations"


def files():
    return sorted(p for p in MIGRATIONS.iterdir() if p.suffix in (".sql", ".py") and p.stem[:3].isdigit())


def checksum(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def ensure_table(cur):
    cur.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations (version VARCHAR(10) PRIMARY KEY, name VARCHAR(150) NOT NULL, "
        "checksum VARCHAR(32) NOT NULL, applied_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP) ENGINE=InnoDB"
    )


def applied(cur):
    cur.execute("SELECT version, name, checksum FROM schema_migrations ORDER BY version")
    return {r["version"]: r for r in cur.fetchall()}


def status():
    with get_cursor() as cur:
        ensure_table(cur)
        done = applied(cur)
    rows = []
    for p in files():
        v = p.stem[:3]
        state = "pending"
        if v in done:
            state = "applied" if done[v]["checksum"] == checksum(p) else "APPLIED-BUT-FILE-CHANGED"
        rows.append((v, p.name, state))
    return rows


def run_one(cur, p: Path) -> str:
    if p.suffix == ".py":
        spec = importlib.util.spec_from_file_location(p.stem, p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return str(mod.upgrade(cur) or "ok")
    sql = "\n".join(l for l in p.read_text(encoding="utf-8").splitlines() if not l.strip().startswith("--"))
    for stmt in (s.strip() for s in sql.split(";")):
        if stmt:
            cur.execute(stmt)
    return "ok"


DESTRUCTIVE = re.compile(
    r"\b(DROP\s+(TABLE|DATABASE|SCHEMA|COLUMN|INDEX|FOREIGN\s+KEY|TRIGGER|CONSTRAINT|CHECK)|TRUNCATE|"
    r"DELETE\s+FROM(?![^;]*\bWHERE\b)|ALTER\s+TABLE\s+\w+\s+MODIFY|RENAME\s+TABLE)\b", re.I)


def destructive_hits(p: Path) -> list:
    """Destructive statements found in a migration file (comments stripped). Heuristic, deliberately conservative."""
    text = p.read_text(encoding="utf-8")
    text = re.sub(r"--[^\n]*|#[^\n]*", "", text) if p.suffix == ".sql" else text
    return sorted({re.sub(r"\s+", " ", m.group(0)).upper() for m in DESTRUCTIVE.finditer(text)})


def record(cur, p: Path):
    cur.execute("INSERT INTO schema_migrations (version, name, checksum) VALUES (%s, %s, %s)", (p.stem[:3], p.name, checksum(p)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["status", "baseline", "up"])
    ap.add_argument("--i-have-a-backup", action="store_true")
    ap.add_argument("--allow-destructive", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    init_db_pool()
    if a.command == "status":
        for v, n, st in status():
            print(f"{v}  {st:<26} {n}")
        return 0
    if a.command == "baseline":
        with get_cursor() as cur:
            ensure_table(cur)
            done = applied(cur)
            for p in files():
                if p.stem[:3] not in done:
                    record(cur, p)
        print("baseline recorded")
        return 0
    states = {n: st for _, n, st in status()}
    pending = [p for p in files() if states[p.name] == "pending"]
    risky = {p.name: destructive_hits(p) for p in pending if destructive_hits(p)}
    if a.dry_run:
        for p in pending:
            flag = f"   DESTRUCTIVE: {', '.join(risky[p.name])}" if p.name in risky else ""
            print(f"would apply {p.name}{flag}")
        print(f"{len(pending)} pending" if pending else "nothing pending")
        return 0
    if not a.i_have_a_backup:
        print("Refusing to change the schema without --i-have-a-backup (mysqldump your database first).")
        return 2
    if risky and not a.allow_destructive:
        for n, h in risky.items():
            print(f"BLOCKED: {n} contains destructive statements: {', '.join(h)}")
        print("Re-run with --allow-destructive after checking the backup restores.")
        return 3
    for n, st in states.items():
        if st == "APPLIED-BUT-FILE-CHANGED":
            print(f"WARNING: {n} was edited after it was applied")
    for p in pending:
        try:
            with get_cursor() as cur:
                ensure_table(cur)
                if p.stem[:3] in applied(cur):
                    continue
                msg = run_one(cur, p)
                record(cur, p)
            print(f"applied {p.name}: {msg}")
        except Exception as e:
            print(f"FAILED {p.name}: {type(e).__name__}: {e}")
            print("Not recorded as applied; later migrations were NOT run. DDL already executed cannot be rolled back - "
                  "fix the file (keep it idempotent) or restore your backup, then re-run.")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
