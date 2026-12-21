"""
Shared / common Pydantic schemas
"""

from datetime import date, datetime, time, timedelta
from typing import Optional, List, Generic, TypeVar, Literal
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.utils.validators import (
    validate_person_name,
    validate_optional_person_name,
    validate_entity_name,
    validate_pk_phone,
    validate_optional_pk_phone,
    validate_password_strength,
    validate_player_dob,
)
from app.core.tz import today_local

T = TypeVar("T")


class PaginationParams(BaseModel):
    page: int = Field(1, ge=1)
    page_size: int = Field(20, ge=1, le=100)


class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    page_size: int
    pages: int


class MessageResponse(BaseModel):
    message: str
    detail: Optional[str] = None


# ---------------------------------------------------------------------------
# Branch
# ---------------------------------------------------------------------------

class BranchBase(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    code: str = Field(..., min_length=2, max_length=20)
    address_line1: str = Field(..., min_length=5, max_length=200)
    address_line2: Optional[str] = None
    area: str = Field(..., min_length=2, max_length=100)
    city: str = "Karachi"
    postal_code: Optional[str] = None
    phone: str
    email: Optional[str] = None
    capacity_players: Optional[int] = Field(200, ge=1, le=5000)

    @field_validator("name")
    @classmethod
    def validate_branch_name(cls, v: str) -> str:
        return validate_entity_name(v, max_len=100)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: str) -> str:
        return validate_pk_phone(v)


class BranchCreate(BranchBase):
    pass


class BranchUpdate(BaseModel):
    name: Optional[str] = None
    address_line1: Optional[str] = None
    address_line2: Optional[str] = None
    area: Optional[str] = None
    postal_code: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    capacity_players: Optional[int] = Field(None, ge=1, le=5000)
    is_active: Optional[bool] = None
    manager_user_id: Optional[int] = None

    @field_validator("name")
    @classmethod
    def validate_branch_name(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else validate_entity_name(v, max_len=100)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else validate_pk_phone(v)


class BranchOut(BranchBase):
    branch_id: int
    academy_id: int
    manager_user_id: Optional[int] = None
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Player
# ---------------------------------------------------------------------------

class PlayerCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., max_length=120)
    phone: Optional[str] = None
    branch_id: int
    date_of_birth: date
    gender: Literal["MALE", "FEMALE", "OTHER"] = "MALE"
    blood_group: Optional[str] = Field(None, max_length=5)
    batting_style: Literal["RIGHT_HAND", "LEFT_HAND"] = "RIGHT_HAND"
    bowling_style: Optional[str] = Field(None, max_length=50)
    player_role: Literal["BATSMAN", "BOWLER", "ALL_ROUNDER", "WICKET_KEEPER"] = "BATSMAN"
    jersey_number: Optional[int] = Field(None, ge=0, le=999)
    height_cm: Optional[int] = Field(None, ge=50, le=250)
    weight_kg: Optional[float] = Field(None, ge=10, le=200)
    fitness_notes: Optional[str] = None
    medical_notes: Optional[str] = None
    admission_date: Optional[date] = None

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        return validate_person_name(v)

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return validate_password_strength(v)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_pk_phone(v)

    @field_validator("date_of_birth")
    @classmethod
    def validate_dob(cls, v: date) -> date:
        return validate_player_dob(v)

    @model_validator(mode="after")
    def validate_admission(self):
        if self.admission_date is not None:
            if self.admission_date > today_local():
                raise ValueError("Admission date cannot be in the future.")
            if self.admission_date < self.date_of_birth:
                raise ValueError("Admission date cannot be before the date of birth.")
        return self


class PlayerUpdate(BaseModel):
    branch_id: Optional[int] = None
    full_name: Optional[str] = None
    phone: Optional[str] = None
    batting_style: Optional[Literal["RIGHT_HAND", "LEFT_HAND"]] = None
    bowling_style: Optional[str] = Field(None, max_length=50)
    player_role: Optional[Literal["BATSMAN", "BOWLER", "ALL_ROUNDER", "WICKET_KEEPER"]] = None
    jersey_number: Optional[int] = Field(None, ge=0, le=999)
    height_cm: Optional[int] = Field(None, ge=50, le=250)
    weight_kg: Optional[float] = Field(None, ge=10, le=200)
    fitness_notes: Optional[str] = None
    medical_notes: Optional[str] = None
    status: Optional[Literal["ACTIVE", "INACTIVE", "SUSPENDED", "GRADUATED", "TRANSFERRED"]] = None

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else validate_person_name(v)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else validate_pk_phone(v)


class PlayerOut(BaseModel):
    player_id: int
    user_id: int
    branch_id: int
    full_name: str
    email: str
    phone: Optional[str] = None
    date_of_birth: date
    age: Optional[int] = None
    gender: str
    batting_style: Optional[str] = None
    bowling_style: Optional[str] = None
    player_role: Optional[str] = None
    jersey_number: Optional[int] = None
    status: str
    admission_date: date
    branch_name: Optional[str] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Parent
# ---------------------------------------------------------------------------

class ParentCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., max_length=120)
    phone: Optional[str] = None
    emergency_contact: Optional[str] = None
    relationship_notes: Optional[str] = Field(None, max_length=500)
    player_ids: List[int] = Field(..., min_length=1)  # at least one linked player

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        return validate_person_name(v)

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return validate_password_strength(v)

    @field_validator("phone", "emergency_contact")
    @classmethod
    def validate_phones(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_pk_phone(v)


class ParentUpdate(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    emergency_contact: Optional[str] = None

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else validate_person_name(v)

    @field_validator("phone", "emergency_contact")
    @classmethod
    def validate_phones(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_pk_phone(v)


class ParentOut(BaseModel):
    parent_id: int
    user_id: int
    full_name: str
    email: str
    phone: Optional[str] = None
    emergency_contact: Optional[str] = None
    linked_players: List[dict] = []


# ---------------------------------------------------------------------------
# Coach / Staff
# ---------------------------------------------------------------------------

class CoachCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., max_length=120)
    phone: Optional[str] = None
    branch_id: int
    specialization: Optional[str] = Field(None, max_length=100)
    experience_years: int = Field(0, ge=0, le=60)
    certifications: Optional[str] = Field(None, max_length=255)
    bio: Optional[str] = Field(None, max_length=2000)
    is_head_coach: bool = False

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        return validate_person_name(v)

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return validate_password_strength(v)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_pk_phone(v)


class CoachUpdate(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    specialization: Optional[str] = Field(None, max_length=100)
    experience_years: Optional[int] = Field(None, ge=0, le=60)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else validate_person_name(v)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else validate_pk_phone(v)


class StaffCreate(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., max_length=120)
    phone: Optional[str] = None
    role: Literal["BRANCH_MANAGER", "ACCOUNTANT"]
    branch_id: int

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        return validate_person_name(v)

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return validate_password_strength(v)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_pk_phone(v)


class CoachOut(BaseModel):
    coach_id: int
    user_id: int
    full_name: str
    email: str
    phone: Optional[str] = None
    branch_id: Optional[int] = None
    specialization: Optional[str] = None
    experience_years: int
    is_head_coach: bool
    is_active: bool = True


# ---------------------------------------------------------------------------
# Team
# ---------------------------------------------------------------------------

MIN_SQUAD_SIZE = 11   # a cricket XI
MAX_SQUAD_SIZE = 30


class TeamCreate(BaseModel):
    branch_id: int
    age_group_id: int
    name: str = Field(..., max_length=100)
    short_name: Optional[str] = Field(None, max_length=20)
    coach_id: Optional[int] = None
    max_players: int = Field(16, ge=MIN_SQUAD_SIZE, le=MAX_SQUAD_SIZE,
                             description="Squad capacity: 11 (a full XI) to 30 players")

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return validate_entity_name(v, max_len=100)

    @field_validator("short_name")
    @classmethod
    def validate_short_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        return validate_entity_name(v, min_letters=2, max_len=20)


class TeamUpdate(BaseModel):
    name: Optional[str] = None
    short_name: Optional[str] = None
    coach_id: Optional[int] = None
    max_players: Optional[int] = Field(None, ge=MIN_SQUAD_SIZE, le=MAX_SQUAD_SIZE)
    is_active: Optional[bool] = None

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else validate_entity_name(v, max_len=100)


class TeamOut(BaseModel):
    team_id: int
    branch_id: int
    age_group_id: int
    name: str
    short_name: Optional[str] = None
    coach_id: Optional[int] = None
    max_players: int
    is_active: bool
    branch_name: Optional[str] = None
    age_group_name: Optional[str] = None
    coach_name: Optional[str] = None
    player_count: int = 0


class RosterAdd(BaseModel):
    player_id: int
    jersey_number: Optional[int] = Field(None, ge=0, le=999)
    is_captain: bool = False
    is_vice_captain: bool = False
    joined_date: Optional[date] = None


# ---------------------------------------------------------------------------
# Training Session
# ---------------------------------------------------------------------------

class SessionCreate(BaseModel):
    branch_id: int
    team_id: Optional[int] = None
    ground_id: Optional[int] = None
    coach_id: Optional[int] = None
    title: str = Field(..., max_length=150)
    session_date: date
    start_time: time
    end_time: time
    session_type: Literal["BATTING", "BOWLING", "FIELDING", "FITNESS", "MATCH_PRACTICE", "THEORY", "NETS"] = "NETS"
    is_recurring: bool = False
    recurrence_rule: Optional[str] = Field(None, max_length=200)
    max_participants: int = Field(20, ge=1, le=500)
    notes: Optional[str] = Field(None, max_length=1000)

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        return validate_entity_name(v, max_len=150)

    @model_validator(mode="after")
    def validate_schedule(self):
        today = today_local()
        if self.session_date < today:
            raise ValueError("Session date cannot be in the past.")
        if self.session_date > today + timedelta(days=366):
            raise ValueError("Session date cannot be more than a year ahead.")
        if self.start_time >= self.end_time:
            raise ValueError("start_time must be before end_time.")
        minutes = (self.end_time.hour * 60 + self.end_time.minute) - (self.start_time.hour * 60 + self.start_time.minute)
        if minutes < 15:
            raise ValueError("A session must last at least 15 minutes.")
        if minutes > 12 * 60:
            raise ValueError("A session cannot be longer than 12 hours.")
        return self


class SessionUpdate(BaseModel):
    title: Optional[str] = Field(None, max_length=150)
    status: Optional[Literal["SCHEDULED", "ONGOING", "COMPLETED", "CANCELLED"]] = None
    notes: Optional[str] = Field(None, max_length=1000)
    session_date: Optional[date] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else validate_entity_name(v, max_len=150)

    @field_validator("session_date")
    @classmethod
    def validate_session_date(cls, v: Optional[date]) -> Optional[date]:
        if v is not None and v < today_local():
            raise ValueError("Session date cannot be moved into the past.")
        return v


class SessionOut(BaseModel):
    session_id: int
    branch_id: int
    team_id: Optional[int] = None
    ground_id: Optional[int] = None
    coach_id: Optional[int] = None
    title: str
    session_date: date
    start_time: time
    end_time: time
    session_type: str
    status: str
    is_recurring: bool
    max_participants: int
    notes: Optional[str] = None
    branch_name: Optional[str] = None
    team_name: Optional[str] = None
    coach_name: Optional[str] = None


class AttendanceMark(BaseModel):
    player_id: int
    status: str = Field(..., pattern="^(PRESENT|ABSENT|LATE|LEAVE)$")
    notes: Optional[str] = Field(None, max_length=255)


class AttendanceBulkMark(BaseModel):
    records: List[AttendanceMark]


class AttendanceOut(BaseModel):
    attendance_id: int
    session_id: int
    player_id: int
    player_name: Optional[str] = None
    status: str
    marked_at: datetime
    notes: Optional[str] = None


# ---------------------------------------------------------------------------
# Trial Application
# ---------------------------------------------------------------------------

class TrialApplicationCreate(BaseModel):
    """Public endpoint — no auth required."""
    branch_id: int
    full_name: str = Field(..., max_length=120)
    date_of_birth: date
    phone: str
    email: Optional[EmailStr] = None
    parent_name: Optional[str] = Field(None, max_length=120)
    parent_phone: Optional[str] = None
    preferred_role: Literal["BATSMAN", "BOWLER", "ALL_ROUNDER", "WICKET_KEEPER"] = "BATSMAN"
    experience_level: Literal["BEGINNER", "INTERMEDIATE", "ADVANCED"] = "BEGINNER"
    previous_academy: Optional[str] = Field(None, max_length=150)

    @field_validator("email", mode="before")
    @classmethod
    def blank_email_is_none(cls, v):
        return None if v is None or not str(v).strip() else v

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, v: str) -> str:
        return validate_person_name(v)

    @field_validator("parent_name")
    @classmethod
    def validate_parent_name(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_person_name(v)

    @field_validator("previous_academy")
    @classmethod
    def validate_previous_academy(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not v.strip():
            return None
        return validate_entity_name(v, max_len=150)

    @field_validator("phone")
    @classmethod
    def validate_phone_required(cls, v: str) -> str:
        return validate_pk_phone(v or "")

    @field_validator("parent_phone")
    @classmethod
    def validate_parent_phone(cls, v: Optional[str]) -> Optional[str]:
        return validate_optional_pk_phone(v)

    @field_validator("date_of_birth")
    @classmethod
    def validate_dob(cls, v: date) -> date:
        return validate_player_dob(v)


class TrialEvaluate(BaseModel):
    status: str = Field(..., pattern="^(ACCEPTED|REJECTED|WAITLISTED|UNDER_EVALUATION)$")
    evaluation_score: Optional[float] = Field(None, ge=0, le=100)
    evaluator_notes: Optional[str] = Field(None, max_length=1000)


class TrialConvert(BaseModel):
    """One-click convert accepted applicant → registered player."""
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    batting_style: Literal["RIGHT_HAND", "LEFT_HAND"] = "RIGHT_HAND"
    bowling_style: Optional[str] = Field(None, max_length=50)
    player_role: Optional[Literal["BATSMAN", "BOWLER", "ALL_ROUNDER", "WICKET_KEEPER"]] = None  # defaults to preferred_role
    jersey_number: Optional[int] = Field(None, ge=0, le=999)
    admission_date: Optional[date] = None

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        return validate_password_strength(v)

    @field_validator("admission_date")
    @classmethod
    def validate_admission(cls, v: Optional[date]) -> Optional[date]:
        if v is not None and v > today_local():
            raise ValueError("Admission date cannot be in the future.")
        return v


class TrialOut(BaseModel):
    application_id: int
    branch_id: int
    full_name: str
    date_of_birth: date
    phone: str
    email: Optional[str] = None
    preferred_role: str
    experience_level: str
    status: str
    evaluation_score: Optional[float] = None
    application_date: datetime
    branch_name: Optional[str] = None


# ---------------------------------------------------------------------------
# Ground Booking
# ---------------------------------------------------------------------------

class BookingCreate(BaseModel):
    ground_id: int
    booking_date: date
    start_time: time
    end_time: time
    purpose: Literal["TRAINING", "MATCH", "TRIAL", "RENTAL", "MAINTENANCE"] = "TRAINING"
    team_id: Optional[int] = None
    notes: Optional[str] = Field(None, max_length=500)

    @model_validator(mode="after")
    def validate_slot(self):
        today = today_local()
        if self.booking_date < today:
            raise ValueError("Booking date cannot be in the past.")
        if self.booking_date > today + timedelta(days=366):
            raise ValueError("Bookings can be made at most one year ahead.")
        if self.start_time >= self.end_time:
            raise ValueError("start_time must be before end_time.")
        minutes = (self.end_time.hour * 60 + self.end_time.minute) - (self.start_time.hour * 60 + self.start_time.minute)
        if minutes < 30:
            raise ValueError("A booking must be at least 30 minutes.")
        if minutes > 12 * 60:
            raise ValueError("A booking cannot be longer than 12 hours.")
        return self


class BookingOut(BaseModel):
    booking_id: int
    ground_id: int
    branch_id: int
    booked_by: int
    booking_date: date
    start_time: time
    end_time: time
    purpose: str
    status: str
    notes: Optional[str] = None
    ground_name: Optional[str] = None
    booked_by_name: Optional[str] = None

