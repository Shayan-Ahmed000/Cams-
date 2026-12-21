"""
CAMS MySQL Connection Pool
Uses mysql-connector-python ONLY (no ORM).
"""

from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Generator, Any, Optional, List, Dict, Tuple
import logging
from pathlib import Path

from mysql.connector.constants import ClientFlag
from mysql.connector import pooling, Error as MySQLError
from mysql.connector.pooling import PooledMySQLConnection

from app.core.config import get_settings
from app.core.tz import localize, mysql_offset

logger = logging.getLogger(__name__)
settings = get_settings()

_pool: Optional[pooling.MySQLConnectionPool] = None


def _ssl_options() -> Dict[str, Any]:
    """Optional TLS for hosted MySQL. Off by default so local MySQL keeps working."""
    if not getattr(settings, "DB_SSL", False):
        return {}
    opts: Dict[str, Any] = {"ssl_disabled": False}
    ca = (getattr(settings, "SSL_CA", None) or "").strip()
    if ca:
        if not Path(ca).is_file():
            raise RuntimeError(f"SSL_CA file not found: {ca}")
        opts["ssl_ca"] = ca
        opts["ssl_verify_cert"] = True
    else:
        logger.warning("DB_SSL=true without SSL_CA: connection is encrypted but the server certificate is not verified")
    return opts


def init_db_pool() -> None:
    """Initialize the global connection pool. Call once at startup."""
    global _pool
    if _pool is not None:
        return
    try:
        _pool = pooling.MySQLConnectionPool(
            pool_name=settings.MYSQL_POOL_NAME,
            pool_size=settings.MYSQL_POOL_SIZE,
            pool_reset_session=True,
            host=settings.MYSQL_HOST,
            port=settings.MYSQL_PORT,
            user=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD,
            database=settings.MYSQL_DATABASE,
            charset="utf8mb4",
            collation="utf8mb4_unicode_ci",
            autocommit=False,
            use_pure=True,
            # rowcount = rows MATCHED by the WHERE clause (not only changed ones): conditional UPDATEs are used as
            # compare-and-set guards, and re-saving identical values must not look like "lost the race".
            client_flags=[ClientFlag.FOUND_ROWS],
            **_ssl_options(),
        )
        logger.info("MySQL connection pool initialized (size=%s)", settings.MYSQL_POOL_SIZE)
    except MySQLError as e:
        logger.error("Failed to create MySQL pool: %s", e)
        raise


def get_pool() -> pooling.MySQLConnectionPool:
    if _pool is None:
        init_db_pool()
    assert _pool is not None
    return _pool


def _pin_session_timezone(conn) -> None:
    """Every checkout: NOW(), CURRENT_TIMESTAMP, CURDATE() and TIMESTAMP columns follow APP_TIMEZONE (Asia/Karachi
    = +05:00), not the MySQL server's zone. Done per checkout because pool_reset_session wipes session variables."""
    cur = conn.cursor()
    try:
        cur.execute("SET time_zone = %s", (mysql_offset(),))
    finally:
        cur.close()


@contextmanager
def get_connection() -> Generator[PooledMySQLConnection, None, None]:
    """
    Context manager that yields a pooled connection and always returns it.
    Usage:
        with get_connection() as conn:
            with conn.cursor(dictionary=True) as cur:
                cur.execute(...)
            conn.commit()
    """
    conn = get_pool().get_connection()
    try:
        _pin_session_timezone(conn)
        yield conn
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()  # returns to pool


@contextmanager
def get_cursor(dictionary: bool = True, buffered: bool = True):
    """
    Convenience context manager: connection + dictionary cursor.
    Automatically commits on clean exit, rolls back on exception.
    """
    with get_connection() as conn:
        cursor = conn.cursor(dictionary=dictionary, buffered=buffered)
        try:
            yield cursor
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            cursor.close()



def _fmt_time(td: timedelta) -> str:
    """MySQL TIME columns come back as timedelta; the API/JSON should show HH:MM:SS."""
    total = int(td.total_seconds())
    sign = "-" if total < 0 else ""
    total = abs(total)
    return f"{sign}{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"


def _normalize_row(row):
    if isinstance(row, dict):
        for k, v in row.items():
            if isinstance(v, timedelta):
                row[k] = _fmt_time(v)
            elif isinstance(v, datetime) and v.tzinfo is None:
                row[k] = localize(v)       # DB datetimes are APP_TIMEZONE wall-clock -> JSON carries "+05:00"
    return row


def execute_query(
    query: str,
    params: Optional[Tuple | Dict | List] = None,
    fetch_one: bool = False,
    fetch_all: bool = True,
) -> Any:
    """
    Execute a parameterized SELECT and return results.
    Never use string formatting for values — always pass params.
    """
    with get_cursor() as cur:
        cur.execute(query, params or ())
        if fetch_one:
            return _normalize_row(cur.fetchone())
        if fetch_all:
            return [_normalize_row(r) for r in cur.fetchall()]
        return None


def execute_write(
    query: str,
    params: Optional[Tuple | Dict | List] = None,
    return_lastrowid: bool = False,
) -> Optional[int]:
    """
    Execute INSERT / UPDATE / DELETE.
    Returns lastrowid when requested (for INSERT).
    """
    with get_cursor() as cur:
        cur.execute(query, params or ())
        if return_lastrowid:
            return cur.lastrowid
        return cur.rowcount


def execute_many(query: str, params_list: List[Tuple | Dict]) -> int:
    """Executemany for bulk inserts."""
    with get_cursor() as cur:
        cur.executemany(query, params_list)
        return cur.rowcount


def check_db_health() -> bool:
    try:
        row = execute_query("SELECT 1 AS ok", fetch_one=True)
        return row is not None and row.get("ok") == 1
    except Exception as e:
        logger.error("DB health check failed: %s", e)
        return False


def ensure_auth_tables() -> None:
    """Create additive authentication tables for existing installations."""
    with get_cursor(dictionary=False) as cur:
        cur.execute("""
            CREATE TABLE IF NOT EXISTS email_verification_codes (
                verification_id INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
                user_id INT UNSIGNED NOT NULL,
                code_hash CHAR(64) NOT NULL,
                expires_at DATETIME NOT NULL,
                attempts TINYINT UNSIGNED NOT NULL DEFAULT 0,
                is_used BOOLEAN NOT NULL DEFAULT FALSE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                CONSTRAINT fk_email_verification_user FOREIGN KEY (user_id) REFERENCES users(user_id)
                    ON DELETE CASCADE ON UPDATE CASCADE,
                INDEX idx_email_verification_user (user_id),
                INDEX idx_email_verification_expiry (expires_at)
            ) ENGINE=InnoDB
        """)


def ensure_payment_constraints() -> None:
    """Make sure payments.provider_ref is UNIQUE (older databases lack the index). Additive and safe:
    nothing is changed when the index exists or when duplicate provider_ref values would make it fail."""
    try:
        with get_cursor() as cur:
            cur.execute(
                "SELECT COUNT(*) AS n FROM information_schema.statistics "
                "WHERE table_schema = DATABASE() AND table_name = 'payments' AND column_name = 'provider_ref' "
                "AND non_unique = 0 AND index_name <> 'PRIMARY'"
            )
            if (cur.fetchone() or {}).get("n", 0):
                return
            cur.execute("UPDATE payments SET provider_ref = NULL WHERE provider_ref = ''")
            cur.execute("SELECT COUNT(*) AS n FROM (SELECT provider_ref FROM payments WHERE provider_ref IS NOT NULL "
                        "GROUP BY provider_ref HAVING COUNT(*) > 1) d")
            if (cur.fetchone() or {}).get("n", 0):
                logger.warning("payments.provider_ref has duplicate values - UNIQUE index NOT added; clean them up first")
                return
            cur.execute("ALTER TABLE payments ADD UNIQUE KEY uq_pay_provider_ref (provider_ref)")
            logger.info("Added UNIQUE index uq_pay_provider_ref on payments.provider_ref")
    except MySQLError as e:  # never block start-up because of this guard
        logger.warning("Could not verify payments.provider_ref unique index: %s", e)
