"""v5: migrate.py safety (destructive guard, failure handling, dry-run) and migration 002 idempotency."""
import pytest

from app.core.database import execute_query as q, execute_write


@pytest.fixture()
def mig(tmp_path, monkeypatch):
    from scripts import migrate
    real = migrate.MIGRATIONS
    d = tmp_path / "m"
    d.mkdir()
    for p in real.iterdir():
        if p.stem[:3].isdigit():
            (d / p.name).write_bytes(p.read_bytes())
    monkeypatch.setattr(migrate, "MIGRATIONS", d)
    migrate.main(["up", "--i-have-a-backup"])          # bring the real ones up to date first
    yield migrate, d
    execute_write("DELETE FROM schema_migrations WHERE version >= '990'")
    execute_write("DROP TABLE IF EXISTS _mig_probe")


def test_dry_run_changes_nothing_and_flags_destructive(mig, capsys):
    m, d = mig
    (d / "990_drop.sql").write_text("DROP TABLE IF EXISTS _mig_probe;\n")
    assert m.main(["up", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "would apply 990_drop.sql" in out and "DESTRUCTIVE" in out
    assert not q("SELECT 1 FROM schema_migrations WHERE version='990'")


@pytest.mark.parametrize("sql", ["DROP TABLE x;", "TRUNCATE TABLE x;", "DELETE FROM x;", "ALTER TABLE x DROP COLUMN y;",
                                 "drop database z;", "RENAME TABLE a TO b;"])
def test_destructive_statements_are_blocked_without_flag(mig, sql, capsys):
    m, d = mig
    (d / "990_x.sql").write_text(sql + "\n")
    assert m.destructive_hits(d / "990_x.sql")
    assert m.main(["up", "--i-have-a-backup"]) == 3
    assert "BLOCKED" in capsys.readouterr().out
    assert not q("SELECT 1 FROM schema_migrations WHERE version='990'")


def test_safe_statements_are_not_flagged(mig):
    m, d = mig
    (d / "990_ok.sql").write_text("-- DROP TABLE in a comment is fine\nCREATE TABLE IF NOT EXISTS _mig_probe (id INT);\n"
                                  "DELETE FROM _mig_probe WHERE id = 1;\n")
    assert m.destructive_hits(d / "990_ok.sql") == []
    assert m.main(["up", "--i-have-a-backup"]) == 0


def test_allow_destructive_applies_and_records(mig):
    m, d = mig
    (d / "990_d.sql").write_text("CREATE TABLE IF NOT EXISTS _mig_probe (id INT);\nDROP TABLE _mig_probe;\n")
    assert m.main(["up", "--i-have-a-backup", "--allow-destructive"]) == 0
    assert q("SELECT 1 FROM schema_migrations WHERE version='990'")


def test_failed_migration_is_not_recorded_and_stops_the_run(mig, capsys):
    m, d = mig
    (d / "990_bad.sql").write_text("CREATE TABLE _mig_probe (id INT);\nINSERT INTO no_such_table VALUES (1);\n")
    (d / "991_after.sql").write_text("CREATE TABLE IF NOT EXISTS _mig_probe2 (id INT);\n")
    try:
        assert m.main(["up", "--i-have-a-backup"]) == 1
        out = capsys.readouterr().out
        assert "FAILED 990_bad.sql" in out and "NOT run" in out
        assert not q("SELECT 1 FROM schema_migrations WHERE version IN ('990','991')")
        assert not q("SELECT 1 FROM information_schema.tables WHERE table_schema=DATABASE() AND table_name='_mig_probe2'")
        # fixing the file (idempotent) lets the same version apply cleanly
        (d / "990_bad.sql").write_text("CREATE TABLE IF NOT EXISTS _mig_probe (id INT);\n")
        assert m.main(["up", "--i-have-a-backup"]) == 0
        assert q("SELECT COUNT(*) n FROM schema_migrations WHERE version IN ('990','991')", fetch_one=True)["n"] == 2
    finally:
        execute_write("DROP TABLE IF EXISTS _mig_probe2")


def test_edited_after_apply_is_reported(mig, capsys):
    m, d = mig
    (d / "990_e.sql").write_text("CREATE TABLE IF NOT EXISTS _mig_probe (id INT);\n")
    assert m.main(["up", "--i-have-a-backup"]) == 0
    (d / "990_e.sql").write_text("CREATE TABLE IF NOT EXISTS _mig_probe (id INT, n INT);\n")
    assert m.main(["up", "--i-have-a-backup"]) == 0
    assert "edited after it was applied" in capsys.readouterr().out


def test_real_migrations_have_no_unflagged_surprises():
    from scripts import migrate
    assert all(migrate.destructive_hits(p) == [] for p in migrate.files())


def test_migration_002_is_idempotent_and_repairs_a_missing_column():
    from scripts import migrate
    execute_write("ALTER TABLE refresh_tokens DROP INDEX idx_refresh_family")
    execute_write("ALTER TABLE refresh_tokens DROP COLUMN family_id")
    execute_write("DELETE FROM schema_migrations WHERE version='002'")
    try:
        assert migrate.main(["up", "--i-have-a-backup"]) == 0
        assert q("SELECT COUNT(*) n FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='refresh_tokens' AND column_name='family_id'", fetch_one=True)["n"] == 1
        # run the upgrade a second time directly: must be a no-op, never an error
        import importlib.util
        p = next(x for x in migrate.files() if x.name.startswith("002_"))
        spec = importlib.util.spec_from_file_location("m002", p); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        from app.core.database import get_cursor
        with get_cursor() as cur:
            assert mod.upgrade(cur) == "already applied"
    finally:
        pass
