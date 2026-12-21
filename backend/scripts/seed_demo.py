import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # allow running from backend/scripts
"""LEGACY - DO NOT RUN. Not idempotent and creates duplicate demo.* accounts.
Use seed_demo_data.py instead (additive, safe to re-run)."""
raise SystemExit("seed_demo.py is legacy. Run seed_demo_data.py instead.")


from datetime import date, timedelta
from app.core.database import init_db_pool, get_cursor
from app.core.security import hash_password
from app.core.tz import today_local

init_db_pool()

today = today_local()
password = hash_password("DemoOnly123!")

with get_cursor() as cur:
    # Age groups
    cur.execute("""
        INSERT INTO age_groups (name, min_age, max_age, description)
        VALUES ('Under 16', 13, 15, 'Demo junior group'),
               ('Under 19', 16, 18, 'Demo senior junior group')
    """)
    cur.execute("SELECT age_group_id FROM age_groups ORDER BY age_group_id DESC LIMIT 2")
    age_ids = [r["age_group_id"] for r in cur.fetchall()]
    age_ids.reverse()

    coach_ids = []
    # Two demo coach accounts and profiles
    for i, branch_id in enumerate((1, 2), start=1):
        cur.execute("""
            INSERT INTO users
            (email, password_hash, full_name, role, branch_id, is_email_verified, is_active)
            VALUES (%s, %s, %s, 'COACH', %s, 1, 1)
        """, (f"demo.coach{i}@example.com", password,
              f"Demo Coach {i}", branch_id))
        user_id = cur.lastrowid

        cur.execute("""
            INSERT INTO coaches
            (user_id, specialization, experience_years, bio, is_head_coach)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_id, "Batting" if i == 1 else "Bowling",
              5, "Demo sample coach", 1))
        coach_ids.append(cur.lastrowid)

    player_ids = []
    # Four demo player accounts and profiles
    for i in range(1, 5):
        branch_id = 1 if i <= 2 else 2
        cur.execute("""
            INSERT INTO users
            (email, password_hash, full_name, role, branch_id, is_email_verified, is_active)
            VALUES (%s, %s, %s, 'PLAYER', %s, 1, 1)
        """, (f"demo.player{i}@example.com", password,
              f"Demo Player {i}", branch_id))
        user_id = cur.lastrowid

        cur.execute("""
            INSERT INTO players
            (user_id, branch_id, date_of_birth, gender, batting_style,
             player_role, admission_date, status)
            VALUES (%s, %s, %s, 'MALE', 'RIGHT_HAND', %s, %s, 'ACTIVE')
        """, (user_id, branch_id, date(2011, 6, 15),
              "BATSMAN" if i % 2 else "ALL_ROUNDER", today))
        player_ids.append(cur.lastrowid)

    team_ids = []
    for i in range(2):
        branch_id = i + 1
        cur.execute("""
            INSERT INTO teams
            (branch_id, age_group_id, name, short_name, coach_id, max_players)
            VALUES (%s, %s, %s, %s, %s, 16)
        """, (branch_id, age_ids[i], f"Demo Team {i+1}",
              f"DT{i+1}", coach_ids[i]))
        team_ids.append(cur.lastrowid)

    for i, player_id in enumerate(player_ids):
        cur.execute("""
            INSERT INTO team_rosters
            (team_id, player_id, joined_date, jersey_number)
            VALUES (%s, %s, %s, %s)
        """, (team_ids[i // 2], player_id, today, i + 1))

    ground_ids = []
    for i, branch_id in enumerate((1, 2), start=1):
        cur.execute("""
            INSERT INTO grounds
            (branch_id, name, ground_type, surface, capacity,
             has_floodlights, is_bookable, hourly_rate, description)
            VALUES (%s, %s, 'NET_PRACTICE', 'ASTRO_TURF',
                    30, 1, 1, 1500, 'Demo practice ground')
        """, (branch_id, f"Demo Ground {i}"))
        ground_ids.append(cur.lastrowid)

    for i in range(2):
        cur.execute("""
            INSERT INTO training_sessions
            (branch_id, team_id, ground_id, coach_id, title,
             session_date, start_time, end_time, session_type,
             status, created_by)
            VALUES (%s, %s, %s, %s, %s, %s,
                    '16:00:00', '17:30:00', 'NETS',
                    'SCHEDULED', %s)
        """, (i + 1, team_ids[i], ground_ids[i], coach_ids[i],
              f"Demo Nets Session {i+1}",
              today + timedelta(days=i+1), 1))

print("SUCCESS: Demo sample data inserted.")
print("Demo login password: DemoOnly123!")
print("Demo accounts: demo.coach1@example.com, demo.coach2@example.com")
print("Demo players: demo.player1@example.com to demo.player4@example.com")

