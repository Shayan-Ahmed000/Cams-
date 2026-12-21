"""
Live Ball-by-Ball Scoring Service
Stack-based Undo · Innings aggregates · Real player stats from deliveries
Tournaments: League points table + NRR · Knockout bracket tree
Pure mysql-connector-python + DSA modules.
"""

import json
import logging
from typing import Optional, List, Dict

from fastapi import HTTPException

from app.core.database import execute_query, execute_write, get_cursor
from app.core.deps import enforce_branch_access, get_effective_branch_id
from app.schemas.auth import CurrentUser
from app.dsa.scoring_stack import ScoringUndoStack
from app.dsa.stats_hashmap import (
    aggregate_batting_from_deliveries,
    aggregate_bowling_from_deliveries,
)
from app.dsa.sorting import merge_sort, bubble_sort
from app.dsa.tournament_tree import KnockoutBracket
from app.services.audit import log_action

logger = logging.getLogger(__name__)

# In-memory undo stacks keyed by match_id (process-local; DB is source of truth)
_undo_stacks: Dict[int, ScoringUndoStack] = {}


def _get_stack(match_id: int) -> ScoringUndoStack:
    if match_id not in _undo_stacks:
        _undo_stacks[match_id] = ScoringUndoStack()
    return _undo_stacks[match_id]


FORMAT_OVERS = {"T10": 10, "T20": 20, "ODI": 50}


# ============================================================================
# MATCHES
# ============================================================================

def create_match(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    enforce_branch_access(current_user, data["branch_id"])
    if data["team1_id"] == data["team2_id"]:
        raise HTTPException(status_code=422, detail="Teams must be different")
    for tid in (data["team1_id"], data["team2_id"]):
        team = execute_query("SELECT branch_id FROM teams WHERE team_id = %s AND is_active = TRUE", (tid,), fetch_one=True)
        if not team:
            raise HTTPException(status_code=404, detail=f"Team {tid} not found")
        if team["branch_id"] != data["branch_id"]:
            raise HTTPException(status_code=400, detail="Both teams must belong to the match branch")
    if data.get("ground_id"):
        g = execute_query("SELECT branch_id FROM grounds WHERE ground_id = %s", (data["ground_id"],), fetch_one=True)
        if not g:
            raise HTTPException(status_code=404, detail="Ground not found")
        if g["branch_id"] != data["branch_id"]:
            raise HTTPException(status_code=400, detail="Ground belongs to a different branch")
    overs = data.get("overs_limit") or FORMAT_OVERS.get(data.get("format", "T20"), 20)
    new_id = execute_write(
        """
        INSERT INTO matches
            (tournament_id, branch_id, ground_id, team1_id, team2_id, match_date,
             start_time, format, overs_limit, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'SCHEDULED')
        """,
        (
            data.get("tournament_id"), data["branch_id"], data.get("ground_id"),
            data["team1_id"], data["team2_id"], data["match_date"],
            data.get("start_time"), data.get("format", "T20"), overs,
        ),
        return_lastrowid=True,
    )
    log_action(current_user.user_id, "MATCH_CREATED", "match", new_id, data["branch_id"],
               new={"team1_id": data["team1_id"], "team2_id": data["team2_id"],
                    "date": data["match_date"], "format": data.get("format", "T20")})
    return get_match(new_id, current_user)


def get_match(match_id: int, current_user: CurrentUser) -> dict:
    row = execute_query(
        """
        SELECT m.*,
               t1.name AS team1_name, t2.name AS team2_name
        FROM matches m
        JOIN teams t1 ON t1.team_id = m.team1_id
        JOIN teams t2 ON t2.team_id = m.team2_id
        WHERE m.match_id = %s
        """,
        (match_id,), fetch_one=True,
    )
    if not row:
        raise HTTPException(status_code=404, detail="Match not found")
    if current_user.role == "ACCOUNTANT":
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    if current_user.role not in ("OWNER",):
        enforce_branch_access(current_user, row["branch_id"])
    return row


def list_matches(
    current_user: CurrentUser,
    branch_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    tournament_id: Optional[int] = None,
) -> List[dict]:
    if current_user.role == "ACCOUNTANT":
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["1=1"], []
    if effective is not None:
        conditions.append("m.branch_id = %s")
        params.append(effective)
    if status_filter:
        conditions.append("m.status = %s")
        params.append(status_filter)
    if tournament_id:
        conditions.append("m.tournament_id = %s")
        params.append(tournament_id)
    where = " AND ".join(conditions)
    return execute_query(
        f"""
        SELECT m.*, t1.name AS team1_name, t2.name AS team2_name
        FROM matches m
        JOIN teams t1 ON t1.team_id = m.team1_id
        JOIN teams t2 ON t2.team_id = m.team2_id
        WHERE {where}
        ORDER BY m.match_date DESC, m.start_time
        """,
        tuple(params),
    ) or []


def perform_toss(match_id: int, data: dict, current_user: CurrentUser) -> dict:
    match = get_match(match_id, current_user)
    if match["status"] not in ("SCHEDULED", "TOSS"):
        raise HTTPException(status_code=400, detail="Toss already done or match in progress")
    if data["toss_winner_id"] not in (match["team1_id"], match["team2_id"]):
        raise HTTPException(status_code=422, detail="Toss winner must be one of the two teams")

    # Determine batting team for innings 1
    if data["toss_decision"] == "BAT":
        bat_first = data["toss_winner_id"]
    else:
        bat_first = match["team1_id"] if data["toss_winner_id"] == match["team2_id"] else match["team2_id"]
    bowl_first = match["team2_id"] if bat_first == match["team1_id"] else match["team1_id"]

    with get_cursor() as cur:
        cur.execute(
            """
            UPDATE matches SET status = 'INNINGS1', toss_winner_id = %s, toss_decision = %s
            WHERE match_id = %s
            """,
            (data["toss_winner_id"], data["toss_decision"], match_id),
        )
        cur.execute(
            """
            INSERT INTO innings (match_id, batting_team_id, bowling_team_id, innings_number,
                                 total_runs, total_wickets, total_overs, extras, is_completed)
            VALUES (%s, %s, %s, 1, 0, 0, 0.0, 0, FALSE)
            """,
            (match_id, bat_first, bowl_first),
        )
    _get_stack(match_id).clear()
    log_action(current_user.user_id, "MATCH_TOSS", "match", match_id, match["branch_id"],
               old={"status": match["status"]},
               new={"status": "INNINGS1", "toss_winner_id": data["toss_winner_id"], "decision": data["toss_decision"]})
    return get_match(match_id, current_user)


# ============================================================================
# LIVE SCORING
# ============================================================================

def _current_innings(match_id: int) -> dict:
    row = execute_query(
        """
        SELECT * FROM innings
        WHERE match_id = %s AND is_completed = FALSE
        ORDER BY innings_number DESC LIMIT 1
        """,
        (match_id,), fetch_one=True,
    )
    if not row:
        raise HTTPException(status_code=400, detail="No active innings. Perform toss first.")
    return row


def _legal_ball_count(innings_id: int) -> int:
    row = execute_query(
        "SELECT COUNT(*) AS c FROM deliveries WHERE innings_id = %s AND is_legal_ball = TRUE",
        (innings_id,), fetch_one=True,
    )
    return row["c"] if row else 0


def record_delivery(match_id: int, data: dict, current_user: CurrentUser) -> dict:
    """Record one delivery, update innings aggregates, push undo snapshot."""
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    match = get_match(match_id, current_user)
    if match["status"] not in ("INNINGS1", "INNINGS2"):
        raise HTTPException(status_code=400, detail=f"Match not in live state (status={match['status']})")

    innings = _current_innings(match_id)
    legal_count = _legal_ball_count(innings["innings_id"])
    over_number = legal_count // 6
    ball_number = (legal_count % 6) + 1

    extras_type = data.get("extras_type") or "NONE"
    is_legal = extras_type not in ("WIDE", "NO_BALL")
    runs_bat = data.get("runs_off_bat") or 0
    extras_runs = data.get("extras_runs") or 0

    # --- validation of the ball itself
    if data["striker_id"] == data["non_striker_id"]:
        raise HTTPException(status_code=422, detail="Striker and non-striker must be different players")
    if data["bowler_id"] in (data["striker_id"], data["non_striker_id"]):
        raise HTTPException(status_code=422, detail="Bowler cannot also be a batter on this ball")
    if extras_type in ("WIDE", "BYE", "LEG_BYE") and runs_bat:
        raise HTTPException(status_code=422, detail=f"No runs can come off the bat on a {extras_type.replace('_', ' ').lower()}")
    if extras_type in ("WIDE", "NO_BALL") and extras_runs < 1:
        extras_runs = 1  # the automatic penalty run
        data["extras_runs"] = 1
    if extras_type in ("BYE", "LEG_BYE") and extras_runs < 1:
        raise HTTPException(status_code=422, detail="Enter the number of byes / leg byes (1 or more)")
    if extras_type == "NONE" and extras_runs:
        raise HTTPException(status_code=422, detail="Extras runs given but no extras type selected")
    # A batter/bowler must be on the right team's roster
    bat_ids = {r["player_id"] for r in (execute_query(
        "SELECT player_id FROM team_rosters WHERE team_id = %s AND left_date IS NULL", (innings["batting_team_id"],)) or [])}
    bowl_ids = {r["player_id"] for r in (execute_query(
        "SELECT player_id FROM team_rosters WHERE team_id = %s AND left_date IS NULL", (innings["bowling_team_id"],)) or [])}
    if data["striker_id"] not in bat_ids or data["non_striker_id"] not in bat_ids:
        raise HTTPException(status_code=422, detail="Striker and non-striker must be players of the batting team")
    if data["bowler_id"] not in bowl_ids:
        raise HTTPException(status_code=422, detail="Bowler must be a player of the bowling team")
    if data.get("is_wicket"):
        if not data.get("wicket_type"):
            raise HTTPException(status_code=422, detail="Wicket type is required when a wicket falls")
        if not data.get("dismissed_player_id"):
            data["dismissed_player_id"] = data["striker_id"]
        if data["dismissed_player_id"] not in (data["striker_id"], data["non_striker_id"]):
            raise HTTPException(status_code=422, detail="Dismissed player must be the striker or non-striker")
        if data["wicket_type"] != "RUN_OUT" and data["dismissed_player_id"] != data["striker_id"]:
            raise HTTPException(status_code=422, detail="Only a run out can dismiss the non-striker")
    else:
        if data.get("wicket_type") or data.get("dismissed_player_id"):
            raise HTTPException(status_code=422, detail="Wicket details given but this ball is not a wicket")
    total_this_ball = runs_bat + extras_runs

    with get_cursor() as cur:
        # Serialise scorers: lock the match row, then RE-READ the live state inside the transaction. Without this, two scorers
        # (or a double click) could both read the same legal-ball count, get the same over/ball number and overwrite each
        # other's innings totals.
        cur.execute("SELECT status FROM matches WHERE match_id = %s FOR UPDATE", (match_id,))
        live = cur.fetchone()
        if not live or live["status"] not in ("INNINGS1", "INNINGS2"):
            raise HTTPException(status_code=409, detail="Match is no longer in a live state. Reload the scorecard.")
        cur.execute(
            "SELECT * FROM innings WHERE match_id = %s AND is_completed = FALSE ORDER BY innings_number DESC LIMIT 1",
            (match_id,),
        )
        fresh = cur.fetchone()
        if not fresh or fresh["innings_id"] != innings["innings_id"]:
            raise HTTPException(status_code=409, detail="The innings changed while you were scoring. Reload the scorecard.")
        innings = fresh
        match = {**match, "status": live["status"]}
        cur.execute("SELECT COUNT(*) AS c FROM deliveries WHERE innings_id = %s AND is_legal_ball = TRUE", (innings["innings_id"],))
        legal_count = cur.fetchone()["c"]
        over_number = legal_count // 6
        ball_number = (legal_count % 6) + 1

        # Snapshot for undo (before insert)
        snapshot = {
            "innings_id": innings["innings_id"],
            "match_id": match_id,
            "prev_runs": innings["total_runs"],
            "prev_wickets": innings["total_wickets"],
            "prev_overs": float(innings["total_overs"]),
            "prev_extras": innings["extras"],
            "delivery": data.copy(),
            "over_number": over_number,
            "ball_number": ball_number,
            "is_legal": is_legal,
            "total_this_ball": total_this_ball,
        }

        cur.execute(
            """
            INSERT INTO deliveries
                (innings_id, over_number, ball_number, bowler_id, striker_id, non_striker_id,
                 runs_off_bat, extras_type, extras_runs, is_wicket, wicket_type,
                 dismissed_player_id, fielder_id, is_legal_ball, commentary)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                innings["innings_id"], over_number, ball_number,
                data["bowler_id"], data["striker_id"], data["non_striker_id"],
                runs_bat, extras_type, extras_runs,
                data.get("is_wicket", False), data.get("wicket_type"),
                data.get("dismissed_player_id"), data.get("fielder_id"),
                is_legal, data.get("commentary"),
            ),
        )
        delivery_id = cur.lastrowid
        snapshot["delivery_id"] = delivery_id

        # Update innings aggregates
        new_runs = innings["total_runs"] + total_this_ball
        new_wickets = innings["total_wickets"] + (1 if data.get("is_wicket") else 0)
        new_extras = innings["extras"] + extras_runs
        new_legal = legal_count + (1 if is_legal else 0)
        new_overs = new_legal // 6 + (new_legal % 6) / 10.0

        cur.execute(
            """
            UPDATE innings SET total_runs = %s, total_wickets = %s, total_overs = %s, extras = %s
            WHERE innings_id = %s
            """,
            (new_runs, new_wickets, new_overs, new_extras, innings["innings_id"]),
        )

        # Check innings end (all out or overs complete)
        overs_limit = match["overs_limit"]
        innings_over = new_wickets >= 10 or new_legal >= overs_limit * 6
        if innings["innings_number"] == 2:
            cur.execute("SELECT total_runs FROM innings WHERE match_id = %s AND innings_number = 1", (match_id,))
            first = cur.fetchone()
            if first and new_runs > first["total_runs"]:
                innings_over = True
        if innings_over:
            cur.execute(
                "UPDATE innings SET is_completed = TRUE WHERE innings_id = %s",
                (innings["innings_id"],),
            )
            if match["status"] == "INNINGS1":
                # Start innings 2
                bat2 = innings["bowling_team_id"]
                bowl2 = innings["batting_team_id"]
                cur.execute(
                    """
                    INSERT INTO innings (match_id, batting_team_id, bowling_team_id, innings_number,
                                         total_runs, total_wickets, total_overs, extras, is_completed)
                    VALUES (%s, %s, %s, 2, 0, 0, 0.0, 0, FALSE)
                    """,
                    (match_id, bat2, bowl2),
                )
                cur.execute(
                    "UPDATE matches SET status = 'INNINGS2' WHERE match_id = %s",
                    (match_id,),
                )
            else:
                # Match complete — determine winner
                cur.execute(
                    "SELECT * FROM innings WHERE match_id = %s ORDER BY innings_number",
                    (match_id,),
                )
                all_inn = cur.fetchall()
                winner_id = None
                summary = "Match completed"
                if len(all_inn) >= 2:
                    i1, i2 = all_inn[0], all_inn[1]
                    if i2["total_runs"] > i1["total_runs"]:
                        # chasing side wins by wickets in hand
                        winner_id = i2["batting_team_id"]
                        wkts_left = 10 - i2["total_wickets"]
                        summary = f"Won by {wkts_left} wicket{'s' if wkts_left != 1 else ''}"
                    elif i1["total_runs"] > i2["total_runs"]:
                        # side batting first wins by runs
                        winner_id = i1["batting_team_id"]
                        margin = i1["total_runs"] - i2["total_runs"]
                        summary = f"Won by {margin} run{'s' if margin != 1 else ''}"
                    else:
                        summary = "Match tied"
                cur.execute(
                    "UPDATE matches SET status = 'COMPLETED', winner_id = %s, result_summary = %s WHERE match_id = %s",
                    (winner_id, summary, match_id),
                )

    _get_stack(match_id).push_delivery(snapshot)
    if innings_over and match["status"] == "INNINGS2":
        log_action(current_user.user_id, "MATCH_COMPLETED", "match", match_id, match["branch_id"],
                   new={"score": f"{new_runs}/{new_wickets}"})
    return {
        "delivery_id": delivery_id,
        "over": f"{over_number}.{ball_number if is_legal else ball_number - 1}",
        "runs_this_ball": total_this_ball,
        "innings_score": f"{new_runs}/{new_wickets}",
        "overs": new_overs,
        "message": "Delivery recorded",
    }


def undo_last_delivery(match_id: int, current_user: CurrentUser, reason: Optional[str] = None) -> dict:
    """
    Stack-based undo: pop last delivery, restore innings aggregates, soft-delete delivery,
    write scoring_undo_log audit.
    """
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    match = get_match(match_id, current_user)
    stack = _get_stack(match_id)

    # The database is the source of truth (the in-memory stack is process-local and only mirrors it for the DSA demo):
    # lock the match, take the newest delivery that really exists, undo exactly that one.
    with get_cursor() as cur:
        cur.execute("SELECT match_id FROM matches WHERE match_id = %s FOR UPDATE", (match_id,))
        cur.execute(
            """
            SELECT d.*, i.total_runs, i.total_wickets, i.total_overs, i.extras
            FROM deliveries d
            JOIN innings i ON i.innings_id = d.innings_id
            WHERE i.match_id = %s
            ORDER BY d.delivery_id DESC LIMIT 1
            """,
            (match_id,),
        )
        last = cur.fetchone()
        if not last:
            stack.clear()
            raise HTTPException(status_code=400, detail="No delivery to undo")
        snapshot = {
            "delivery_id": last["delivery_id"],
            "innings_id": last["innings_id"],
            "match_id": match_id,
            "prev_runs": last["total_runs"] - (last["runs_off_bat"] + last["extras_runs"]),
            "prev_wickets": last["total_wickets"] - (1 if last["is_wicket"] else 0),
            "prev_extras": last["extras"] - last["extras_runs"],
            "is_legal": bool(last["is_legal_ball"]),
            "total_this_ball": last["runs_off_bat"] + last["extras_runs"],
        }
        delivery_id = snapshot["delivery_id"]
        innings_id = snapshot["innings_id"]
        # keep the DSA stack in step with the database
        if not stack.is_empty() and stack.peek().get("delivery_id") == delivery_id:
            stack.pop()
        else:
            stack.clear()

        # Audit log before delete
        cur.execute(
            """
            INSERT INTO scoring_undo_log (match_id, delivery_id, undone_by, undo_reason, snapshot_json)
            VALUES (%s, %s, %s, %s, %s)
            """,
            (
                match_id, delivery_id, current_user.user_id, reason or "Live undo",
                json.dumps(snapshot, default=str),
            ),
        )
        # Delete delivery
        cur.execute("DELETE FROM deliveries WHERE delivery_id = %s", (delivery_id,))

        # Restore / recompute innings from remaining deliveries
        cur.execute(
            """
            SELECT
                COALESCE(SUM(runs_off_bat + extras_runs), 0) AS runs,
                COALESCE(SUM(CASE WHEN is_wicket THEN 1 ELSE 0 END), 0) AS wickets,
                COALESCE(SUM(extras_runs), 0) AS extras,
                COALESCE(SUM(CASE WHEN is_legal_ball THEN 1 ELSE 0 END), 0) AS legal_balls
            FROM deliveries WHERE innings_id = %s
            """,
            (innings_id,),
        )
        agg = cur.fetchone()
        legal = int(agg["legal_balls"] or 0)
        overs = legal // 6 + (legal % 6) / 10.0
        cur.execute(
            """
            UPDATE innings
            SET total_runs = %s, total_wickets = %s, total_overs = %s, extras = %s, is_completed = FALSE
            WHERE innings_id = %s
            """,
            (agg["runs"], agg["wickets"], overs, agg["extras"], innings_id),
        )
        # Which innings did the undone ball belong to?
        cur.execute("SELECT innings_number FROM innings WHERE innings_id = %s", (innings_id,))
        inn_no = cur.fetchone()["innings_number"]
        if inn_no == 1:
            # Innings 2 may have been auto-created when innings 1 ended; it has no balls, remove it
            cur.execute(
                "DELETE i2 FROM innings i2 WHERE i2.match_id = %s AND i2.innings_number = 2 "
                "AND NOT EXISTS (SELECT 1 FROM deliveries d WHERE d.innings_id = i2.innings_id)",
                (match_id,),
            )
            cur.execute("UPDATE matches SET status = 'INNINGS1', winner_id = NULL, result_summary = NULL WHERE match_id = %s", (match_id,))
        else:
            cur.execute(
                "UPDATE matches SET status = 'INNINGS2', winner_id = NULL, result_summary = NULL WHERE match_id = %s",
                (match_id,),
            )
    log_action(current_user.user_id, "DELIVERY_UNDONE", "match", match_id, match["branch_id"],
               new={"delivery_id": delivery_id, "reason": reason or "Live undo"})

    return {
        "message": "Last delivery undone",
        "undone_delivery_id": delivery_id,
        "restored_score": {
            "runs": int(agg["runs"]),
            "wickets": int(agg["wickets"]),
            "overs": overs,
            "extras": int(agg["extras"]),
        },
    }


def get_scorecard(match_id: int, current_user: CurrentUser) -> dict:
    match = get_match(match_id, current_user)
    innings_list = execute_query(
        "SELECT * FROM innings WHERE match_id = %s ORDER BY innings_number",
        (match_id,),
    ) or []
    all_deliveries = execute_query(
        """
        SELECT d.* FROM deliveries d
        JOIN innings i ON i.innings_id = d.innings_id
        WHERE i.match_id = %s
        ORDER BY d.delivery_id
        """,
        (match_id,),
    ) or []

    batting_hm = aggregate_batting_from_deliveries(all_deliveries)
    bowling_hm = aggregate_bowling_from_deliveries(all_deliveries)

    # Current strike info from last delivery
    current_striker = current_non = current_bowler = None
    current_over = None
    if all_deliveries:
        last = all_deliveries[-1]
        current_striker = last["striker_id"]
        current_non = last["non_striker_id"]
        current_bowler = last["bowler_id"]
        current_over = f"{last['over_number']}.{last['ball_number']}"

    return {
        "match_id": match_id,
        "status": match["status"],
        "team1_name": match.get("team1_name"),
        "team2_name": match.get("team2_name"),
        "result_summary": match.get("result_summary"),
        "innings": innings_list,
        "batting": batting_hm.to_dict(),
        "bowling": bowling_hm.to_dict(),
        "current_striker": current_striker,
        "current_non_striker": current_non,
        "current_bowler": current_bowler,
        "current_over": current_over,
        "delivery_count": len(all_deliveries),
    }


# ============================================================================
# TOURNAMENTS
# ============================================================================

def create_tournament(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    if data.get("branch_id"):
        enforce_branch_access(current_user, data["branch_id"])
    new_id = execute_write(
        """
        INSERT INTO tournaments (name, format, tournament_type, start_date, end_date, branch_id, status, description)
        VALUES (%s, %s, %s, %s, %s, %s, 'UPCOMING', %s)
        """,
        (
            data["name"], data.get("format", "T20"), data["tournament_type"],
            data["start_date"], data.get("end_date"), data.get("branch_id"),
            data.get("description"),
        ),
        return_lastrowid=True,
    )
    result = execute_query(
        "SELECT * FROM tournaments WHERE tournament_id = %s", (new_id,), fetch_one=True
    )
    # Build knockout bracket if applicable
    if data["tournament_type"] in ("KNOCKOUT", "HYBRID") and data.get("team_ids"):
        team_names = []
        for tid in data["team_ids"]:
            t = execute_query("SELECT name FROM teams WHERE team_id = %s", (tid,), fetch_one=True)
            team_names.append(t["name"] if t else f"Team-{tid}")
        bracket = KnockoutBracket.build_from_teams(team_names)
        result["bracket"] = bracket.to_dict()
    return result


def list_tournaments(current_user: CurrentUser, branch_id: Optional[int] = None) -> List[dict]:
    if current_user.role == "ACCOUNTANT":
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    effective = get_effective_branch_id(current_user, branch_id)
    if effective is not None:
        return execute_query(
            "SELECT * FROM tournaments WHERE branch_id = %s OR branch_id IS NULL ORDER BY start_date DESC",
            (effective,),
        ) or []
    return execute_query("SELECT * FROM tournaments ORDER BY start_date DESC") or []


def get_points_table(tournament_id: int, current_user: CurrentUser) -> List[dict]:
    """
    League points table with Net Run Rate.
    Points: Win=2, Tie=1, NR=1, Loss=0.
    NRR = (runs scored / overs faced) − (runs conceded / overs bowled)
    """
    tournament = execute_query(
        "SELECT * FROM tournaments WHERE tournament_id = %s", (tournament_id,), fetch_one=True
    )
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")

    matches = execute_query(
        """
        SELECT m.* FROM matches m
        WHERE m.tournament_id = %s AND m.status = 'COMPLETED'
        """,
        (tournament_id,),
    ) or []

    # Collect all teams
    team_ids = set()
    for m in matches:
        team_ids.add(m["team1_id"])
        team_ids.add(m["team2_id"])

    stats: Dict[int, dict] = {}
    for tid in team_ids:
        name_row = execute_query("SELECT name FROM teams WHERE team_id = %s", (tid,), fetch_one=True)
        stats[tid] = {
            "team_id": tid,
            "team_name": name_row["name"] if name_row else str(tid),
            "played": 0, "won": 0, "lost": 0, "tied": 0, "no_result": 0,
            "points": 0,
            "runs_scored": 0, "overs_faced": 0.0,
            "runs_conceded": 0, "overs_bowled": 0.0,
            "net_run_rate": 0.0,
        }

    for m in matches:
        innings = execute_query(
            "SELECT * FROM innings WHERE match_id = %s ORDER BY innings_number",
            (m["match_id"],),
        ) or []
        if len(innings) < 2:
            continue
        i1, i2 = innings[0], innings[1]
        t1, t2 = i1["batting_team_id"], i2["batting_team_id"]
        for tid, inn, other_inn in ((t1, i1, i2), (t2, i2, i1)):
            if tid not in stats:
                continue
            s = stats[tid]
            s["played"] += 1
            s["runs_scored"] += inn["total_runs"]
            s["overs_faced"] += float(inn["total_overs"]) or 0.1
            s["runs_conceded"] += other_inn["total_runs"]
            s["overs_bowled"] += float(other_inn["total_overs"]) or 0.1

        if m.get("winner_id"):
            winner = m["winner_id"]
            loser = t1 if winner == t2 else t2
            if winner in stats:
                stats[winner]["won"] += 1
                stats[winner]["points"] += 2
            if loser in stats:
                stats[loser]["lost"] += 1
        else:
            # Tied
            for tid in (t1, t2):
                if tid in stats:
                    stats[tid]["tied"] += 1
                    stats[tid]["points"] += 1

    # NRR
    for s in stats.values():
        rpo_scored = s["runs_scored"] / s["overs_faced"] if s["overs_faced"] else 0
        rpo_conceded = s["runs_conceded"] / s["overs_bowled"] if s["overs_bowled"] else 0
        s["net_run_rate"] = round(rpo_scored - rpo_conceded, 3)

    table = list(stats.values())
    # Sort by points desc, then NRR desc using pure merge_sort
    table = merge_sort(table, key_fn=lambda r: (-r["points"], -r["net_run_rate"]))
    return table


def get_knockout_bracket(tournament_id: int, current_user: CurrentUser) -> dict:
    tournament = execute_query(
        "SELECT * FROM tournaments WHERE tournament_id = %s", (tournament_id,), fetch_one=True
    )
    if not tournament:
        raise HTTPException(status_code=404, detail="Tournament not found")
    if tournament["tournament_type"] not in ("KNOCKOUT", "HYBRID"):
        raise HTTPException(status_code=400, detail="Not a knockout tournament")

    # Rebuild from completed matches if any; else empty structure message
    matches = execute_query(
        """
        SELECT m.*, t1.name AS team1_name, t2.name AS team2_name
        FROM matches m
        JOIN teams t1 ON t1.team_id = m.team1_id
        JOIN teams t2 ON t2.team_id = m.team2_id
        WHERE m.tournament_id = %s
        ORDER BY m.match_date
        """,
        (tournament_id,),
    ) or []
    teams = []
    seen = set()
    for m in matches:
        for tid, name in ((m["team1_id"], m["team1_name"]), (m["team2_id"], m["team2_name"])):
            if tid not in seen:
                teams.append(name)
                seen.add(tid)
    if not teams:
        return {"tournament_id": tournament_id, "bracket": None, "message": "No teams seeded yet"}
    bracket = KnockoutBracket.build_from_teams(teams)
    # Advance completed matches
    for m in matches:
        if m.get("winner_id") and m.get("result_summary"):
            # Best-effort: find a node with matching teams
            for node in bracket.all_matches():
                if node.team_a and node.team_b:
                    wname = m["team1_name"] if m["winner_id"] == m["team1_id"] else m["team2_name"]
                    if {node.team_a, node.team_b} == {m["team1_name"], m["team2_name"]}:
                        node.set_winner(wname)
                        node.match_id = m["match_id"]
    bracket._propagate(bracket.root)
    return {"tournament_id": tournament_id, "bracket": bracket.to_dict(), "champion": bracket.champion()}


# ============================================================================
# REAL PLAYER STATS (from deliveries)
# ============================================================================

def get_player_stats(player_id: int, current_user: CurrentUser) -> dict:
    player = execute_query(
        """
        SELECT p.player_id, u.full_name, p.branch_id
        FROM players p JOIN users u ON u.user_id = p.user_id
        WHERE p.player_id = %s
        """,
        (player_id,), fetch_one=True,
    )
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    if current_user is not None and getattr(current_user, "user_id", None) is not None:
        role = current_user.role
        if role == "PLAYER":
            own = execute_query("SELECT 1 FROM players WHERE player_id = %s AND user_id = %s", (player_id, current_user.user_id), fetch_one=True)
            if not own:
                # players may view team-mates in their own branch (leaderboard), nothing outside it
                enforce_branch_access(current_user, player["branch_id"])
        elif role != "OWNER":
            enforce_branch_access(current_user, player["branch_id"])

    # All deliveries involving this player
    deliveries = execute_query(
        """
        SELECT d.*, i.match_id, i.innings_number
        FROM deliveries d
        JOIN innings i ON i.innings_id = d.innings_id
        WHERE d.striker_id = %s OR d.bowler_id = %s OR d.dismissed_player_id = %s OR d.fielder_id = %s
        """,
        (player_id, player_id, player_id, player_id),
    ) or []

    # Batting
    bat_dels = [d for d in deliveries if d["striker_id"] == player_id]
    runs = sum(d["runs_off_bat"] for d in bat_dels)
    balls = sum(1 for d in bat_dels if d["is_legal_ball"])
    fours = sum(1 for d in bat_dels if d["runs_off_bat"] == 4)
    sixes = sum(1 for d in bat_dels if d["runs_off_bat"] == 6)
    # Innings count: distinct innings where faced a ball
    bat_innings_set = set(d["innings_id"] for d in bat_dels)
    outs = sum(1 for d in deliveries if d.get("dismissed_player_id") == player_id and d.get("is_wicket"))
    not_outs = len(bat_innings_set) - outs
    # Highest score per innings
    inn_runs: Dict[int, int] = {}
    for d in bat_dels:
        inn_runs[d["innings_id"]] = inn_runs.get(d["innings_id"], 0) + d["runs_off_bat"]
    hs = max(inn_runs.values()) if inn_runs else 0
    average = round(runs / outs, 2) if outs else (float(runs) if runs else None)
    sr = round(runs / balls * 100, 2) if balls else None
    # Matches: distinct match_ids
    match_ids = set(d["match_id"] for d in deliveries)

    batting = {
        "player_id": player_id,
        "player_name": player["full_name"],
        "matches": len(match_ids),
        "innings": len(bat_innings_set),
        "runs": runs,
        "highest_score": hs,
        "average": average,
        "strike_rate": sr,
        "fours": fours,
        "sixes": sixes,
        "not_outs": max(not_outs, 0),
        "balls_faced": balls,
    }

    # Bowling
    bowl_dels = [d for d in deliveries if d["bowler_id"] == player_id]
    bowl_balls = sum(1 for d in bowl_dels if d["is_legal_ball"])
    overs = bowl_balls // 6 + (bowl_balls % 6) / 10.0
    runs_conceded = 0
    wickets = 0
    for d in bowl_dels:
        rt = d.get("extras_type") or "NONE"
        r = d["runs_off_bat"]
        if rt in ("WIDE", "NO_BALL"):
            r += d["extras_runs"]
        elif rt not in ("BYE", "LEG_BYE"):
            r += d["extras_runs"]
        runs_conceded += r
        if d.get("is_wicket") and d.get("wicket_type") not in ("RUN_OUT", "RETIRED_OUT", "TIMED_OUT", None):
            if d.get("wicket_type"):
                wickets += 1
    economy = round(runs_conceded / overs, 2) if overs else None
    bowl_innings = set(d["innings_id"] for d in bowl_dels)

    bowling = {
        "player_id": player_id,
        "player_name": player["full_name"],
        "matches": len(set(d["match_id"] for d in bowl_dels)),
        "innings": len(bowl_innings),
        "overs": overs,
        "wickets": wickets,
        "runs_conceded": runs_conceded,
        "economy": economy,
        "best_bowling": None,
        "maidens": 0,
    }

    # Fielding
    catches = sum(1 for d in deliveries if d.get("fielder_id") == player_id and d.get("wicket_type") == "CAUGHT")
    run_outs = sum(1 for d in deliveries if d.get("fielder_id") == player_id and d.get("wicket_type") == "RUN_OUT")
    stumpings = sum(1 for d in deliveries if d.get("fielder_id") == player_id and d.get("wicket_type") == "STUMPED")

    fielding = {
        "player_id": player_id,
        "player_name": player["full_name"],
        "catches": catches,
        "run_outs": run_outs,
        "stumpings": stumpings,
    }

    return {
        "player_id": player_id,
        "player_name": player["full_name"],
        "batting": batting,
        "bowling": bowling,
        "fielding": fielding,
    }


def leaderboard(
    current_user: CurrentUser,
    stat: str = "runs",
    branch_id: Optional[int] = None,
    limit: int = 20,
) -> List[dict]:
    """
    Academy-wide leaderboard using pure merge_sort (no built-in sorted()).
    stat: runs | average | strike_rate | wickets | economy
    """
    effective = get_effective_branch_id(current_user, branch_id)
    if effective is not None:
        players = execute_query(
            """
            SELECT p.player_id, u.full_name FROM players p
            JOIN users u ON u.user_id = p.user_id
            WHERE p.branch_id = %s AND p.status = 'ACTIVE'
            """,
            (effective,),
        ) or []
    else:
        players = execute_query(
            """
            SELECT p.player_id, u.full_name FROM players p
            JOIN users u ON u.user_id = p.user_id
            WHERE p.status = 'ACTIVE'
            """,
        ) or []

    rows = []
    for p in players:
        try:
            s = get_player_stats(p["player_id"], current_user)
        except Exception:
            continue
        entry = {"player_id": p["player_id"], "player_name": p["full_name"]}
        if stat in ("runs", "average", "strike_rate", "fours", "sixes"):
            entry["value"] = s["batting"].get(stat) or 0
            entry["detail"] = s["batting"]
        elif stat in ("wickets", "economy"):
            entry["value"] = s["bowling"].get(stat) or 0
            entry["detail"] = s["bowling"]
        else:
            entry["value"] = s["batting"].get("runs") or 0
            entry["detail"] = s["batting"]
        rows.append(entry)

    # Higher is better except economy
    reverse = stat != "economy"
    if len(rows) <= 30:
        ranked = bubble_sort(rows, key_fn=lambda r: r["value"] or 0, reverse=reverse)
    else:
        ranked = merge_sort(rows, key_fn=lambda r: r["value"] or 0, reverse=reverse)
    return ranked[:limit]
