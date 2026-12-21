"""
DSA-backed features
===================
Real endpoints that use the hand-written data-structure modules in ``app/dsa``
(no built-in sorted / bisect / heapq anywhere in this file):

    binary_search.py             -> lookup_player_by_jersey   GET /players/lookup
    linear_search.py             -> search_players            GET /players/search
    practice_circular_queue.py   -> session_rotation          GET /training/sessions/{id}/rotation
    trial_queue.py (+ merge sort)-> academy_service.get_trial_queue / take_next_trial

See docs/DSA_USAGE.md for the structure -> file -> endpoint -> complexity table.
"""

from datetime import timedelta
from typing import Any, Dict, List, Optional

from fastapi import HTTPException

from app.core.database import execute_query, execute_write
from app.core.deps import enforce_branch_access, get_effective_branch_id
from app.dsa.binary_search import binary_search
from app.dsa.linear_search import linear_search_all
from app.dsa.notification_pq import PriorityQueue
from app.dsa.practice_circular_queue import CircularQueue, DEFAULT_STATIONS
from app.dsa.sorting import merge_sort
from app.schemas.auth import CurrentUser

STAFF_ROLES = ("OWNER", "BRANCH_MANAGER", "COACH")


def _require_staff(current_user: CurrentUser) -> None:
    if current_user.role not in STAFF_ROLES:
        raise HTTPException(status_code=403, detail="Insufficient privileges")


def _branch_players(branch_id: int) -> List[dict]:
    return execute_query(
        """
        SELECT p.player_id, p.branch_id, p.jersey_number, p.player_role, p.status,
               u.full_name, u.email, u.phone
        FROM players p JOIN users u ON u.user_id = p.user_id
        WHERE p.branch_id = %s AND p.status = 'ACTIVE'
        """,
        (branch_id,),
    ) or []


def _scope_branch(current_user: CurrentUser, branch_id: Optional[int]) -> int:
    """Staff are locked to their own branch; the Owner must name one."""
    effective = get_effective_branch_id(current_user, branch_id)
    if effective is None:
        raise HTTPException(status_code=422, detail="branch_id is required for the Owner")
    if current_user.role != "OWNER":
        enforce_branch_access(current_user, effective)
    return effective


# ---------------------------------------------------------------------------
# Binary search  - jersey number lookup
# ---------------------------------------------------------------------------

def lookup_player_by_jersey(current_user: CurrentUser, jersey_number: int, branch_id: Optional[int] = None) -> Dict[str, Any]:
    """
    Binary search over the branch's players sorted by jersey number.
    Steps: 1) load branch players  2) merge_sort by jersey_number  3) binary_search.
    Several players may (legitimately) share a number in one branch (different teams),
    so after a hit we widen left/right to collect every neighbour with the same key.
    Complexity: sort O(n log n) + search O(log n) (+ k for k duplicates), space O(n).
    """
    _require_staff(current_user)
    bid = _scope_branch(current_user, branch_id)
    players = [p for p in _branch_players(bid) if p["jersey_number"] is not None]
    ordered = merge_sort(players, key_fn=lambda p: p["jersey_number"])
    idx = binary_search(ordered, jersey_number, key_fn=lambda p: p["jersey_number"])
    matches: List[dict] = []
    if idx != -1:
        lo = idx
        while lo - 1 >= 0 and ordered[lo - 1]["jersey_number"] == jersey_number:
            lo -= 1
        hi = idx
        while hi + 1 < len(ordered) and ordered[hi + 1]["jersey_number"] == jersey_number:
            hi += 1
        matches = ordered[lo:hi + 1]
    return {
        "algorithm": "binary_search",
        "complexity": "O(log n) search after an O(n log n) merge sort",
        "branch_id": bid, "jersey_number": jersey_number,
        "searched": len(ordered), "found": len(matches) > 0, "items": matches,
    }


# ---------------------------------------------------------------------------
# Linear search - name / e-mail search
# ---------------------------------------------------------------------------

def search_players(current_user: CurrentUser, q: str, branch_id: Optional[int] = None) -> Dict[str, Any]:
    """
    Linear scan (unsorted data, substring match) over the branch's players.
    Case-insensitive on name and e-mail.
    Complexity: O(n * m) time for n players and a query of length m; O(k) extra space for k hits.
    """
    _require_staff(current_user)
    bid = _scope_branch(current_user, branch_id)
    needle = q.strip().lower()
    players = _branch_players(bid)

    def is_hit(p: dict) -> bool:
        return needle in (p["full_name"] or "").lower() or needle in (p["email"] or "").lower()

    hit_idx = linear_search_all(players, True, key_fn=is_hit)
    items = [players[i] for i in hit_idx]
    return {
        "algorithm": "linear_search",
        "complexity": "O(n*m) - every player is checked once",
        "branch_id": bid, "query": q, "searched": len(players), "count": len(items), "items": items,
    }


# ---------------------------------------------------------------------------
# Circular queue - net / practice rotation
# ---------------------------------------------------------------------------

def _minutes(t) -> int:
    if isinstance(t, timedelta):
        return int(t.total_seconds() // 60)
    h, m = str(t).split(":")[:2]
    return int(h) * 60 + int(m)


def _hhmm(total_minutes: int) -> str:
    return f"{(total_minutes // 60) % 24:02d}:{total_minutes % 60:02d}"


def session_rotation(session_id: int, current_user: CurrentUser) -> Dict[str, Any]:
    """
    Round-robin assignment of players to practice stations for one training session.
    Participants: players marked PRESENT / LATE if attendance exists, otherwise the team roster.
    Each round players are dealt to the stations in queue order, then the CircularQueue is
    rotated one place so everyone cycles through the stations.
    Complexity: O(S * n) for S stations and n players; each queue operation is O(1).
    """
    _require_staff(current_user)
    session = execute_query("SELECT * FROM training_sessions WHERE session_id = %s", (session_id,), fetch_one=True)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    enforce_branch_access(current_user, session["branch_id"])

    source = "attendance"
    people = execute_query(
        """
        SELECT p.player_id, u.full_name FROM attendance a
        JOIN players p ON p.player_id = a.player_id JOIN users u ON u.user_id = p.user_id
        WHERE a.session_id = %s AND a.status IN ('PRESENT', 'LATE')
        """,
        (session_id,),
    ) or []
    if not people and session.get("team_id"):
        source = "team roster"
        people = execute_query(
            """
            SELECT p.player_id, u.full_name FROM team_rosters tr
            JOIN players p ON p.player_id = tr.player_id JOIN users u ON u.user_id = p.user_id
            WHERE tr.team_id = %s AND tr.left_date IS NULL
            """,
            (session["team_id"],),
        ) or []
    if not people:
        raise HTTPException(status_code=422, detail="No players to rotate: mark attendance or attach a team to this session")
    people = merge_sort(people, key_fn=lambda r: r["full_name"])

    stations = list(DEFAULT_STATIONS)
    queue: CircularQueue = CircularQueue(len(people))
    for person in people:
        queue.enqueue(person)

    start = _minutes(session["start_time"])
    total = max(_minutes(session["end_time"]) - start, len(stations))
    slot = max(total // len(stations), 1)

    rounds = []
    for r in range(len(stations)):
        line_up = queue.to_list()
        buckets: Dict[str, List[dict]] = {name: [] for name in stations}
        for pos, person in enumerate(line_up):
            buckets[stations[pos % len(stations)]].append({"player_id": person["player_id"], "name": person["full_name"]})
        rounds.append({
            "round": r + 1,
            "from": _hhmm(start + r * slot),
            "to": _hhmm(start + (r + 1) * slot),
            "stations": [{"station": name, "players": buckets[name]} for name in stations],
        })
        queue.rotate()  # front player moves to the back -> new station next round

    return {
        "algorithm": "circular_queue",
        "complexity": "O(S*n) overall, O(1) per enqueue / dequeue / rotate",
        "session_id": session_id, "title": session["title"], "participants_from": source,
        "player_count": len(people), "station_count": len(stations), "rounds": rounds,
    }


def notifications_by_priority(user: CurrentUser, unread_only: bool = False, limit: int = 20) -> Dict[str, Any]:
    """Priority queue (min-heap): HIGH before MEDIUM before LOW; same priority -> newest first. O(n log n)."""
    sql = "SELECT notification_id, title, message, priority, category, is_read, created_at FROM notifications WHERE user_id = %s"
    if unread_only:
        sql += " AND is_read = FALSE"
    rows = execute_query(sql + " ORDER BY created_at DESC, notification_id DESC", (user.user_id,)) or []
    pq = PriorityQueue()
    for row in rows:
        pq.insert(row, row["priority"])
    items = []
    while not pq.is_empty() and len(items) < limit:
        items.append(pq.extract())
    unread = execute_query("SELECT COUNT(*) AS n FROM notifications WHERE user_id = %s AND is_read = FALSE",
                           (user.user_id,), fetch_one=True)
    return {"total": len(rows), "unread": int((unread or {}).get("n", 0)), "items": items}


def mark_notification_read(user: CurrentUser, notification_id: int) -> Dict[str, Any]:
    """Mark ONE of the caller's own notifications as read (404 for anyone else's, never reveals it exists)."""
    row = execute_query("SELECT notification_id FROM notifications WHERE notification_id = %s AND user_id = %s",
                        (notification_id, user.user_id), fetch_one=True)
    if not row:
        raise HTTPException(status_code=404, detail="Notification not found")
    execute_write("UPDATE notifications SET is_read = TRUE WHERE notification_id = %s AND user_id = %s",
                  (notification_id, user.user_id))
    return {"notification_id": notification_id, "is_read": True}


def mark_all_notifications_read(user: CurrentUser) -> Dict[str, Any]:
    changed = execute_write("UPDATE notifications SET is_read = TRUE WHERE user_id = %s AND is_read = FALSE",
                            (user.user_id,))
    return {"marked_read": int(changed or 0)}

