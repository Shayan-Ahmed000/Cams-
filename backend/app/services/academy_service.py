
"""
Academy Core Services
Branches, Players, Parents, Coaches, Teams, Training, Attendance, Trials, Bookings
All queries use parameterized mysql-connector-python (no ORM).
"""

from datetime import date, datetime, timedelta
from typing import Optional, List, Dict, Any

from fastapi import HTTPException

from app.core.config import get_settings
from app.core.database import execute_query, execute_write, get_cursor
from app.core.security import hash_password
from app.core.deps import enforce_branch_access, get_effective_branch_id
from app.dsa.sorting import merge_sort
from app.dsa.trial_queue import TrialQueue
from app.schemas.auth import CurrentUser
from app.utils.validators import calculate_age
from app.services.audit import log_action
from app.services.notification_events import notify_trial_result
from app.core.tz import now_local_naive, today_local

settings = get_settings()


def _like_escape(term: str) -> str:
    """Escape LIKE wildcards so a user typing % or _ searches for the literal character."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ============================================================================
# BRANCHES
# ============================================================================

def list_branches(current_user: CurrentUser, active_only: bool = True) -> List[dict]:
    if current_user.role == "OWNER":
        q = "SELECT * FROM branches"
        params: tuple = ()
        if active_only:
            q += " WHERE is_active = TRUE"
        q += " ORDER BY name"
    else:
        q = "SELECT * FROM branches WHERE branch_id = %s"
        params = (current_user.branch_id,)
        if active_only:
            q += " AND is_active = TRUE"
    return execute_query(q, params) or []


def get_branch(branch_id: int, current_user: CurrentUser) -> dict:
    row = execute_query("SELECT * FROM branches WHERE branch_id = %s", (branch_id,), fetch_one=True)
    if not row:
        raise HTTPException(status_code=404, detail="Branch not found")
    enforce_branch_access(current_user, branch_id)
    return row


def create_branch(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role != "OWNER":
        raise HTTPException(status_code=403, detail="Only OWNER can create branches")
    if execute_query("SELECT 1 FROM branches WHERE code = %s", (data["code"],), fetch_one=True):
        raise HTTPException(status_code=409, detail="A branch with this code already exists")
    new_id = execute_write(
        """
        INSERT INTO branches (academy_id, name, code, address_line1, address_line2, area, city,
                              postal_code, phone, email, capacity_players)
        VALUES (1, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            data["name"], data["code"], data["address_line1"], data.get("address_line2"),
            data["area"], data.get("city", "Karachi"), data.get("postal_code"),
            data["phone"], data.get("email"), data.get("capacity_players", 200),
        ),
        return_lastrowid=True,
    )
    log_action(current_user.user_id, "BRANCH_CREATED", "branch", new_id, new_id, new={"name": data["name"], "code": data["code"]})
    return execute_query("SELECT * FROM branches WHERE branch_id = %s", (new_id,), fetch_one=True)


def update_branch(branch_id: int, data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    enforce_branch_access(current_user, branch_id)
    fields, values = [], []
    for k in ("name", "address_line1", "address_line2", "area", "postal_code", "phone", "email",
              "capacity_players", "is_active", "manager_user_id"):
        if k in data and data[k] is not None:
            fields.append(f"{k} = %s")
            values.append(data[k])
    if not fields:
        return get_branch(branch_id, current_user)
    old = get_branch(branch_id, current_user)
    values.append(branch_id)
    execute_write(f"UPDATE branches SET {', '.join(fields)} WHERE branch_id = %s", tuple(values))
    changed = {k: data[k] for k in data if data[k] is not None}
    log_action(current_user.user_id, "BRANCH_UPDATED", "branch", branch_id, branch_id,
               old={k: old.get(k) for k in changed}, new=changed)
    return get_branch(branch_id, current_user)


# ============================================================================
# PLAYERS
# ============================================================================

def list_players(
    current_user: CurrentUser,
    branch_id: Optional[int] = None,
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> Dict[str, Any]:
    conditions, params = ["1=1"], []

    if current_user.role == "PLAYER":
        conditions.append("p.user_id = %s")
        params.append(current_user.user_id)
    elif current_user.role == "PARENT":
        conditions.append("""
            EXISTS (
                SELECT 1
                FROM parent_player_links pl
                JOIN parents pr ON pr.parent_id = pl.parent_id
                WHERE pl.player_id = p.player_id
                  AND pr.user_id = %s
            )
        """)
        params.append(current_user.user_id)
    elif current_user.role in ("OWNER", "BRANCH_MANAGER", "COACH", "ACCOUNTANT"):
        effective = get_effective_branch_id(current_user, branch_id)
        if effective is not None:
            conditions.append("p.branch_id = %s")
            params.append(effective)
    else:
        raise HTTPException(status_code=403, detail="Access denied")

    if status_filter:
        conditions.append("p.status = %s")
        params.append(status_filter)

    term = (search or "").strip()
    if term:
        # Short terms (1-2 chars) match the START of the name only, otherwise typing "a"
        # would match nearly everybody. Longer terms match anywhere in the name.
        esc = _like_escape(term)
        clauses = ["u.full_name LIKE %s"]
        params.append(f"{esc}%" if len(term) < 3 else f"%{esc}%")
        if term.isdigit():
            clauses.append("u.phone LIKE %s")
            params.append(f"%{esc}%")
        if len(term) >= 3 or "@" in term:
            clauses.append("u.email LIKE %s")
            params.append(f"{esc}%" if "@" not in term and len(term) < 3 else f"%{esc}%")
        conditions.append("(" + " OR ".join(clauses) + ")")

    where = " AND ".join(conditions)
    count_row = execute_query(
        f"SELECT COUNT(*) AS total FROM players p JOIN users u ON u.user_id = p.user_id WHERE {where}",
        tuple(params),
        fetch_one=True,
    )
    total = count_row["total"] if count_row else 0
    offset = (page - 1) * page_size

    rows = execute_query(
        f"""
        SELECT p.*, u.full_name, u.email, u.phone, u.is_email_verified, b.name AS branch_name
        FROM players p
        JOIN users u ON u.user_id = p.user_id
        JOIN branches b ON b.branch_id = p.branch_id
        WHERE {where}
        ORDER BY u.full_name
        LIMIT %s OFFSET %s
        """,
        tuple(params + [page_size, offset]),
    ) or []

    for r in rows:
        r["age"] = calculate_age(r["date_of_birth"])

    return {
        "items": rows,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size if page_size else 0,
    }


def get_player(player_id: int, current_user: CurrentUser) -> dict:
    row = execute_query(
        """
        SELECT p.*, u.full_name, u.email, u.phone, b.name AS branch_name
        FROM players p
        JOIN users u ON u.user_id = p.user_id
        JOIN branches b ON b.branch_id = p.branch_id
        WHERE p.player_id = %s
        """,
        (player_id,),
        fetch_one=True,
    )
    if not row:
        raise HTTPException(status_code=404, detail="Player not found")

    if current_user.role == "OWNER":
        pass
    elif current_user.role in ("BRANCH_MANAGER", "COACH", "ACCOUNTANT"):
        enforce_branch_access(current_user, row["branch_id"])
    elif current_user.role == "PLAYER":
        if row["user_id"] != current_user.user_id:
            raise HTTPException(status_code=403, detail="Access denied")
    elif current_user.role == "PARENT":
        linked = execute_query(
            """
            SELECT pl.player_id
            FROM parent_player_links pl
            JOIN parents pr ON pr.parent_id = pl.parent_id
            WHERE pl.player_id = %s AND pr.user_id = %s
            """,
            (player_id, current_user.user_id),
            fetch_one=True,
        )
        if not linked:
            raise HTTPException(status_code=403, detail="Access denied")
    else:
        raise HTTPException(status_code=403, detail="Access denied")

    row["age"] = calculate_age(row["date_of_birth"])
    return row


def _issue_verification(user_id: int, email: str) -> dict:
    """Send (or, without SMTP, preview) the email verification code for a staff-created account."""
    from app.services.auth_service import _create_email_otp
    try:
        return _create_email_otp(user_id, email.lower())
    except Exception:  # never fail the creation because the mail server is down
        return {"message": "Account created, but the verification code could not be sent. Use 'Resend code' on the login page."}


def create_player(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Only Owner or Branch Manager can register players")
    enforce_branch_access(current_user, data["branch_id"])

    existing = execute_query(
        "SELECT user_id, role FROM users WHERE email = %s",
        (data["email"].lower(),),
        fetch_one=True,
    )
    existing_user_id = None
    if existing:
        if existing.get("role") not in (None, "PLAYER"):
            raise HTTPException(status_code=409, detail="Email already registered to a non-player account")
        dup_player = execute_query(
            "SELECT player_id FROM players WHERE user_id = %s",
            (existing["user_id"],),
            fetch_one=True,
        )
        if dup_player:
            raise HTTPException(status_code=409, detail="Player profile already exists for this account")
        existing_user_id = existing["user_id"]

    admission = data.get("admission_date") or today_local()
    with get_cursor() as cur:
        if existing_user_id is not None:
            cur.execute(
                """
                UPDATE users
                SET full_name = COALESCE(%s, full_name),
                    phone = COALESCE(%s, phone),
                    branch_id = COALESCE(%s, branch_id),
                    role = 'PLAYER',
                    is_active = TRUE
                WHERE user_id = %s
                """,
                (
                    data.get("full_name"),
                    data.get("phone"),
                    data.get("branch_id"),
                    existing_user_id,
                ),
            )
            user_id = existing_user_id
        else:
            cur.execute(
                """
                INSERT INTO users (email, password_hash, full_name, phone, role, branch_id, is_email_verified, is_active)
                VALUES (%s, %s, %s, %s, 'PLAYER', %s, FALSE, TRUE)
                """,
                (
                    data["email"].lower(),
                    hash_password(data["password"]),
                    data["full_name"],
                    data.get("phone"),
                    data["branch_id"],
                ),
            )
            user_id = cur.lastrowid
        cur.execute(
            """
            INSERT INTO players (user_id, branch_id, date_of_birth, gender, blood_group, batting_style,
                                 bowling_style, player_role, jersey_number, height_cm, weight_kg,
                                 fitness_notes, medical_notes, admission_date, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'ACTIVE')
            """,
            (
                user_id, data["branch_id"], data["date_of_birth"], data.get("gender", "MALE"),
                data.get("blood_group"), data.get("batting_style", "RIGHT_HAND"),
                data.get("bowling_style"), data.get("player_role", "BATSMAN"),
                data.get("jersey_number"), data.get("height_cm"), data.get("weight_kg"),
                data.get("fitness_notes"), data.get("medical_notes"), admission,
            ),
        )
        player_id = cur.lastrowid
    log_action(current_user.user_id, "PLAYER_CREATED", "player", player_id, data["branch_id"],
               new={"name": data["full_name"], "email": data["email"].lower(), "role": data.get("player_role", "BATSMAN")})
    result = dict(get_player(player_id, current_user))
    result["email_verification"] = _issue_verification(user_id, data["email"])
    return result


def update_player(player_id: int, data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH", "PLAYER"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    player = get_player(player_id, current_user)

    player_fields = {
        "batting_style", "bowling_style", "player_role", "jersey_number",
        "height_cm", "weight_kg", "fitness_notes", "medical_notes", "status", "branch_id"
    }

    if "branch_id" in data and data["branch_id"] is not None:
        if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
            raise HTTPException(status_code=403, detail="Only Owner or Branch Manager can assign or transfer branch")
        branch_row = execute_query(
            "SELECT branch_id FROM branches WHERE branch_id = %s AND is_active = TRUE",
            (data["branch_id"],),
            fetch_one=True,
        )
        if not branch_row:
            raise HTTPException(status_code=400, detail="Target branch does not exist or is inactive")
        enforce_branch_access(current_user, data["branch_id"])

    if current_user.role == "PLAYER":
        forbidden = [
            key for key in player_fields
            if key in data and data[key] is not None
        ]
        if forbidden:
            raise HTTPException(
                status_code=403,
                detail="Players can only update their name and phone"
            )

    if current_user.role == "COACH":
        forbidden = [
            key for key in ("medical_notes", "status")
            if key in data and data[key] is not None
        ]
        if forbidden:
            raise HTTPException(
                status_code=403,
                detail="Insufficient privileges to update these fields"
            )

    fields, vals = [], []

    if data.get("full_name"):
        fields.append("full_name = %s")
        vals.append(data["full_name"])

    if "phone" in data and data["phone"] is not None:
        fields.append("phone = %s")
        vals.append(data["phone"])

    if "branch_id" in data and data["branch_id"] is not None:
        fields.append("branch_id = %s")
        vals.append(data["branch_id"])

    if fields:
        vals.append(player["user_id"])
        execute_write(
            f"UPDATE users SET {', '.join(fields)} WHERE user_id = %s",
            tuple(vals)
        )

    pfields, pvals = [], []

    for key in player_fields:
        if key in data and data[key] is not None:
            pfields.append(f"{key} = %s")
            pvals.append(data[key])

    if pfields:
        pvals.append(player_id)
        execute_write(
            f"UPDATE players SET {', '.join(pfields)} WHERE player_id = %s",
            tuple(pvals)
        )

    changed = {k: data[k] for k in list(player_fields) + ["full_name", "phone"]
               if k in data and data[k] is not None and player.get(k) != data[k]}
    if changed:
        action = "PLAYER_STATUS_CHANGED" if "status" in changed else "PLAYER_UPDATED"
        log_action(current_user.user_id, action, "player", player_id, player["branch_id"],
                   old={k: player.get(k) for k in changed}, new=changed)

    return get_player(player_id, current_user)

# ============================================================================
# PARENTS
# ============================================================================

def create_parent(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    player_ids = list(set(data.get("player_ids") or []))
    for pid in player_ids:
        player = execute_query(
            "SELECT player_id, branch_id FROM players WHERE player_id = %s",
            (pid,),
            fetch_one=True,
        )
        if not player:
            raise HTTPException(status_code=404, detail=f"Player {pid} not found")
        enforce_branch_access(current_user, player["branch_id"])

    existing = execute_query(
        "SELECT user_id FROM users WHERE email = %s",
        (data["email"].lower(),),
        fetch_one=True,
    )
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")

    with get_cursor() as cur:
        cur.execute(
            """
            INSERT INTO users (email, password_hash, full_name, phone, role, is_email_verified, is_active)
            VALUES (%s, %s, %s, %s, 'PARENT', FALSE, TRUE)
            """,
            (data["email"].lower(), hash_password(data["password"]), data["full_name"], data.get("phone")),
        )
        user_id = cur.lastrowid
        cur.execute(
            "INSERT INTO parents (user_id, emergency_contact, relationship_notes) VALUES (%s, %s, %s)",
            (user_id, data.get("emergency_contact"), data.get("relationship_notes")),
        )
        parent_id = cur.lastrowid
        for pid in player_ids:
            cur.execute(
                """
                INSERT IGNORE INTO parent_player_links
                (parent_id, player_id, relationship, is_primary)
                VALUES (%s, %s, 'GUARDIAN', TRUE)
                """,
                (parent_id, pid),
            )

    log_action(current_user.user_id, "PARENT_CREATED", "parent", parent_id, current_user.branch_id,
               new={"name": data["full_name"], "linked_players": player_ids})
    result = dict(get_parent(parent_id, current_user))
    result["email_verification"] = _issue_verification(user_id, data["email"])
    return result


def get_parent(parent_id: int, current_user: CurrentUser) -> dict:
    row = execute_query(
        """
        SELECT pr.parent_id, pr.user_id, pr.emergency_contact, pr.relationship_notes,
               u.full_name, u.email, u.phone
        FROM parents pr
        JOIN users u ON u.user_id = pr.user_id
        WHERE pr.parent_id = %s
        """,
        (parent_id,),
        fetch_one=True,
    )
    if not row:
        raise HTTPException(status_code=404, detail="Parent not found")

    if current_user.role == "OWNER":
        pass
    elif current_user.role == "PARENT":
        if row["user_id"] != current_user.user_id:
            raise HTTPException(status_code=403, detail="Access denied")
    elif current_user.role != "BRANCH_MANAGER":
        raise HTTPException(status_code=403, detail="Access denied")

    links = execute_query(
        """
        SELECT p.player_id, u.full_name, p.branch_id, pl.relationship
        FROM parent_player_links pl
        JOIN players p ON p.player_id = pl.player_id
        JOIN users u ON u.user_id = p.user_id
        WHERE pl.parent_id = %s
        """,
        (parent_id,),
    ) or []

    if current_user.role == "BRANCH_MANAGER":
        if not links:
            raise HTTPException(status_code=403, detail="Access denied")
        for player in links:
            enforce_branch_access(current_user, player["branch_id"])

    row["linked_players"] = links
    return row


def link_parent_player(parent_id: int, player_id: int, relationship: str, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    parent = execute_query(
        "SELECT parent_id FROM parents WHERE parent_id = %s",
        (parent_id,),
        fetch_one=True,
    )
    if not parent:
        raise HTTPException(status_code=404, detail="Parent not found")

    player = execute_query(
        "SELECT player_id, branch_id FROM players WHERE player_id = %s",
        (player_id,),
        fetch_one=True,
    )
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")

    enforce_branch_access(current_user, player["branch_id"])

    if current_user.role == "BRANCH_MANAGER":
        existing_branch_link = execute_query(
            """
            SELECT 1
            FROM parent_player_links pl
            JOIN players p ON p.player_id = pl.player_id
            WHERE pl.parent_id = %s AND p.branch_id = %s
            LIMIT 1
            """,
            (parent_id, current_user.branch_id),
            fetch_one=True,
        )

        if not existing_branch_link:
            raise HTTPException(
                status_code=403,
                detail="You can only link this parent if they already have a player in your branch"
            )

    execute_write(
        """
        INSERT INTO parent_player_links (parent_id, player_id, relationship, is_primary)
        VALUES (%s, %s, %s, TRUE)
        ON DUPLICATE KEY UPDATE relationship = VALUES(relationship)
        """,
        (parent_id, player_id, relationship),
    )
    log_action(current_user.user_id, "PARENT_LINKED", "parent", parent_id, player["branch_id"],
               new={"player_id": player_id, "relationship": relationship})
    return get_parent(parent_id, current_user)

def list_parents(current_user: CurrentUser) -> List[dict]:
    """Parents linked to at least one player the caller may see (Owner: all)."""
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    cond, params = "", []
    if current_user.role == "BRANCH_MANAGER":
        cond = "WHERE EXISTS (SELECT 1 FROM parent_player_links x JOIN players xp ON xp.player_id = x.player_id WHERE x.parent_id = pr.parent_id AND xp.branch_id = %s)"
        params.append(current_user.branch_id if current_user.branch_id is not None else 0)
    rows = execute_query(
        f"""
        SELECT pr.parent_id, pr.user_id, pr.emergency_contact, u.full_name, u.email, u.phone,
               (SELECT GROUP_CONCAT(pu.full_name SEPARATOR ', ')
                  FROM parent_player_links pl JOIN players p ON p.player_id = pl.player_id
                  JOIN users pu ON pu.user_id = p.user_id WHERE pl.parent_id = pr.parent_id) AS children
        FROM parents pr JOIN users u ON u.user_id = pr.user_id
        {cond}
        ORDER BY u.full_name
        """,
        tuple(params),
    ) or []
    return rows


# ============================================================================
# COACHES / STAFF
# ============================================================================

def list_coaches(current_user: CurrentUser, branch_id: Optional[int] = None) -> List[dict]:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["u.role = 'COACH'", "u.is_active = TRUE"], []
    if effective is not None:
        conditions.append("u.branch_id = %s")
        params.append(effective)
    where = " AND ".join(conditions)
    return execute_query(
        f"""
        SELECT c.coach_id, c.user_id, c.specialization, c.experience_years, c.is_head_coach,
               c.certifications, c.bio, u.full_name, u.email, u.phone, u.branch_id, u.is_active,
               u.is_email_verified
        FROM coaches c JOIN users u ON u.user_id = c.user_id
        WHERE {where}
        ORDER BY u.full_name
        """,
        tuple(params),
    ) or []


def create_coach(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    enforce_branch_access(current_user, data["branch_id"])
    existing = execute_query(
        "SELECT user_id FROM users WHERE email = %s",
        (data["email"].lower(),),
        fetch_one=True,
    )
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")
    with get_cursor() as cur:
        cur.execute(
            """
            INSERT INTO users (email, password_hash, full_name, phone, role, branch_id, is_email_verified, is_active)
            VALUES (%s, %s, %s, %s, 'COACH', %s, FALSE, TRUE)
            """,
            (data["email"].lower(), hash_password(data["password"]), data["full_name"],
             data.get("phone"), data["branch_id"]),
        )
        user_id = cur.lastrowid
        cur.execute(
            """
            INSERT INTO coaches (user_id, specialization, experience_years, certifications, bio, is_head_coach)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (user_id, data.get("specialization"), data.get("experience_years", 0),
             data.get("certifications"), data.get("bio"), data.get("is_head_coach", False)),
        )
        coach_id = cur.lastrowid
    log_action(current_user.user_id, "COACH_CREATED", "coach", coach_id, data["branch_id"],
               new={"name": data["full_name"], "email": data["email"].lower()})
    rows = list_coaches(current_user, data["branch_id"])
    result = dict(next((r for r in rows if r["coach_id"] == coach_id), {"coach_id": coach_id}))
    result["email_verification"] = _issue_verification(user_id, data["email"])
    return result


# ============================================================================
# TEAMS
# ============================================================================

def list_teams(current_user: CurrentUser, branch_id: Optional[int] = None) -> List[dict]:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["t.is_active = TRUE"], []
    if effective is not None:
        conditions.append("t.branch_id = %s")
        params.append(effective)
    where = " AND ".join(conditions)
    return execute_query(
        f"""
        SELECT t.*, b.name AS branch_name, ag.name AS age_group_name,
               u.full_name AS coach_name,
               (SELECT COUNT(*) FROM team_rosters tr WHERE tr.team_id = t.team_id AND tr.left_date IS NULL) AS player_count
        FROM teams t
        JOIN branches b ON b.branch_id = t.branch_id
        JOIN age_groups ag ON ag.age_group_id = t.age_group_id
        LEFT JOIN coaches c ON c.coach_id = t.coach_id
        LEFT JOIN users u ON u.user_id = c.user_id
        WHERE {where}
        ORDER BY b.name, ag.min_age, t.name
        """,
        tuple(params),
    ) or []


def list_age_groups() -> List[dict]:
    return execute_query("SELECT * FROM age_groups ORDER BY min_age, name") or []


def create_team(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    enforce_branch_access(current_user, data["branch_id"])
    if not execute_query("SELECT 1 FROM age_groups WHERE age_group_id = %s", (data["age_group_id"],), fetch_one=True):
        raise HTTPException(status_code=404, detail="Age group not found")
    if data.get("coach_id"):
        coach = execute_query(
            "SELECT u.branch_id FROM coaches c JOIN users u ON u.user_id = c.user_id WHERE c.coach_id = %s",
            (data["coach_id"],), fetch_one=True,
        )
        if not coach:
            raise HTTPException(status_code=404, detail="Coach not found")
        if coach["branch_id"] != data["branch_id"]:
            raise HTTPException(status_code=400, detail="Coach must belong to the same branch as the team")
    dup = execute_query(
        "SELECT 1 FROM teams WHERE branch_id = %s AND name = %s AND is_active = TRUE",
        (data["branch_id"], data["name"]), fetch_one=True,
    )
    if dup:
        raise HTTPException(status_code=409, detail="A team with this name already exists in this branch")
    new_id = execute_write(
        """
        INSERT INTO teams (branch_id, age_group_id, name, short_name, coach_id, max_players)
        VALUES (%s, %s, %s, %s, %s, %s)
        """,
        (data["branch_id"], data["age_group_id"], data["name"], data.get("short_name"),
         data.get("coach_id"), data.get("max_players", 16)),
        return_lastrowid=True,
    )
    log_action(current_user.user_id, "TEAM_CREATED", "team", new_id, data["branch_id"], new={"name": data["name"]})
    teams = list_teams(current_user, data["branch_id"])
    return next((t for t in teams if t["team_id"] == new_id), {"team_id": new_id})


def add_to_roster(team_id: int, data: dict, current_user: CurrentUser) -> dict:
    team = execute_query("SELECT * FROM teams WHERE team_id = %s", (team_id,), fetch_one=True)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    enforce_branch_access(current_user, team["branch_id"])

    player = execute_query(
        "SELECT player_id, branch_id, status FROM players WHERE player_id = %s",
        (data["player_id"],),
        fetch_one=True,
    )
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    if player["branch_id"] != team["branch_id"]:
        raise HTTPException(status_code=400, detail="Player and team must belong to the same branch")
    if player["status"] != "ACTIVE":
        raise HTTPException(status_code=400, detail=f"Only ACTIVE players can join a team (player is {player['status']})")

    # Checks + insert in ONE transaction under a lock on the team row, so parallel requests cannot add the same player
    # twice, overfill the team or hand out the same jersey number. ((team_id, player_id, left_date) is UNIQUE but
    # left_date is NULL for active rows and MySQL treats NULLs as distinct, so duplicates must be prevented here.)
    joined = data.get("joined_date") or today_local()
    with get_cursor() as cur:
        cur.execute("SELECT max_players FROM teams WHERE team_id = %s FOR UPDATE", (team_id,))
        max_players = cur.fetchone()["max_players"]
        cur.execute(
            "SELECT 1 FROM team_rosters WHERE team_id = %s AND player_id = %s AND left_date IS NULL",
            (team_id, data["player_id"]),
        )
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Player is already in this team")
        cur.execute("SELECT COUNT(*) AS c FROM team_rosters WHERE team_id = %s AND left_date IS NULL", (team_id,))
        if cur.fetchone()["c"] >= max_players:
            raise HTTPException(status_code=409, detail=f"Team is full (max {max_players} players)")
        if data.get("jersey_number") is not None:
            cur.execute(
                "SELECT 1 FROM team_rosters WHERE team_id = %s AND jersey_number = %s AND left_date IS NULL",
                (team_id, data["jersey_number"]),
            )
            if cur.fetchone():
                raise HTTPException(status_code=409, detail=f"Jersey number {data['jersey_number']} is already taken in this team")
        cur.execute(
            """
            INSERT INTO team_rosters (team_id, player_id, joined_date, jersey_number, is_captain, is_vice_captain)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (team_id, data["player_id"], joined, data.get("jersey_number"),
             data.get("is_captain", False), data.get("is_vice_captain", False)),
        )
    log_action(current_user.user_id, "ROSTER_PLAYER_ADDED", "team", team_id, team["branch_id"],
               new={"player_id": data["player_id"], "jersey_number": data.get("jersey_number")})
    return {"message": "Player added to roster", "team_id": team_id, "player_id": data["player_id"]}


def remove_from_roster(team_id: int, player_id: int, current_user: CurrentUser) -> dict:
    """Soft remove: keeps history by setting left_date."""
    team = execute_query("SELECT * FROM teams WHERE team_id = %s", (team_id,), fetch_one=True)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    enforce_branch_access(current_user, team["branch_id"])
    n = execute_write(
        "UPDATE team_rosters SET left_date = CURDATE() WHERE team_id = %s AND player_id = %s AND left_date IS NULL",
        (team_id, player_id),
    )
    if not n:
        raise HTTPException(status_code=404, detail="Player is not in this team's active roster")
    log_action(current_user.user_id, "ROSTER_PLAYER_REMOVED", "team", team_id, team["branch_id"], new={"player_id": player_id})
    return {"message": "Player removed from roster", "team_id": team_id, "player_id": player_id}


def get_roster(team_id: int, current_user: CurrentUser) -> List[dict]:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    team = execute_query("SELECT * FROM teams WHERE team_id = %s", (team_id,), fetch_one=True)
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    enforce_branch_access(current_user, team["branch_id"])
    return execute_query(
        """
        SELECT tr.*, u.full_name, p.player_role, p.batting_style, p.jersey_number AS player_jersey
        FROM team_rosters tr
        JOIN players p ON p.player_id = tr.player_id
        JOIN users u ON u.user_id = p.user_id
        WHERE tr.team_id = %s AND tr.left_date IS NULL
        ORDER BY tr.is_captain DESC, u.full_name
        """,
        (team_id,),
    ) or []


# ============================================================================
# TRAINING SESSIONS & ATTENDANCE
# ============================================================================

def list_sessions(
    current_user: CurrentUser,
    branch_id: Optional[int] = None,
    from_date: Optional[date] = None,
    to_date: Optional[date] = None,
) -> List[dict]:
    if current_user.role == "ACCOUNTANT":
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["1=1"], []
    if effective is not None:
        conditions.append("s.branch_id = %s")
        params.append(effective)
    if from_date:
        conditions.append("s.session_date >= %s")
        params.append(from_date)
    if to_date:
        conditions.append("s.session_date <= %s")
        params.append(to_date)
    where = " AND ".join(conditions)
    return execute_query(
        f"""
        SELECT s.*, b.name AS branch_name, t.name AS team_name, u.full_name AS coach_name
        FROM training_sessions s
        JOIN branches b ON b.branch_id = s.branch_id
        LEFT JOIN teams t ON t.team_id = s.team_id
        LEFT JOIN coaches c ON c.coach_id = s.coach_id
        LEFT JOIN users u ON u.user_id = c.user_id
        WHERE {where}
        ORDER BY s.session_date DESC, s.start_time
        """,
        tuple(params),
    ) or []


def _validate_session_refs(data: dict) -> None:
    """team / ground / coach must exist and belong to the session's branch."""
    bid = data["branch_id"]
    if data.get("team_id"):
        t = execute_query("SELECT branch_id FROM teams WHERE team_id = %s", (data["team_id"],), fetch_one=True)
        if not t:
            raise HTTPException(status_code=404, detail="Team not found")
        if t["branch_id"] != bid:
            raise HTTPException(status_code=400, detail="Team belongs to a different branch")
    if data.get("ground_id"):
        g = execute_query("SELECT branch_id FROM grounds WHERE ground_id = %s", (data["ground_id"],), fetch_one=True)
        if not g:
            raise HTTPException(status_code=404, detail="Ground not found")
        if g["branch_id"] != bid:
            raise HTTPException(status_code=400, detail="Ground belongs to a different branch")
    if data.get("coach_id"):
        c = execute_query(
            "SELECT u.branch_id FROM coaches c JOIN users u ON u.user_id = c.user_id WHERE c.coach_id = %s",
            (data["coach_id"],), fetch_one=True,
        )
        if not c:
            raise HTTPException(status_code=404, detail="Coach not found")
        if c["branch_id"] != bid:
            raise HTTPException(status_code=400, detail="Coach belongs to a different branch")


def create_session(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    enforce_branch_access(current_user, data["branch_id"])
    if data["start_time"] >= data["end_time"]:
        raise HTTPException(status_code=422, detail="start_time must be before end_time")
    _validate_session_refs(data)
    new_id = execute_write(
        """
        INSERT INTO training_sessions
            (branch_id, team_id, ground_id, coach_id, title, session_date, start_time, end_time,
             session_type, is_recurring, recurrence_rule, max_participants, notes, created_by, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'SCHEDULED')
        """,
        (
            data["branch_id"], data.get("team_id"), data.get("ground_id"), data.get("coach_id"),
            data["title"], data["session_date"], data["start_time"], data["end_time"],
            data.get("session_type", "NETS"), data.get("is_recurring", False),
            data.get("recurrence_rule"), data.get("max_participants", 20), data.get("notes"),
            current_user.user_id,
        ),
        return_lastrowid=True,
    )
    log_action(current_user.user_id, "SESSION_CREATED", "training_session", new_id, data["branch_id"],
               new={"title": data["title"], "date": data["session_date"]})
    rows = list_sessions(current_user, data["branch_id"])
    return next((s for s in rows if s["session_id"] == new_id), {"session_id": new_id})


_SESSION_TRANSITIONS = {
    "SCHEDULED": {"ONGOING", "COMPLETED", "CANCELLED"},
    "ONGOING": {"COMPLETED", "CANCELLED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}


def _check_session_transition(current: Optional[str], new: Optional[str]) -> None:
    """Reject impossible status moves (e.g. reviving a CANCELLED session) with 409, not a silent overwrite."""
    if new is None or new == current:
        return
    allowed = _SESSION_TRANSITIONS.get(current)
    if allowed is not None and new not in allowed:
        raise HTTPException(status_code=409, detail=f"Cannot change a {current} session to {new}")


def update_session(session_id: int, data: dict, current_user: CurrentUser) -> dict:
    """Change status (SCHEDULED/ONGOING/COMPLETED/CANCELLED), notes, title or time."""
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    session = execute_query("SELECT * FROM training_sessions WHERE session_id = %s", (session_id,), fetch_one=True)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    enforce_branch_access(current_user, session["branch_id"])
    _check_session_transition(session.get("status"), data.get("status"))
    fields, vals = [], []
    for k in ("title", "status", "notes", "session_date", "start_time", "end_time"):
        if data.get(k) is not None:
            fields.append(f"{k} = %s")
            vals.append(data[k])
    st = data.get("start_time") or session["start_time"]
    et = data.get("end_time") or session["end_time"]
    if str(st) >= str(et):
        raise HTTPException(status_code=422, detail="start_time must be before end_time")
    if not fields:
        return session
    vals.append(session_id)
    execute_write(f"UPDATE training_sessions SET {', '.join(fields)} WHERE session_id = %s", tuple(vals))
    changed = {k: data[k] for k in data if data[k] is not None}
    action = "SESSION_STATUS_CHANGED" if "status" in changed else "SESSION_UPDATED"
    log_action(current_user.user_id, action, "training_session", session_id, session["branch_id"],
               old={k: session.get(k) for k in changed}, new=changed)
    rows = list_sessions(current_user, session["branch_id"])
    return next((r for r in rows if r["session_id"] == session_id), session)


def mark_attendance(session_id: int, records: List[dict], current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    session = execute_query(
        "SELECT * FROM training_sessions WHERE session_id = %s",
        (session_id,),
        fetch_one=True,
    )
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    enforce_branch_access(current_user, session["branch_id"])
    if session["status"] == "CANCELLED":
        raise HTTPException(status_code=400, detail="Cannot mark attendance for a cancelled session")

    # Every player must exist and belong to the session's branch
    for rec in records:
        pl = execute_query("SELECT branch_id FROM players WHERE player_id = %s", (rec["player_id"],), fetch_one=True)
        if not pl:
            raise HTTPException(status_code=404, detail=f"Player {rec['player_id']} not found")
        if pl["branch_id"] != session["branch_id"]:
            raise HTTPException(status_code=400, detail=f"Player {rec['player_id']} belongs to a different branch")

    marked = changed = 0
    with get_cursor() as cur:
        for rec in records:
            cur.execute(
                "SELECT attendance_id, status FROM attendance WHERE session_id = %s AND player_id = %s",
                (session_id, rec["player_id"]),
            )
            old = cur.fetchone()
            if old is None:
                cur.execute(
                    """
                    INSERT INTO attendance (session_id, player_id, status, marked_by, notes)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (session_id, rec["player_id"], rec["status"], current_user.user_id, rec.get("notes")),
                )
                marked += 1
            elif old["status"] != rec["status"]:
                cur.execute(
                    "UPDATE attendance SET status = %s, notes = %s, marked_by = %s, marked_at = NOW() WHERE attendance_id = %s",
                    (rec["status"], rec.get("notes"), current_user.user_id, old["attendance_id"]),
                )
                cur.execute(
                    """
                    INSERT INTO attendance_audit (attendance_id, old_status, new_status, changed_by, change_reason)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (old["attendance_id"], old["status"], rec["status"], current_user.user_id,
                     rec.get("notes") or "Attendance corrected"),
                )
                changed += 1
    log_action(current_user.user_id, "ATTENDANCE_MARKED", "training_session", session_id, session["branch_id"],
               new={"new_records": marked, "corrections": changed})
    return {
        "message": f"Attendance saved: {marked} new, {changed} corrected",
        "session_id": session_id, "marked": marked, "corrected": changed,
    }


def _session_access(session_id: int, current_user: CurrentUser) -> dict:
    session = execute_query(
        "SELECT * FROM training_sessions WHERE session_id = %s",
        (session_id,),
        fetch_one=True,
    )
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    enforce_branch_access(current_user, session["branch_id"])
    return session


def get_session_attendance(session_id: int, current_user: CurrentUser) -> List[dict]:
    _session_access(session_id, current_user)
    extra, params = "", [session_id]
    if current_user.role == "PLAYER":
        extra = " AND p.user_id = %s"
        params.append(current_user.user_id)
    elif current_user.role == "PARENT":
        extra = """ AND EXISTS (SELECT 1 FROM parent_player_links pl JOIN parents pr ON pr.parent_id = pl.parent_id
                                 WHERE pl.player_id = p.player_id AND pr.user_id = %s)"""
        params.append(current_user.user_id)
    return execute_query(
        f"""
        SELECT a.*, u.full_name AS player_name, mu.full_name AS marked_by_name
        FROM attendance a
        JOIN players p ON p.player_id = a.player_id
        JOIN users u ON u.user_id = p.user_id
        LEFT JOIN users mu ON mu.user_id = a.marked_by
        WHERE a.session_id = %s{extra}
        ORDER BY u.full_name
        """,
        tuple(params),
    ) or []


def get_attendance_history(session_id: int, current_user: CurrentUser) -> List[dict]:
    """Every status correction (old → new, who, when) for a session."""
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    _session_access(session_id, current_user)
    return execute_query(
        """
        SELECT aa.*, u.full_name AS player_name, cu.full_name AS changed_by_name
        FROM attendance_audit aa
        JOIN attendance a ON a.attendance_id = aa.attendance_id
        JOIN players p ON p.player_id = a.player_id
        JOIN users u ON u.user_id = p.user_id
        JOIN users cu ON cu.user_id = aa.changed_by
        WHERE a.session_id = %s
        ORDER BY aa.changed_at DESC
        """,
        (session_id,),
    ) or []


# ============================================================================
# TRIALS
# ============================================================================


def submit_trial(data: dict, current_user: Optional[CurrentUser] = None) -> dict:
    branch_id = data["branch_id"]
    branch = execute_query(
        "SELECT branch_id FROM branches WHERE branch_id = %s AND is_active = TRUE",
        (branch_id,),
        fetch_one=True,
    )
    if not branch:
        raise HTTPException(status_code=404, detail="Active branch not found")
    if current_user:
        enforce_branch_access(current_user, branch_id)

    # Short-window de-duplication: the same child (branch + phone + name) re-sent within a few minutes while the first
    # application is still waiting is a double click / bot loop, whatever date of birth the copy claims. Decided
    # applications (accepted / rejected / converted) never block a retry; siblings (different names) are allowed.
    window = int(getattr(settings, "TRIAL_DEDUPE_MINUTES", 0) or 0)
    if window > 0:
        recent = execute_query(
            "SELECT application_id FROM trial_applications WHERE branch_id = %s AND phone = %s "
            "AND LOWER(TRIM(full_name)) = LOWER(TRIM(%s)) AND application_date >= (NOW() - INTERVAL %s MINUTE) "
            "AND status IN ('PENDING', 'UNDER_EVALUATION', 'WAITLISTED') LIMIT 1",
            (branch_id, data["phone"], data["full_name"], window), fetch_one=True)
        if recent:
            raise HTTPException(status_code=409, detail="This application was just received. Please wait a few minutes before sending it again.")

    # Same child applying twice to the same branch while still in the queue
    dup = execute_query(
        """
        SELECT application_id FROM trial_applications
        WHERE branch_id = %s AND phone = %s AND full_name = %s AND date_of_birth = %s
          AND status IN ('PENDING', 'UNDER_EVALUATION', 'WAITLISTED')
        """,
        (branch_id, data["phone"], data["full_name"], data["date_of_birth"]),
        fetch_one=True,
    )
    if dup:
        raise HTTPException(status_code=409, detail="An application for this player is already in the queue")

    application_id = execute_write(
        """
        INSERT INTO trial_applications
            (branch_id, full_name, date_of_birth, phone, email, parent_name,
             parent_phone, preferred_role, experience_level, previous_academy, status)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 'PENDING')
        """,
        (
            branch_id, data["full_name"], data["date_of_birth"], data["phone"],
            data.get("email"), data.get("parent_name"), data.get("parent_phone"),
            data.get("preferred_role", "BATSMAN"),
            data.get("experience_level", "BEGINNER"), data.get("previous_academy"),
        ),
        return_lastrowid=True,
    )
    log_action(current_user.user_id if current_user else None, "TRIAL_SUBMITTED", "trial_application",
               application_id, branch_id, new={"name": data["full_name"], "phone": data["phone"]})
    return {"application_id": application_id, "message": "Trial application submitted successfully"}


def list_trials(
    current_user: CurrentUser,
    branch_id: Optional[int] = None,
    status_filter: Optional[str] = None,
) -> List[dict]:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["1=1"], []
    if effective is not None:
        conditions.append("t.branch_id = %s")
        params.append(effective)
    if status_filter:
        conditions.append("t.status = %s")
        params.append(status_filter)

    # FIFO queue: oldest application first (matches the "Trial Queue (FIFO)" screen)
    rows = execute_query(
        f"""
        SELECT t.*, b.name AS branch_name, ev.full_name AS evaluated_by_name,
               cu.full_name AS converted_player_name
        FROM trial_applications t
        JOIN branches b ON b.branch_id = t.branch_id
        LEFT JOIN users ev ON ev.user_id = t.evaluated_by
        LEFT JOIN players cp ON cp.player_id = t.converted_player_id
        LEFT JOIN users cu ON cu.user_id = cp.user_id
        WHERE {" AND ".join(conditions)}
        ORDER BY t.application_date ASC, t.application_id ASC
        """,
        tuple(params),
    ) or []
    # Position in the FIFO review queue (only PENDING applications wait in the queue)
    positions = {r["application_id"]: r["queue_position"] for r in _build_trial_queue(current_user, effective)}
    for r in rows:
        r["queue_position"] = positions.get(r["application_id"])
    return rows


def _trial_sort_key(row: dict):
    return (row["application_date"], row["application_id"])


def _build_trial_queue(current_user: CurrentUser, effective_branch: Optional[int]) -> List[dict]:
    """
    FIFO review queue of PENDING applications, built with the hand-written DSA:
      merge_sort (oldest first)  ->  TrialQueue.add_application (enqueue)  ->  to_list().
    One queue per branch scope: a manager/coach sees their own branch, the owner sees
    all branches merged (still strictly first-in-first-out by application date).
    Time O(n log n) to sort + O(n) to enqueue.
    """
    cond, params = ["t.status = 'PENDING'"], []
    if effective_branch is not None:
        cond.append("t.branch_id = %s")
        params.append(effective_branch)
    pending = execute_query(
        f"""
        SELECT t.application_id, t.branch_id, t.full_name, t.phone, t.preferred_role,
               t.experience_level, t.application_date, b.name AS branch_name
        FROM trial_applications t JOIN branches b ON b.branch_id = t.branch_id
        WHERE {" AND ".join(cond)}
        """,
        tuple(params),
    ) or []
    queue = TrialQueue()
    for app_row in merge_sort(pending, key_fn=_trial_sort_key):
        queue.add_application(app_row)
    out = []
    for pos, app_row in enumerate(queue.to_list(), start=1):
        item = dict(app_row)
        item["queue_position"] = pos
        out.append(item)
    return out


def get_trial_queue(current_user: CurrentUser, branch_id: Optional[int] = None) -> Dict[str, Any]:
    """GET /trials/queue - every PENDING application with its position (1 = reviewed next)."""
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    effective = get_effective_branch_id(current_user, branch_id)
    items = _build_trial_queue(current_user, effective)
    return {"discipline": "FIFO", "length": len(items), "next_application_id": items[0]["application_id"] if items else None,
            "items": items}


def take_next_trial(current_user: CurrentUser, branch_id: Optional[int] = None) -> Dict[str, Any]:
    """
    POST /trials/queue/next - dequeue the OLDEST pending application and mark it
    UNDER_EVALUATION for the caller. Guarded with a conditional UPDATE so two reviewers
    pressing the button at once can never take the same application.
    """
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    effective = get_effective_branch_id(current_user, branch_id)
    for _ in range(3):  # retry if another reviewer grabbed the head between read and update
        queue_items = _build_trial_queue(current_user, effective)
        if not queue_items:
            raise HTTPException(status_code=404, detail="The trial queue is empty - no pending applications")
        head = queue_items[0]
        taken = execute_write(
            """
            UPDATE trial_applications
            SET status = 'UNDER_EVALUATION', evaluated_by = %s, evaluated_at = NOW()
            WHERE application_id = %s AND status = 'PENDING'
            """,
            (current_user.user_id, head["application_id"]),
        )
        if taken:
            log_action(current_user.user_id, "TRIAL_QUEUE_NEXT", "trial_application", head["application_id"],
                       head["branch_id"], old={"status": "PENDING"}, new={"status": "UNDER_EVALUATION"})
            full = execute_query("SELECT * FROM trial_applications WHERE application_id = %s",
                                 (head["application_id"],), fetch_one=True)
            return {"message": "Next application taken for evaluation", "remaining_in_queue": len(queue_items) - 1,
                    "application": full}
    raise HTTPException(status_code=409, detail="The queue changed while taking the next application. Please try again.")


def evaluate_trial(application_id: int, data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    trial = execute_query(
        "SELECT * FROM trial_applications WHERE application_id = %s",
        (application_id,),
        fetch_one=True,
    )
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found")
    enforce_branch_access(current_user, trial["branch_id"])
    if trial["status"] == "CONVERTED":
        raise HTTPException(status_code=409, detail="This applicant was already converted to a player")

    if not execute_write(
        """
        UPDATE trial_applications
        SET status = %s, evaluation_score = %s, evaluator_notes = %s,
            evaluated_by = %s, evaluated_at = NOW()
        WHERE application_id = %s AND status <> 'CONVERTED'
        """,
        (
            data["status"], data.get("evaluation_score"),
            data.get("evaluator_notes"), current_user.user_id, application_id,
        ),
    ):
        raise HTTPException(status_code=409, detail="This applicant was already converted to a player")
    log_action(current_user.user_id, "TRIAL_EVALUATED", "trial_application", application_id, trial["branch_id"],
               old={"status": trial["status"]},
               new={"status": data["status"], "score": data.get("evaluation_score"), "notes": data.get("evaluator_notes")})
    if data["status"] != trial["status"]:
        notify_trial_result(application_id, data["status"], trial["branch_id"], trial["full_name"],
                            trial.get("email"), current_user.user_id)
    return {"application_id": application_id, "status": data["status"], "message": "Trial evaluated"}


def convert_trial_to_player(application_id: int, data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    trial = execute_query(
        "SELECT * FROM trial_applications WHERE application_id = %s",
        (application_id,),
        fetch_one=True,
    )
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found")
    enforce_branch_access(current_user, trial["branch_id"])

    if trial["status"] == "CONVERTED":
        raise HTTPException(status_code=409, detail="Trial has already been converted")
    if trial["status"] != "ACCEPTED":
        raise HTTPException(status_code=400, detail="Only accepted trials can be converted")

    player_data = {
        **data,
        "branch_id": trial["branch_id"],
        "full_name": trial["full_name"],
        "date_of_birth": trial["date_of_birth"],
        "phone": trial["phone"],
        "player_role": data.get("player_role") or trial["preferred_role"],
    }
    # CLAIM the trial first with a conditional UPDATE: of two simultaneous "convert" clicks only one gets rowcount 1,
    # so one trial can never create two players. If creating the player fails, the claim is released again.
    if not execute_write(
        "UPDATE trial_applications SET status = 'CONVERTED' WHERE application_id = %s AND status = 'ACCEPTED'",
        (application_id,),
    ):
        raise HTTPException(status_code=409, detail="Trial has already been converted")
    try:
        player = create_player(player_data, current_user)
    except BaseException:
        execute_write(
            "UPDATE trial_applications SET status = 'ACCEPTED' WHERE application_id = %s AND status = 'CONVERTED' AND converted_player_id IS NULL",
            (application_id,),
        )
        raise
    player_id = player.get("player_id") if isinstance(player, dict) else None
    execute_write(
        "UPDATE trial_applications SET converted_player_id = %s WHERE application_id = %s",
        (player_id, application_id),
    )
    log_action(current_user.user_id, "TRIAL_CONVERTED", "trial_application", application_id, trial["branch_id"],
               old={"status": "ACCEPTED"}, new={"status": "CONVERTED", "player_id": player_id})
    return {"application_id": application_id, "player": player, "message": "Trial converted to player"}


# ============================================================================
# GROUND BOOKINGS
# ============================================================================

def list_grounds(current_user: CurrentUser, branch_id: Optional[int] = None) -> List[dict]:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["g.is_active = TRUE"], []
    if effective is not None:
        conditions.append("g.branch_id = %s")
        params.append(effective)
    where = " AND ".join(conditions)
    return execute_query(
        f"""
        SELECT g.*, b.name AS branch_name
        FROM grounds g
        JOIN branches b ON b.branch_id = g.branch_id
        WHERE {where}
        ORDER BY b.name, g.name
        """,
        tuple(params),
    ) or []


def create_booking(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    ground = execute_query(
        "SELECT * FROM grounds WHERE ground_id = %s AND is_active = TRUE",
        (data["ground_id"],),
        fetch_one=True,
    )
    if not ground:
        raise HTTPException(status_code=404, detail="Ground not found")
    enforce_branch_access(current_user, ground["branch_id"])
    if not ground.get("is_bookable", True):
        raise HTTPException(status_code=400, detail="This ground is not available for booking")

    if data["start_time"] >= data["end_time"]:
        raise HTTPException(status_code=422, detail="start_time must be before end_time")
    if data["booking_date"] < today_local():
        raise HTTPException(status_code=422, detail="Booking date cannot be in the past")
    if data["booking_date"] == today_local() and data["end_time"] <= now_local_naive().time():
        raise HTTPException(status_code=422, detail="That time slot has already ended today")
    # Ground rental / maintenance blocks are an administrative decision, not a coaching one
    if current_user.role == "COACH" and (data.get("purpose") or "TRAINING") in ("RENTAL", "MAINTENANCE"):
        raise HTTPException(status_code=403, detail="Coaches can book grounds for training, matches and trials only")

    # Overlap check + insert in ONE transaction; the ground row is locked so two
    # simultaneous requests for the same slot cannot both succeed.
    with get_cursor() as cur:
        cur.execute("SELECT ground_id FROM grounds WHERE ground_id = %s FOR UPDATE", (data["ground_id"],))
        cur.execute(
            """
            SELECT booking_id FROM ground_bookings
            WHERE ground_id = %s AND booking_date = %s
              AND status IN ('PENDING', 'CONFIRMED')
              AND start_time < %s AND end_time > %s
            LIMIT 1
            """,
            (data["ground_id"], data["booking_date"], data["end_time"], data["start_time"]),
        )
        if cur.fetchone():
            raise HTTPException(status_code=409, detail="Ground is already booked for this time")
        cur.execute(
            """
            INSERT INTO ground_bookings
                (ground_id, branch_id, booking_date, start_time, end_time, purpose, booked_by, notes, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'CONFIRMED')
            """,
            (
                data["ground_id"], ground["branch_id"], data["booking_date"], data["start_time"], data["end_time"],
                data.get("purpose") or "TRAINING", current_user.user_id, data.get("notes"),
            ),
        )
        new_id = cur.lastrowid
    log_action(current_user.user_id, "BOOKING_CREATED", "ground_booking", new_id, ground["branch_id"],
               new={"ground": ground["name"], "date": data["booking_date"],
                    "from": data["start_time"], "to": data["end_time"]})
    return {"booking_id": new_id, "message": "Ground booked successfully"}


def list_bookings(
    current_user: CurrentUser,
    branch_id: Optional[int] = None,
    ground_id: Optional[int] = None,
    booking_date: Optional[date] = None,
) -> List[dict]:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["1=1"], []
    if effective is not None:
        conditions.append("g.branch_id = %s")
        params.append(effective)
    if ground_id:
        conditions.append("gb.ground_id = %s")
        params.append(ground_id)
    if booking_date:
        conditions.append("gb.booking_date = %s")
        params.append(booking_date)

    where = " AND ".join(conditions)
    return execute_query(
        f"""
        SELECT gb.*, g.name AS ground_name, b.name AS branch_name,
               u.full_name AS booked_by_name
        FROM ground_bookings gb
        JOIN grounds g ON g.ground_id = gb.ground_id
        JOIN branches b ON b.branch_id = g.branch_id
        JOIN users u ON u.user_id = gb.booked_by
        WHERE {where}
        ORDER BY gb.booking_date DESC, gb.start_time
        """,
        tuple(params),
    ) or []


def cancel_booking(booking_id: int, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "COACH"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")

    booking = execute_query(
        """
        SELECT gb.*, g.branch_id
        FROM ground_bookings gb
        JOIN grounds g ON g.ground_id = gb.ground_id
        WHERE gb.booking_id = %s
        """,
        (booking_id,),
        fetch_one=True,
    )
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    enforce_branch_access(current_user, booking["branch_id"])
    if current_user.role == "COACH" and booking["booked_by"] != current_user.user_id:
        raise HTTPException(status_code=403, detail="Coaches can only cancel bookings they made themselves")
    if current_user.role == "COACH" and booking["purpose"] in ("RENTAL", "MAINTENANCE"):
        raise HTTPException(status_code=403, detail="Only the Owner or Branch Manager can cancel rental / maintenance bookings")
    if booking["status"] == "CANCELLED":
        raise HTTPException(status_code=409, detail="Booking is already cancelled")
    if booking["status"] == "COMPLETED":
        raise HTTPException(status_code=409, detail="A completed booking cannot be cancelled")
    if _booking_has_ended(booking):
        raise HTTPException(status_code=409, detail="This booking has already ended. Mark it completed instead of cancelling.")

    if not execute_write(
        "UPDATE ground_bookings SET status = 'CANCELLED' WHERE booking_id = %s AND status IN ('PENDING', 'CONFIRMED')",
        (booking_id,),
    ):
        raise HTTPException(status_code=409, detail="Booking was changed by someone else. Reload it.")
    log_action(current_user.user_id, "BOOKING_CANCELLED", "ground_booking", booking_id, booking["branch_id"],
               old={"status": booking["status"]}, new={"status": "CANCELLED"})
    return {"booking_id": booking_id, "status": "CANCELLED", "message": "Booking cancelled - the slot is free again"}


def _booking_has_ended(booking: dict) -> bool:
    end = booking["end_time"]
    if isinstance(end, str):
        h, m, sec = (int(x) for x in end.split(":"))
        end_td = timedelta(hours=h, minutes=m, seconds=sec)
    else:
        end_td = end
    end_dt = datetime.combine(booking["booking_date"], datetime.min.time()) + end_td
    return end_dt <= now_local_naive()


def complete_booking(booking_id: int, current_user: CurrentUser) -> dict:
    """CONFIRMED -> COMPLETED once the slot has started. Owner / Branch Manager only."""
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Only the Owner or Branch Manager can complete bookings")
    booking = execute_query(
        """
        SELECT gb.*, g.branch_id AS ground_branch
        FROM ground_bookings gb JOIN grounds g ON g.ground_id = gb.ground_id
        WHERE gb.booking_id = %s
        """,
        (booking_id,), fetch_one=True,
    )
    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")
    enforce_branch_access(current_user, booking["ground_branch"])
    if booking["status"] != "CONFIRMED":
        raise HTTPException(status_code=409, detail=f"Only CONFIRMED bookings can be completed (this one is {booking['status']})")
    start = booking["start_time"]
    if isinstance(start, str):
        h, m, sec = (int(x) for x in start.split(":"))
        start = timedelta(hours=h, minutes=m, seconds=sec)
    if datetime.combine(booking["booking_date"], datetime.min.time()) + start > now_local_naive():
        raise HTTPException(status_code=409, detail="This booking has not started yet. Cancel it instead if it is no longer needed.")
    if not execute_write("UPDATE ground_bookings SET status = 'COMPLETED' WHERE booking_id = %s AND status = 'CONFIRMED'", (booking_id,)):
        raise HTTPException(status_code=409, detail="Booking was changed by someone else. Reload it.")
    log_action(current_user.user_id, "BOOKING_COMPLETED", "ground_booking", booking_id, booking["ground_branch"],
               old={"status": "CONFIRMED"}, new={"status": "COMPLETED"})
    return {"booking_id": booking_id, "status": "COMPLETED", "message": "Booking marked as completed"}


# ============================================================================
# AUDIT / ACTIVITY LOG
# ============================================================================

def list_audit_logs(
    current_user: CurrentUser,
    branch_id: Optional[int] = None,
    action: Optional[str] = None,
    entity_type: Optional[str] = None,
    limit: int = 100,
) -> List[dict]:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER", "ACCOUNTANT"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    conditions, params = ["1=1"], []
    if current_user.role == "OWNER":
        if branch_id:
            conditions.append("a.branch_id = %s")
            params.append(branch_id)
    else:
        conditions.append("a.branch_id = %s")
        params.append(current_user.branch_id if current_user.branch_id is not None else 0)
    if current_user.role == "ACCOUNTANT":
        conditions.append("a.entity_type IN ('payment', 'refund', 'equipment_order', 'player_fee', 'inventory_item', 'fee_structure')")
    if action:
        conditions.append("a.action = %s")
        params.append(action)
    if entity_type:
        conditions.append("a.entity_type = %s")
        params.append(entity_type)
    params.append(min(max(limit, 1), 500))
    rows = execute_query(
        f"""
        SELECT a.log_id, a.user_id, u.full_name AS user_name, u.role AS user_role, a.action,
               a.entity_type, a.entity_id, a.branch_id, a.old_values, a.new_values, a.created_at
        FROM audit_logs a
        LEFT JOIN users u ON u.user_id = a.user_id
        WHERE {" AND ".join(conditions)}
        ORDER BY a.created_at DESC, a.log_id DESC
        LIMIT %s
        """,
        tuple(params),
    ) or []
    return rows


# ============================================================================
# STAFF (Branch Manager / Accountant) accounts - created by Owner/Manager, need email verification
# ============================================================================

def list_staff(current_user: CurrentUser, branch_id: Optional[int] = None) -> List[dict]:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Insufficient privileges")
    effective = get_effective_branch_id(current_user, branch_id)
    conditions, params = ["u.role IN ('BRANCH_MANAGER','ACCOUNTANT')"], []
    if effective is not None:
        conditions.append("u.branch_id = %s")
        params.append(effective)
    return execute_query(
        f"""
        SELECT u.user_id, u.full_name, u.email, u.phone, u.role, u.branch_id, b.name AS branch_name,
               u.is_active, u.is_email_verified
        FROM users u LEFT JOIN branches b ON b.branch_id = u.branch_id
        WHERE {" AND ".join(conditions)} ORDER BY u.role, u.full_name
        """,
        tuple(params),
    ) or []


def create_staff(data: dict, current_user: CurrentUser) -> dict:
    if current_user.role not in ("OWNER", "BRANCH_MANAGER"):
        raise HTTPException(status_code=403, detail="Only Owner or Branch Manager can add staff")
    if current_user.role == "BRANCH_MANAGER" and data["role"] != "ACCOUNTANT":
        raise HTTPException(status_code=403, detail="Branch Managers can only add Accountants")
    enforce_branch_access(current_user, data["branch_id"])
    if execute_query("SELECT 1 FROM branches WHERE branch_id = %s", (data["branch_id"],), fetch_one=True) is None:
        raise HTTPException(status_code=404, detail="Branch not found")
    if execute_query("SELECT 1 FROM users WHERE email = %s", (data["email"].lower(),), fetch_one=True):
        raise HTTPException(status_code=409, detail="Email already registered")
    user_id = execute_write(
        """
        INSERT INTO users (email, password_hash, full_name, phone, role, branch_id, is_email_verified, is_active)
        VALUES (%s, %s, %s, %s, %s, %s, FALSE, TRUE)
        """,
        (data["email"].lower(), hash_password(data["password"]), data["full_name"].strip(),
         data.get("phone"), data["role"], data["branch_id"]),
        return_lastrowid=True,
    )
    log_action(current_user.user_id, "STAFF_CREATED", "user", user_id, data["branch_id"],
               new={"name": data["full_name"], "email": data["email"].lower(), "role": data["role"]})
    row = next((r for r in list_staff(current_user, data["branch_id"]) if r["user_id"] == user_id), {"user_id": user_id})
    row = dict(row)
    row["email_verification"] = _issue_verification(user_id, data["email"])
    return row


# ============================================================================
# EMAIL VERIFICATION OVERRIDE (Owner only)
# ============================================================================

def mark_email_verified(user_id: int, current_user: CurrentUser) -> dict:
    """
    Owner-only escape hatch for deployments without SMTP: an account created by staff can
    never receive its 6-digit code, so the Owner may confirm the address manually.
    Always audit-logged.
    """
    if current_user.role != "OWNER":
        raise HTTPException(status_code=403, detail="Only the Owner can mark an email as verified")
    row = execute_query(
        "SELECT user_id, email, role, branch_id, is_email_verified, is_active FROM users WHERE user_id = %s",
        (user_id,), fetch_one=True,
    )
    if not row:
        raise HTTPException(status_code=404, detail="User not found")
    if row["is_email_verified"]:
        return {"user_id": user_id, "email": row["email"], "is_email_verified": True,
                "message": "Email was already verified"}
    with get_cursor() as cur:
        cur.execute("UPDATE users SET is_email_verified = TRUE WHERE user_id = %s", (user_id,))
        cur.execute("UPDATE email_verification_codes SET is_used = TRUE WHERE user_id = %s AND is_used = FALSE", (user_id,))
    log_action(current_user.user_id, "EMAIL_MARKED_VERIFIED", "user", user_id, row["branch_id"],
               old={"is_email_verified": False}, new={"is_email_verified": True, "email": row["email"], "role": row["role"]})
    return {"user_id": user_id, "email": row["email"], "is_email_verified": True,
            "message": "Email marked as verified. The user can now sign in."}
