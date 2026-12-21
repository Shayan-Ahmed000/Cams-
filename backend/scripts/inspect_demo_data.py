import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # allow running from backend/scripts
from app.core.database import init_db_pool, get_cursor

init_db_pool()

queries = {
    "BRANCHES": "SELECT branch_id, name FROM branches",
    "TEAMS": "SELECT team_id, branch_id, age_group_id, name, coach_id FROM teams",
    "PLAYERS": "SELECT player_id, user_id, branch_id, player_role FROM players",
    "ROSTERS": "SELECT team_id, player_id, jersey_number, is_captain FROM team_rosters",
    "GROUNDS": "SELECT ground_id, branch_id, name FROM grounds",
}

with get_cursor() as c:
    for title, sql in queries.items():
        c.execute(sql)
        print("\n--- " + title + " ---")
        for row in c.fetchall():
            print(row)
