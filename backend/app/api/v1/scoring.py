"""
Matches, Live Scoring, Tournaments, Player Stats API
"""

from typing import Annotated, Optional
from fastapi import APIRouter, Depends, Query

from app.core.deps import get_current_user, require_roles
from app.schemas.auth import CurrentUser
from app.schemas.scoring import (
    MatchCreate, TossRequest, DeliveryCreate, TournamentCreate,
)
from app.services import scoring_service as svc

router = APIRouter(tags=["Matches & Scoring"])


# ── Matches ─────────────────────────────────────────────────────────────────

@router.post("/matches", status_code=201)
def create_match(
    body: MatchCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    return svc.create_match(body.model_dump(), current_user)


@router.get("/matches")
def list_matches(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
    status: Optional[str] = None,
    tournament_id: Optional[int] = None,
):
    return svc.list_matches(current_user, branch_id, status, tournament_id)


@router.get("/matches/{match_id}")
def get_match(
    match_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    return svc.get_match(match_id, current_user)


@router.post("/matches/{match_id}/toss")
def perform_toss(
    match_id: int,
    body: TossRequest,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    return svc.perform_toss(match_id, body.model_dump(), current_user)


# ── Live Scoring ────────────────────────────────────────────────────────────

@router.post("/matches/{match_id}/deliveries", status_code=201)
def record_delivery(
    match_id: int,
    body: DeliveryCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
):
    """Record one ball. Updates innings aggregates. Pushes snapshot for undo."""
    return svc.record_delivery(match_id, body.model_dump(), current_user)


@router.post("/matches/{match_id}/undo")
def undo_delivery(
    match_id: int,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER", "COACH"))],
    reason: Optional[str] = None,
):
    """
    Stack-based undo of the last delivery.
    Restores runs, wickets, overs, extras. Writes scoring_undo_log audit.
    """
    return svc.undo_last_delivery(match_id, current_user, reason)


@router.get("/matches/{match_id}/scorecard")
def scorecard(
    match_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Live scorecard with batting/bowling aggregates from HashMap DSA."""
    return svc.get_scorecard(match_id, current_user)


# ── Tournaments ─────────────────────────────────────────────────────────────

@router.post("/tournaments", status_code=201)
def create_tournament(
    body: TournamentCreate,
    current_user: Annotated[CurrentUser, Depends(require_roles("OWNER", "BRANCH_MANAGER"))],
):
    return svc.create_tournament(body.model_dump(), current_user)


@router.get("/tournaments")
def list_tournaments(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    branch_id: Optional[int] = None,
):
    return svc.list_tournaments(current_user, branch_id)


@router.get("/tournaments/{tournament_id}/points-table")
def points_table(
    tournament_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """League points table with Net Run Rate (sorted via pure merge_sort)."""
    return svc.get_points_table(tournament_id, current_user)


@router.get("/tournaments/{tournament_id}/bracket")
def knockout_bracket(
    tournament_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """Knockout bracket tree (QF → SF → Final)."""
    return svc.get_knockout_bracket(tournament_id, current_user)


# ── Player Stats & Leaderboards ─────────────────────────────────────────────

@router.get("/stats/players/{player_id}")
def player_stats(
    player_id: int,
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
):
    """
    Real batting / bowling / fielding stats computed from match deliveries.
    Batting: Matches, Inns, Runs, HS, Avg, SR, 4s, 6s, NO
    Bowling: Overs, Wickets, Runs, Economy
    Fielding: Catches, Run-outs, Stumpings
    """
    return svc.get_player_stats(player_id, current_user)


@router.get("/stats/leaderboard")
def leaderboard(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
    stat: str = Query("runs", description="runs|average|strike_rate|wickets|economy"),
    branch_id: Optional[int] = None,
    limit: int = Query(20, ge=1, le=100),
):
    """Academy leaderboard ranked by pure Bubble/Merge sort (no built-in sorted())."""
    return svc.leaderboard(current_user, stat, branch_id, limit)
