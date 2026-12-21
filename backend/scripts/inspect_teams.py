import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # allow running from backend/scripts
from app.core.database import init_db_pool, get_cursor

init_db_pool()

with get_cursor() as c:
    for t in ["teams", "team_rosters", "players", "grounds"]:
        c.execute("SHOW CREATE TABLE " + t)
        print("\n--- " + t + " ---")
        print(c.fetchone()["Create Table"])
