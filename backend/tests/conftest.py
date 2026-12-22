"""
Test setup for CAMS.

* Uses a SEPARATE database (default `cams_test`) that is dropped and rebuilt from
  database/cams_shayan_demo_snapshot.sql at the start of every test run.
  The live database is never touched; the run aborts if the test DB name equals it.
* Every test client is created with `with TestClient(app) as client:` so the FastAPI
  lifespan runs (it creates the `email_verification_codes` table).

Optional environment variables:
  TEST_MYSQL_DATABASE  (default cams_test)
  TESTING / SANDBOX_CALLBACK_SECRET are set here (callbacks need a secret even in dev).
  TEST_MYSQL_USER / TEST_MYSQL_PASSWORD / TEST_MYSQL_HOST / TEST_MYSQL_PORT
      (default: the MYSQL_* values from .env / .env.example). The user needs CREATE/DROP rights.
"""
import os
import re
import sys
import uuid
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

# ---- environment must be set BEFORE the app (and its cached settings) is imported -------------
TEST_DB = os.environ.get("TEST_MYSQL_DATABASE", "cams_test")
os.environ["MYSQL_DATABASE"] = TEST_DB
for src, dst in (("TEST_MYSQL_USER", "MYSQL_USER"), ("TEST_MYSQL_PASSWORD", "MYSQL_PASSWORD"),
                 ("TEST_MYSQL_HOST", "MYSQL_HOST"), ("TEST_MYSQL_PORT", "MYSQL_PORT")):
    if os.environ.get(src):
        os.environ[dst] = os.environ[src]
os.environ["DEBUG"] = "true"
os.environ["TESTING"] = "1"             # test-suite marker (Settings.TESTING); production start-up refuses it
CALLBACK_SECRET = "test-callback-secret"
os.environ["SANDBOX_CALLBACK_SECRET"] = CALLBACK_SECRET   # callbacks are disabled without a secret, even in dev
os.environ["SMTP_HOST"] = ""            # no real email in tests
os.environ["GOOGLE_CLIENT_ID"] = "test-client.apps.googleusercontent.com"
os.environ["ENSURE_DEMO_ACCOUNTS"] = "false"
os.environ["RATE_LIMIT_ENABLED"] = "false"   # test-suite logs in hundreds of times from one IP; test_round5 turns it on explicitly

SNAPSHOT = BACKEND.parent / "database" / "cams_shayan_demo_snapshot.sql"
SAMPLE_DATA = BACKEND.parent / "database" / "sample_data.sql"
if not SNAPSHOT.exists():
    SNAPSHOT = BACKEND.parent / "database" / "database.sql"
PASSWORD = "Password@123"

from app.core.config import get_settings  # noqa: E402

settings = get_settings()
if settings.MYSQL_DATABASE != TEST_DB or TEST_DB in ("cams_shayan", ""):
    raise RuntimeError(f"Refusing to run tests against database '{settings.MYSQL_DATABASE}'")


def _statements(sql_text: str):
    """Split a mysqldump file into statements, honouring `DELIMITER` lines (triggers)."""
    delim, buf = ";", []
    for line in sql_text.splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("DELIMITER "):
            delim = stripped.split(None, 1)[1]
            continue
        if not buf and (not stripped or stripped.startswith("--")):
            continue
        buf.append(line)
        if stripped.endswith(delim):
            stmt = "\n".join(buf).rstrip()
            stmt = stmt[: -len(delim)].rstrip()
            buf = []
            if stmt:
                yield stmt
    if buf:
        yield "\n".join(buf)


def _build_test_database():
    import mysql.connector

    conn = mysql.connector.connect(host=settings.MYSQL_HOST, port=settings.MYSQL_PORT,
                                   user=settings.MYSQL_USER, password=settings.MYSQL_PASSWORD,
                                   autocommit=True)
    cur = conn.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS `{TEST_DB}`")
    cur.execute(f"CREATE DATABASE `{TEST_DB}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
    cur.execute(f"USE `{TEST_DB}`")

    def _run_sql_file(path, label):
        for idx, stmt in enumerate(_statements(path.read_text(encoding="utf-8")), 1):
            if re.match(r"(?is)^\s*(USE|CREATE\s+DATABASE)\b", stmt):
                continue
            try:
                cur.execute(stmt)
            except Exception as exc:
                snippet = " ".join(stmt.split())[:300]
                raise RuntimeError(f"{label} statement #{idx} failed: {exc}\nSQL: {snippet}") from exc

    _run_sql_file(SNAPSHOT, SNAPSHOT.name)
    if SNAPSHOT.name == "database.sql" and SAMPLE_DATA.exists():
        _run_sql_file(SAMPLE_DATA, SAMPLE_DATA.name)
    cur.execute("""INSERT IGNORE INTO academies (academy_id, name, primary_email, primary_phone)
    VALUES (1, 'CAMS Academy', 'admin@cams.local', '03000000000')""")
    cur.execute("""INSERT IGNORE INTO branches (branch_id, academy_id, name, code, address_line1, area, is_active)
    VALUES
        (1, 1, 'Main Branch', 'MAIN', 'Main Road', 'Karachi', 1),
        (2, 1, 'Gulshan Branch', 'GUL', 'Main Road', 'Karachi', 1),
        (3, 1, 'Nazimabad Branch', 'NAZ', 'Main Road', 'Karachi', 1)""")
    cur.execute("""INSERT IGNORE INTO users (user_id, email, password_hash, full_name, role, branch_id, is_active)
    VALUES (1, 'admin@cams.local', 'test-hash', 'Admin User', 'OWNER', 1, 1)""")
    if SNAPSHOT.name == "database.sql":
        cur.execute(
            """INSERT IGNORE INTO players (player_id, user_id, branch_id, date_of_birth, admission_date, status)
            SELECT 1, u.user_id, 1, '2008-01-01', CURDATE(), 'ACTIVE'
            FROM users u
            WHERE u.email = 'player.ahmed@email.com'
            LIMIT 1"""
        )
        cur.execute("""INSERT IGNORE INTO payments (payment_id, player_fee_id, player_id, amount, payment_method, payment_status, transaction_ref, paid_at)
        VALUES (9001, NULL, 1, 2500.00, 'COD', 'PENDING', 'COD-CI-9001', NULL)""")
        cur.execute("""INSERT IGNORE INTO equipment_orders (order_id, player_id, branch_id, order_status, payment_status, total_amount, payment_method, payment_id, notes)
        VALUES (9001, 1, 1, 'PENDING', 'PENDING', 2500.00, 'COD', 9001, 'CI COD seed order')""")
    cur.close()
    conn.close()


@pytest.fixture(scope="session", autouse=True)
def _database():
    _build_test_database()
    from app.core.database import init_db_pool
    init_db_pool()
    from app.core.demo_accounts import ensure_demo_accounts
    ensure_demo_accounts()
    from app.core.database import execute_write
    execute_write(
        "UPDATE users SET branch_id = 1 WHERE email IN (%s, %s) AND EXISTS (SELECT 1 FROM branches WHERE branch_id = 1)",
        ("manager.gulshan@shayancricket.pk", "accounts.gulshan@shayancricket.pk"),
    )
    yield


@pytest.fixture(scope="session")
def client(_database):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:      # runs the lifespan (creates email_verification_codes)
        yield c


@pytest.fixture(autouse=True)
def _fresh_cookie_jar(request):
    """The session-scoped client keeps cookies; every test starts logged out (cookie auth is the default)."""
    if "client" in request.fixturenames:
        request.getfixturevalue("client").cookies.clear()
    yield


def signed_callback(body: dict, secret: str = CALLBACK_SECRET) -> dict:
    """Return `body` plus the HMAC `signature` a real provider would send."""
    from app.services.payment_gateways import callback_signature
    return {**body, "signature": callback_signature(secret, body)}


def login(client, email, password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


_token_cache = {}


@pytest.fixture(scope="session")
def auth(client):
    """auth('owner@shayancricket.pk') -> {'Authorization': 'Bearer ...'}"""
    def _auth(email):
        if email in _token_cache:   # a test may have revoked sessions (logout, password reset, rotation): log in again then
            from app.core.security import decode_token
            from app.services.auth_service import session_is_live
            claims = decode_token(_token_cache[email]["Authorization"].split(" ", 1)[1]) or {}
            if not session_is_live(int(claims.get("sub", 0)), claims.get("sid")):
                del _token_cache[email]
        if email not in _token_cache:
            r = login(client, email)
            assert r.status_code == 200, f"{email}: {r.status_code} {r.text}"
            _token_cache[email] = {"Authorization": "Bearer " + r.json()["access_token"]}
        return _token_cache[email]
    return _auth


@pytest.fixture()
def unique_email():
    return lambda prefix="t": f"{prefix}.{uuid.uuid4().hex[:10]}@example.com"


OWNER = "owner@shayancricket.pk"
GULSHAN = "manager.gulshan@shayancricket.pk"
DHA = "manager.dha@shayancricket.pk"
NNZ = "manager.nnz@shayancricket.pk"
NAZIMABAD = "manager.nazimabad@shayancricket.pk"
COACH = "coach.asif@shayancricket.pk"
COACH2 = "coach.hamza@shayancricket.pk"
ACCOUNTANT = "accounts.gulshan@shayancricket.pk"
PLAYER = "player.ahmed@email.com"
PARENT = "parent.hassan@email.com"
PARENT_ALI = "parent.ali@shayancricket.pk"
