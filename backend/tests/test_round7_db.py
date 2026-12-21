"""Round 7: production start-up checks, schema/trigger/FK audit, snapshot parity, migrations, DB TLS options."""
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.core import startup_checks as sc

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent


def cfg(**kw):
    base = dict(JWT_SECRET_KEY="a3f9c1e07b5d42e8961c0fb7d2e45a38c9d17e6b04f2a85d3c7e19b6f08d4a21", MYSQL_PASSWORD="Xk2!pQ9-long-db-pass",
                MYSQL_HOST="127.0.0.1", AUTH_COOKIES=True, ACCESS_TOKEN_EXPIRE_MINUTES=15, COOKIE_SAMESITE="lax", cookie_secure=True,
                CORS_ORIGINS=["https://app.example.com"], DB_SSL=False, SSL_CA=None, REDIS_URL=None, SANDBOX_CALLBACK_SECRET="")
    base.update(kw)
    return SimpleNamespace(**base)


# ---------------------------------------------------------------- production start-up guard
def test_good_production_config_has_no_fatal_problems():
    assert sc.production_problems(cfg()) == []


@pytest.mark.parametrize("secret", ["", "short", "CHANGE-ME-IN-PRODUCTION-use-openssl-rand-hex-32", "x" * 64, "mysecretmysecretmysecretmysecret1234",
                                    "abcabcabcabcabcabcabcabcabcabcabcabc", "password" + "1" * 30])
def test_weak_jwt_secrets_block_startup(secret):
    assert sc.jwt_secret_problem(secret)
    with pytest.raises(RuntimeError, match="Refusing to start"):
        sc.run_production_checks(cfg(JWT_SECRET_KEY=secret))


def test_other_fatal_misconfigurations_block_startup():
    assert sc.production_problems(cfg(MYSQL_HOST="db.internal", MYSQL_PASSWORD="cams_password"))
    assert sc.production_problems(cfg(MYSQL_HOST="db.internal", MYSQL_PASSWORD=""))
    assert not sc.production_problems(cfg(MYSQL_PASSWORD="cams_password"))             # local dev DB: allowed
    assert sc.production_problems(cfg(CORS_ORIGINS=["*"])) and sc.production_problems(cfg(CORS_ORIGINS=[]))
    assert sc.production_problems(cfg(COOKIE_SAMESITE="none", cookie_secure=False))


def test_warnings_for_insecure_but_allowed_setups():
    w = " ".join(sc.production_warnings(cfg(MYSQL_HOST="db.example.com", CORS_ORIGINS=["http://app.example.com"])))
    for needle in ("DB_SSL=false", "REDIS_URL", "plain http://", "SANDBOX_CALLBACK_SECRET"):
        assert needle in w
    assert "DB_SSL=true without SSL_CA" in " ".join(sc.production_warnings(cfg(DB_SSL=True)))
    assert not [x for x in sc.production_warnings(cfg(MYSQL_HOST="db.example.com", DB_SSL=True, SSL_CA="/ca.pem", REDIS_URL="redis://r", SANDBOX_CALLBACK_SECRET="s")) if "DB_SSL" in x]


def test_lifespan_refuses_weak_secret_when_not_debug(monkeypatch):
    import asyncio
    from app import main
    monkeypatch.setattr(main.settings, "DEBUG", False)
    monkeypatch.setattr(main.settings, "JWT_SECRET_KEY", "CHANGE-ME-IN-PRODUCTION-use-openssl-rand-hex-32")

    async def go():
        async with main.lifespan(main.app):
            pass
    with pytest.raises(RuntimeError, match="Refusing to start"):
        asyncio.run(go())


def test_demo_credentials_are_blocked_by_default():
    from app.core.config import Settings
    assert Settings.model_fields["ALLOW_DEMO_CREDENTIALS"].default is False
    assert Settings.model_fields["DEBUG"].default is False


# ---------------------------------------------------------------- DB TLS options
def test_db_ssl_options(monkeypatch, tmp_path):
    from app.core import database as d
    monkeypatch.setattr(d.settings, "DB_SSL", False)
    assert d._ssl_options() == {}
    monkeypatch.setattr(d.settings, "DB_SSL", True)
    monkeypatch.setattr(d.settings, "SSL_CA", str(tmp_path / "missing.pem"))
    with pytest.raises(RuntimeError, match="SSL_CA file not found"):
        d._ssl_options()
    ca = tmp_path / "ca.pem"; ca.write_text("x")
    monkeypatch.setattr(d.settings, "SSL_CA", str(ca))
    o = d._ssl_options()
    assert o.get("ssl_ca") == str(ca) and o.get("ssl_verify_cert") is True
    monkeypatch.setattr(d.settings, "SSL_CA", None)
    assert d._ssl_options()                                      # encrypted, certificate not verified (warned)


# ---------------------------------------------------------------- schema audit (test DB is built from the snapshot)
def test_schema_has_35_tables_8_triggers_unique_provider_ref_and_all_fks():
    from app.core.database import execute_query as q
    from scripts import schema_check
    assert q("SELECT COUNT(*) n FROM information_schema.tables WHERE table_schema=DATABASE() AND table_type='BASE TABLE'", fetch_one=True)["n"] >= 35
    assert q("SELECT COUNT(*) n FROM information_schema.triggers WHERE trigger_schema=DATABASE()", fetch_one=True)["n"] == 8
    from app.core.database import get_cursor
    with get_cursor() as cur:
        assert schema_check.check(cur) == []


def test_no_orphan_rows_and_every_fk_has_a_supporting_index():
    from app.core.database import execute_query as q
    fks = q("SELECT table_name t, column_name c, referenced_table_name rt, referenced_column_name rc FROM information_schema.key_column_usage "
            "WHERE table_schema=DATABASE() AND referenced_table_name IS NOT NULL")
    assert len(fks) >= 40
    for f in fks:
        orphans = q(f"SELECT COUNT(*) n FROM `{f['t']}` x LEFT JOIN `{f['rt']}` y ON x.`{f['c']}`=y.`{f['rc']}` "
                    f"WHERE x.`{f['c']}` IS NOT NULL AND y.`{f['rc']}` IS NULL", fetch_one=True)["n"]
        assert orphans == 0, f
        idx = q("SELECT COUNT(*) n FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name=%s AND column_name=%s AND seq_in_index=1",
                (f["t"], f["c"]), fetch_one=True)["n"]
        assert idx >= 1, f"no index starting with {f['t']}.{f['c']}"


def test_money_columns_are_decimal_not_float():
    from app.core.database import execute_query as q
    bad = q("SELECT table_name t, column_name c FROM information_schema.columns WHERE table_schema=DATABASE() "
            "AND data_type IN ('float','double') AND (column_name LIKE '%amount%' OR column_name LIKE '%fee%' OR column_name LIKE '%price%' OR column_name LIKE '%balance%')")
    assert bad == []


@pytest.mark.skipif(shutil.which("mysql") is None, reason="mysql client not installed")
def test_database_sql_and_snapshot_describe_the_same_schema():
    r = subprocess.run([sys.executable, str(BACKEND / "scripts" / "schema_check.py"), "--parity"], capture_output=True, text=True, cwd=BACKEND)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-500:]
    assert "PARITY OK" in r.stdout


def test_both_schema_files_declare_unique_provider_ref_and_warn_about_destruction():
    files = [ROOT / "database" / n for n in ("database.sql", "cams_shayan_demo_snapshot.sql") if (ROOT / "database" / n).exists()]
    assert files
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert "provider_ref" in text and "UNIQUE" in text.upper()
    head = (ROOT / "database" / "database.sql").read_text(encoding="utf-8")[:3000].upper()
    assert "WARNING" in head and "DROP DATABASE" in head and "BACKUP" in head


# ---------------------------------------------------------------- migrations
def test_migrate_refuses_without_backup_flag_and_is_idempotent(capsys):
    from scripts import migrate
    assert migrate.main(["up"]) == 2
    assert "--i-have-a-backup" in capsys.readouterr().out
    assert migrate.main(["up", "--i-have-a-backup"]) == 0
    assert migrate.main(["up", "--i-have-a-backup"]) == 0                 # second run: nothing pending
    assert all(s == "applied" for _, _, s in migrate.status())


def test_migration_001_repairs_a_database_that_lacks_the_unique_index():
    from app.core.database import execute_write, execute_query as q
    from scripts import migrate
    idx = q("SELECT index_name n FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name='payments' AND column_name='provider_ref' AND non_unique=0", fetch_one=True)["n"]
    execute_write(f"ALTER TABLE payments DROP INDEX `{idx}`")
    execute_write("DELETE FROM schema_migrations WHERE version='001'")
    assert migrate.main(["up", "--i-have-a-backup"]) == 0
    assert q("SELECT COUNT(*) n FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name='payments' AND column_name='provider_ref' AND non_unique=0", fetch_one=True)["n"] == 1


def test_migration_001_refuses_when_duplicates_exist():
    from app.core.database import execute_write, execute_query as q, get_cursor
    from scripts import migrate
    spec_path = migrate.files()[0]
    import importlib.util
    spec = importlib.util.spec_from_file_location("m001", spec_path); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    idx = q("SELECT index_name n FROM information_schema.statistics WHERE table_schema=DATABASE() AND table_name='payments' AND column_name='provider_ref' AND non_unique=0", fetch_one=True)["n"]
    execute_write(f"ALTER TABLE payments DROP INDEX `{idx}`")
    ids = []
    try:
        for i in range(2):
            ids.append(execute_write("INSERT INTO payments (player_id, amount, payment_method, payment_status, transaction_ref, provider_ref) "
                                     "VALUES (1, 10, 'EASYPAISA', 'PENDING', %s, 'DUP-PR')", (f"DUP-T{i}-{id(spec)}",), return_lastrowid=True))
        with pytest.raises(RuntimeError, match="duplicate provider_ref"):
            with get_cursor() as cur:
                mod.upgrade(cur)
    finally:
        for i in ids:
            execute_write("DELETE FROM payments WHERE payment_id=%s", (i,))
        execute_write("ALTER TABLE payments ADD UNIQUE KEY uq_pay_provider_ref (provider_ref)")


def test_migrate_script_files_compile_and_migrations_are_numbered_in_order():
    from scripts import migrate
    names = [p.name for p in migrate.files()]
    assert names == sorted(names) and names[0].startswith("001_")
