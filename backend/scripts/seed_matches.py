import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # allow running from backend/scripts
from datetime import date
from app.core.database import init_db_pool, get_cursor

init_db_pool()

matches = [
    (date(2026, 11, 20), [4, 1, 0, 2, 1, 4], [1, 0, 4, 0, 1, 1]),
    (date(2026, 11, 27), [2, 1, 1, 0, 4, 1], [1, 1, 0, 2, 1, 1]),
]

with get_cursor() as c:
    for match_date, first, second in matches:
        c.execute(
            """SELECT match_id FROM matches
               WHERE branch_id=1 AND team1_id=1 AND team2_id=2
               AND match_date=%s AND format='T10'""",
            (match_date,)
        )
        if c.fetchone():
            print("Already exists:", match_date)
            continue

        c.execute(
            """INSERT INTO matches
               (branch_id, ground_id, team1_id, team2_id, match_date,
                start_time, format, overs_limit, status, toss_winner_id,
                toss_decision, winner_id, result_summary, man_of_match_id)
               VALUES (1, 1, 1, 2, %s, '10:00:00', 'T10', 1,
                       'COMPLETED', 1, 'BAT', 1, 'Won by runs', 1)""",
            (match_date,)
        )
        match_id = c.lastrowid

        for number, (bat_team, bowl_team, batter, non_striker, bowler, runs) in enumerate([
            (1, 2, 1, 2, 3, first),
            (2, 1, 3, 4, 1, second),
        ], start=1):
            total = sum(runs)
            c.execute(
                """INSERT INTO innings
                   (match_id, batting_team_id, bowling_team_id, innings_number,
                    total_runs, total_wickets, total_overs, extras, is_completed)
                   VALUES (%s,%s,%s,%s,%s,0,1.0,0,1)""",
                (match_id, bat_team, bowl_team, number, total)
            )
            innings_id = c.lastrowid

            for ball, score in enumerate(runs, start=1):
                c.execute(
                    """INSERT INTO deliveries
                       (innings_id, over_number, ball_number, bowler_id,
                        striker_id, non_striker_id, runs_off_bat, extras_type,
                        extras_runs, is_wicket, is_legal_ball, commentary)
                       VALUES (%s,1,%s,%s,%s,%s,%s,'NONE',0,0,1,%s)""",
                    (innings_id, ball, bowler, batter, non_striker,
                     score, "Demo friendly match delivery")
                )

        print("Created completed demo match:", match_id, match_date)

print("Sample match seeding finished.")

