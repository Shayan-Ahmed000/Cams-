"""Application time zone (default Asia/Karachi, UTC+05:00).

ONE convention for the whole app: a datetime that comes out of / goes into MySQL is naive *wall-clock time in
APP_TIMEZONE*. The pool pins every connection to the same zone (`SET time_zone`), so NOW(), CURRENT_TIMESTAMP and
CURDATE() agree with the Python helpers below; the API labels what it returns with an explicit offset (+05:00).
"""
import re
from datetime import date, datetime, timedelta, timezone, tzinfo
from typing import Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TIMEZONE = "Asia/Karachi"
_OFFSET_RE = re.compile(r"^([+-])(\d{2}):(\d{2})$")


def resolve_timezone(name: Optional[str]) -> tzinfo:
    """IANA name ("Asia/Karachi") or a fixed offset ("+05:00"). Raises ValueError for anything else."""
    name = (name or DEFAULT_TIMEZONE).strip()
    m = _OFFSET_RE.match(name)
    if m:
        delta = timedelta(hours=int(m.group(2)), minutes=int(m.group(3)))
        return timezone(-delta if m.group(1) == "-" else delta)
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        if name == DEFAULT_TIMEZONE:                 # Windows without the `tzdata` package: Pakistan has no DST
            return timezone(timedelta(hours=5), "PKT")
        raise ValueError(f"APP_TIMEZONE '{name}' is not a known time zone (use e.g. Asia/Karachi or +05:00)")


def app_tz() -> tzinfo:
    from app.core.config import get_settings
    return resolve_timezone(get_settings().APP_TIMEZONE)


def now_local() -> datetime:
    """Aware 'now' in APP_TIMEZONE."""
    return datetime.now(app_tz())


def now_local_naive() -> datetime:
    """Naive wall-clock 'now' in APP_TIMEZONE - what the DB columns hold."""
    return now_local().replace(tzinfo=None)


def today_local() -> date:
    return now_local().date()


def localize(value: datetime) -> datetime:
    """Naive -> labelled as APP_TIMEZONE (the DB convention); aware -> converted to APP_TIMEZONE."""
    if value.tzinfo is None:
        return value.replace(tzinfo=app_tz())
    return value.astimezone(app_tz())


def mysql_offset() -> str:
    """Current UTC offset of APP_TIMEZONE as MySQL wants it for `SET time_zone`, e.g. '+05:00'."""
    off = now_local().utcoffset() or timedelta(0)
    minutes = int(off.total_seconds() // 60)
    sign = "-" if minutes < 0 else "+"
    minutes = abs(minutes)
    return f"{sign}{minutes // 60:02d}:{minutes % 60:02d}"
