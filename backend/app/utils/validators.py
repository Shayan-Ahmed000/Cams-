
"""
CAMS Validation Utilities
=========================
Shared validation helpers for Pakistani mobile numbers and Date of Birth.
Used by Pydantic schemas and business logic.
"""

from datetime import date
from typing import Optional
import re
from app.core.tz import today_local

# ---------------------------------------------------------------------------
# Pakistani Mobile Number - STRICT VALIDATION
# ---------------------------------------------------------------------------

PAKISTAN_MOBILE_REGEX = re.compile(r"03[0-9]{9}")
PAKISTAN_MOBILE_INTL_REGEX = re.compile(r"\+923[0-9]{9}")
PAKISTAN_MOBILE_COUNTRY_REGEX = re.compile(r"923[0-9]{9}")


def is_valid_pakistan_mobile(phone: str) -> bool:
    """
    Accept only:
    03001234567
    Reject spaces, hyphens, letters and all other symbols.
    """
    if not isinstance(phone, str):
        return False

    return bool(PAKISTAN_MOBILE_REGEX.fullmatch(phone))


def normalize_pakistan_mobile(phone: str) -> Optional[str]:
    """
    Strictly validate and normalize Pakistani mobile numbers.
    Accepted formats:
    03001234567
    +923001234567
    923001234567

    Spaces, hyphens and other characters are rejected.
    """
    if not isinstance(phone, str):
        return None

    if PAKISTAN_MOBILE_REGEX.fullmatch(phone):
        return phone

    if PAKISTAN_MOBILE_INTL_REGEX.fullmatch(phone):
        return "0" + phone[3:]

    if PAKISTAN_MOBILE_COUNTRY_REGEX.fullmatch(phone):
        return "0" + phone[2:]

    return None


# ---------------------------------------------------------------------------
# Date of Birth
# ---------------------------------------------------------------------------

def is_valid_dob(dob: date | str, today: Optional[date] = None) -> bool:
    """DOB must not be in the future."""
    if today is None:
        today = today_local()

    if isinstance(dob, str):
        try:
            dob = date.fromisoformat(dob)
        except ValueError:
            return False

    if not isinstance(dob, date):
        return False

    return dob <= today


def calculate_age(dob: date | str, on_date: Optional[date] = None) -> Optional[int]:
    """Calculate completed age in years."""
    if on_date is None:
        on_date = today_local()

    if isinstance(dob, str):
        try:
            dob = date.fromisoformat(dob)
        except ValueError:
            return None

    if not isinstance(dob, date) or dob > on_date:
        return None

    years = on_date.year - dob.year

    if (on_date.month, on_date.day) < (dob.month, dob.day):
        years -= 1

    return years


def get_age_group(age: int) -> Optional[str]:
    """Map age to CAMS age-group labels."""
    if 9 <= age <= 12:
        return "Under-13"
    if 13 <= age <= 15:
        return "Under-16"
    if 16 <= age <= 18:
        return "Under-19"
    if 19 <= age <= 35:
        return "Senior"

    return None


# ---------------------------------------------------------------------------
# Person names  (same rule as frontend/src/utils/validators.js)
# English letters and single spaces only, trimmed, at least 3 letters, max 120.
# ---------------------------------------------------------------------------

PERSON_NAME_REGEX = re.compile(r"[A-Za-z]+(?: [A-Za-z]+)*")
PERSON_NAME_MAX = 120
PERSON_NAME_MIN_LETTERS = 3


def validate_person_name(value: str) -> str:
    """
    Validate and return a trimmed person name.
    Accepts "Hamza Ali"; rejects "Ali123", "@@##", "1221sssa", "A", "Al".
    """
    if not isinstance(value, str):
        raise ValueError("Name must be text.")
    name = value.strip()
    if not name:
        raise ValueError("Name is required.")
    if len(name) > PERSON_NAME_MAX:
        raise ValueError(f"Name must be at most {PERSON_NAME_MAX} characters.")
    if not PERSON_NAME_REGEX.fullmatch(name):
        raise ValueError("Name may contain only English letters and single spaces (no digits or symbols).")
    if len(name.replace(" ", "")) < PERSON_NAME_MIN_LETTERS:
        raise ValueError(f"Name must contain at least {PERSON_NAME_MIN_LETTERS} letters.")
    return name


def validate_optional_person_name(value: Optional[str]) -> Optional[str]:
    """Like validate_person_name but blank / None means "not provided"."""
    if value is None or not str(value).strip():
        return None
    return validate_person_name(value)


# ---------------------------------------------------------------------------
# Entity names (teams, training sessions, inventory items, fees ...)
# ---------------------------------------------------------------------------

ENTITY_NAME_REGEX = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,&'()/+\-]*")


def validate_entity_name(value: str, *, min_letters: int = 2, max_len: int = 150) -> str:
    """Names of things (not people): letters, digits and a few separators; never only symbols/digits."""
    if not isinstance(value, str):
        raise ValueError("Name must be text.")
    name = re.sub(r"\s+", " ", value.strip())
    if not name:
        raise ValueError("Name is required.")
    if len(name) > max_len:
        raise ValueError(f"Must be at most {max_len} characters.")
    if not ENTITY_NAME_REGEX.fullmatch(name):
        raise ValueError("Use letters, digits and simple separators only (no symbols like @ # $ %).")
    if sum(c.isalpha() for c in name) < min_letters:
        raise ValueError(f"Must contain at least {min_letters} letters.")
    return name


# ---------------------------------------------------------------------------
# Strict phone (03XXXXXXXXX only) and password strength
# ---------------------------------------------------------------------------

def validate_pk_phone(value: str) -> str:
    """Exactly 11 digits, starting with 03. No spaces, dashes or +92 forms."""
    if not isinstance(value, str) or not PAKISTAN_MOBILE_REGEX.fullmatch(value.strip()):
        raise ValueError("Invalid Pakistani mobile. Must be 03XXXXXXXXX (11 digits).")
    return value.strip()


def validate_optional_pk_phone(value: Optional[str]) -> Optional[str]:
    if value is None or not str(value).strip():
        return None
    return validate_pk_phone(str(value))


def validate_password_strength(value: str) -> str:
    """Min 8 chars, max 128, at least one letter and one digit."""
    if not isinstance(value, str) or len(value) < 8:
        raise ValueError("Password must be at least 8 characters.")
    if len(value) > 128:
        raise ValueError("Password must be at most 128 characters.")
    if not re.search(r"[A-Za-z]", value) or not re.search(r"\d", value):
        raise ValueError("Password must contain at least one letter and one digit.")
    return value


# ---------------------------------------------------------------------------
# Date helpers
# ---------------------------------------------------------------------------

MIN_PLAYER_AGE = 5
MAX_PLAYER_AGE = 60


def validate_player_dob(value: date) -> date:
    """DOB: not in the future, player aged 5-60."""
    if not is_valid_dob(value):
        raise ValueError("Date of birth cannot be in the future.")
    age = calculate_age(value)
    if age is None or age < MIN_PLAYER_AGE:
        raise ValueError(f"Player must be at least {MIN_PLAYER_AGE} years old.")
    if age > MAX_PLAYER_AGE:
        raise ValueError(f"Please check the date of birth (age over {MAX_PLAYER_AGE}).")
    return value


# ---------------------------------------------------------------------------
# Pydantic Field Validators
# ---------------------------------------------------------------------------

def pakistan_mobile_validator(cls, v: str) -> str:
    """Pydantic field validator for Pakistani mobile numbers."""
    normalized = normalize_pakistan_mobile(v)

    if normalized is None:
        raise ValueError(
            "Invalid Pakistani mobile number. "
            "Use 03001234567 or +923001234567 without spaces or symbols."
        )

    return normalized


def dob_not_future_validator(cls, v: date) -> date:
    """Pydantic field validator ensuring DOB is not in the future."""
    if not is_valid_dob(v):
        raise ValueError("Date of birth cannot be in the future.")

    return v
