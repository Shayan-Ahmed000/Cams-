"""
Match Scoring, Tournaments, Player Stats schemas
"""

from datetime import date, time, timedelta
from typing import Optional, List
from pydantic import BaseModel, Field, field_validator, model_validator

from app.utils.validators import validate_entity_name
from app.core.tz import today_local

SCORING_WICKET_TYPES = (
    "BOWLED", "CAUGHT", "LBW", "RUN_OUT", "STUMPED", "HIT_WICKET",
    "OBSTRUCTING", "HANDLED_BALL", "TIMED_OUT", "RETIRED_OUT",
)
# Dismissals that can only ever remove the batter on strike
STRIKER_ONLY_WICKETS = ("BOWLED", "CAUGHT", "LBW", "STUMPED", "HIT_WICKET")


# ---------------------------------------------------------------------------
# Matches
# ---------------------------------------------------------------------------

class MatchCreate(BaseModel):
    branch_id: int
    team1_id: int
    team2_id: int
    match_date: date
    start_time: Optional[time] = None
    format: str = Field(default="T20", pattern="^(T10|T20|ODI)$")
    overs_limit: Optional[int] = Field(default=None, ge=1, le=50)
    ground_id: Optional[int] = None
    tournament_id: Optional[int] = None

    @field_validator("match_date")
    @classmethod
    def validate_match_date(cls, v: date) -> date:
        today = today_local()
        if v < today:
            raise ValueError("Match date cannot be in the past.")
        if v > today + timedelta(days=2 * 366):
            raise ValueError("Match date is too far in the future.")
        return v


class TossRequest(BaseModel):
    toss_winner_id: int
    toss_decision: str = Field(..., pattern="^(BAT|BOWL)$")


class MatchOut(BaseModel):
    match_id: int
    branch_id: int
    team1_id: int
    team2_id: int
    team1_name: Optional[str] = None
    team2_name: Optional[str] = None
    match_date: date
    format: str
    overs_limit: int
    status: str
    toss_winner_id: Optional[int] = None
    toss_decision: Optional[str] = None
    winner_id: Optional[int] = None
    result_summary: Optional[str] = None
    man_of_match_id: Optional[int] = None
    tournament_id: Optional[int] = None


# ---------------------------------------------------------------------------
# Live Delivery
# ---------------------------------------------------------------------------

class DeliveryCreate(BaseModel):
    """Record one ball."""
    bowler_id: int
    striker_id: int
    non_striker_id: int
    runs_off_bat: int = Field(0, ge=0, le=6)
    extras_type: str = Field(default="NONE", pattern="^(NONE|WIDE|NO_BALL|BYE|LEG_BYE|PENALTY)$")
    extras_runs: int = Field(0, ge=0, le=7)
    is_wicket: bool = False
    wicket_type: Optional[str] = Field(None, pattern="^(BOWLED|CAUGHT|LBW|RUN_OUT|STUMPED|HIT_WICKET|OBSTRUCTING|HANDLED_BALL|TIMED_OUT|RETIRED_OUT)$")
    dismissed_player_id: Optional[int] = None
    fielder_id: Optional[int] = None
    commentary: Optional[str] = Field(None, max_length=255)

    @model_validator(mode="after")
    def validate_wicket(self):
        """
        - a wicket needs a wicket_type
        - a non-wicket ball must not carry wicket_type / dismissed_player_id
        - the dismissed player must be the striker or non-striker
          (and only the striker for bowled / caught / lbw / stumped / hit wicket)
        """
        if self.is_wicket:
            if not self.wicket_type:
                raise ValueError("wicket_type is required when is_wicket is true.")
            if self.dismissed_player_id is not None:
                if self.dismissed_player_id not in (self.striker_id, self.non_striker_id):
                    raise ValueError("dismissed_player_id must be the striker or the non-striker.")
                if self.wicket_type in STRIKER_ONLY_WICKETS and self.dismissed_player_id != self.striker_id:
                    raise ValueError(f"A {self.wicket_type} dismissal can only be the striker; only RUN_OUT allows either batter.")
        else:
            if self.wicket_type is not None:
                raise ValueError("wicket_type must not be given when is_wicket is false.")
            if self.dismissed_player_id is not None:
                raise ValueError("dismissed_player_id must not be given when is_wicket is false.")
        return self


class DeliveryOut(BaseModel):
    delivery_id: int
    innings_id: int
    over_number: int
    ball_number: int
    bowler_id: int
    striker_id: int
    non_striker_id: int
    runs_off_bat: int
    extras_type: str
    extras_runs: int
    is_wicket: bool
    wicket_type: Optional[str] = None
    dismissed_player_id: Optional[int] = None
    is_legal_ball: bool
    commentary: Optional[str] = None


class ScorecardOut(BaseModel):
    match_id: int
    status: str
    innings: List[dict]
    batting: dict  # player_id → figures
    bowling: dict
    current_striker: Optional[int] = None
    current_non_striker: Optional[int] = None
    current_bowler: Optional[int] = None
    current_over: Optional[str] = None


class UndoResponse(BaseModel):
    message: str
    undone_delivery_id: Optional[int] = None
    restored_score: Optional[dict] = None


# ---------------------------------------------------------------------------
# Tournaments
# ---------------------------------------------------------------------------

class TournamentCreate(BaseModel):
    name: str = Field(..., max_length=150)
    format: str = Field(default="T20", pattern="^(T10|T20|ODI|TEST)$")
    tournament_type: str = Field(..., pattern="^(LEAGUE|KNOCKOUT|HYBRID)$")
    start_date: date
    end_date: Optional[date] = None
    branch_id: Optional[int] = None
    description: Optional[str] = Field(None, max_length=1000)
    team_ids: List[int] = []  # for knockout bracket seeding

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return validate_entity_name(v, max_len=150)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date cannot be before start_date.")
        return self


class TournamentOut(BaseModel):
    tournament_id: int
    name: str
    format: str
    tournament_type: str
    start_date: date
    end_date: Optional[date] = None
    branch_id: Optional[int] = None
    status: str
    description: Optional[str] = None
    bracket: Optional[dict] = None  # knockout tree
    points_table: Optional[List[dict]] = None  # league


class PointsTableRow(BaseModel):
    team_id: int
    team_name: str
    played: int
    won: int
    lost: int
    tied: int
    no_result: int
    points: int
    net_run_rate: float


# ---------------------------------------------------------------------------
# Player Stats
# ---------------------------------------------------------------------------

class BattingStats(BaseModel):
    player_id: int
    player_name: Optional[str] = None
    matches: int = 0
    innings: int = 0
    runs: int = 0
    highest_score: int = 0
    average: Optional[float] = None
    strike_rate: Optional[float] = None
    fours: int = 0
    sixes: int = 0
    not_outs: int = 0
    balls_faced: int = 0


class BowlingStats(BaseModel):
    player_id: int
    player_name: Optional[str] = None
    matches: int = 0
    innings: int = 0
    overs: float = 0.0
    wickets: int = 0
    runs_conceded: int = 0
    economy: Optional[float] = None
    best_bowling: Optional[str] = None  # e.g. "3/12"
    maidens: int = 0


class FieldingStats(BaseModel):
    player_id: int
    player_name: Optional[str] = None
    catches: int = 0
    run_outs: int = 0
    stumpings: int = 0


class PlayerFullStats(BaseModel):
    player_id: int
    player_name: str
    batting: BattingStats
    bowling: BowlingStats
    fielding: FieldingStats
