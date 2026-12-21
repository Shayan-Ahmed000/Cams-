import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # allow running from backend/scripts
"""
CAMS - additive demo data (SAFE: never deletes, updates or truncates existing rows).

* Every section runs only once. A marker row (action = 'DEMO_SEED:<section>') is written to
  `audit_logs`, so running the script again simply skips finished sections.
* Records are created through the same service functions the API uses, so business rules,
  validation and the activity log behave exactly as in real use.
* Dates are relative to "today", so dashboards always look current.

Run from the backend folder:   python seed_demo_data.py
All demo accounts use the password:  Password@123
"""

import random
from datetime import date, timedelta

from app.core.database import init_db_pool, execute_query, execute_write
from app.schemas.auth import CurrentUser
from app.services import academy_service as ac
from app.services import finance_service as fin
from app.services import scoring_service as sc
from app.services.audit import log_action
from app.core.tz import today_local

init_db_pool()
_BASELINE_MAX_USER_ID = (execute_query("SELECT COALESCE(MAX(user_id),0) AS m FROM users", fetch_one=True) or {"m": 0})["m"]
random.seed(2026)
TODAY = today_local()
PASSWORD = "Password@123"
_phone_seq = [0]


def next_phone():
    _phone_seq[0] += 1
    return f"0345{2000000 + _phone_seq[0] * 137:07d}"


def user(email: str) -> CurrentUser:
    r = execute_query(
        "SELECT user_id, email, full_name, phone, role, branch_id FROM users WHERE email = %s",
        (email,), fetch_one=True,
    )
    if not r:
        raise SystemExit(f"Base user {email} not found - load database/sample_data.sql first")
    return CurrentUser(is_email_verified=True, **r)


def done(section: str) -> bool:
    return bool(execute_query("SELECT 1 FROM audit_logs WHERE action = %s", (f"DEMO_SEED:{section}",), fetch_one=True))


def mark(section: str):
    log_action(1, f"DEMO_SEED:{section}", "demo_seed", None, None, new={"section": section})


OWNER = user("owner@shayancricket.pk")
MGR = {1: user("manager.gulshan@shayancricket.pk"), 2: user("manager.dha@shayancricket.pk"), 3: user("manager.nnz@shayancricket.pk")}
ACCT = {1: user("accounts.gulshan@shayancricket.pk"), 2: user("accounts.dha@shayancricket.pk")}
COACH1 = user("coach.asif@shayancricket.pk")


def backdate_payment(pid: int, when):
    execute_write("UPDATE payments SET created_at = %s, paid_at = IF(paid_at IS NULL, NULL, %s) WHERE payment_id = %s", (when, when, pid))


# ---------------------------------------------------------------------------
# 1. PLAYERS (so each Gulshan team has a full XI) + PARENTS
# ---------------------------------------------------------------------------
if not done("players"):
    u13 = [("Hamza Qureshi", 2015), ("Danish Mirza", 2014), ("Shahzaib Khan", 2015), ("Rohan Ali", 2014),
           ("Talha Baig", 2016), ("Ibrahim Sheikh", 2015), ("Arham Javed", 2014), ("Usman Farooq", 2015), ("Zayd Hussain", 2016)]
    u16 = [("Bilal Anwar", 2011), ("Saad Rehman", 2012), ("Mustafa Iqbal", 2011), ("Haris Naveed", 2012),
           ("Waqas Ahmed", 2011), ("Kamran Butt", 2012), ("Daniyal Rizvi", 2013), ("Taimoor Zafar", 2012),
           ("Fahad Mehmood", 2011), ("Adeel Chaudhry", 2013)]
    roles = ["BATSMAN", "BOWLER", "ALL_ROUNDER", "WICKET_KEEPER", "BOWLER", "BATSMAN", "ALL_ROUNDER", "BOWLER", "BATSMAN", "BOWLER"]
    phone_n = 3500000
    created = {1: [], 2: []}
    for team_id, lst in ((1, u13), (2, u16)):
        for i, (name, year) in enumerate(lst):
            phone_n += 7
            email = name.lower().replace(" ", ".") + "@email.com"
            if execute_query("SELECT 1 FROM users WHERE email = %s", (email,), fetch_one=True):
                continue
            p = ac.create_player({
                "email": email, "password": PASSWORD, "full_name": name, "phone": next_phone(),
                "branch_id": 1, "date_of_birth": date(year, random.randint(1, 12), random.randint(1, 27)),
                "gender": "MALE", "batting_style": random.choice(["RIGHT_HAND", "LEFT_HAND"]),
                "bowling_style": "Right-arm medium" if roles[i % 10] in ("BOWLER", "ALL_ROUNDER") else None,
                "player_role": roles[i % 10], "admission_date": TODAY - timedelta(days=random.randint(60, 400)),
            }, MGR[1])
            ac.add_to_roster(team_id, {"player_id": p["player_id"], "jersey_number": 10 + i + (0 if team_id == 1 else 20)}, MGR[1])
            created[team_id].append(p["player_id"])
    # DHA & NNZ: a few more players so those branches are not empty
    extra = [(2, "Rizwan Tahir", 2012, 3), (2, "Moiz Siddiqui", 2011, 3), (2, "Anas Peerzada", 2012, 3), (2, "Hammad Khalid", 2011, 3),
             (3, "Sohail Akhtar", 2014, 4), (3, "Yahya Memon", 2015, 4), (3, "Noman Ghani", 2012, 5), (3, "Shehroz Lodhi", 2011, 5)]
    for i, (bid, name, year, team) in enumerate(extra):
        email = name.lower().replace(" ", ".") + "@email.com"
        if execute_query("SELECT 1 FROM users WHERE email = %s", (email,), fetch_one=True):
            continue
        p = ac.create_player({
            "email": email, "password": PASSWORD, "full_name": name, "phone": next_phone(), "branch_id": bid,
            "date_of_birth": date(year, 4 + i % 6, 5 + i), "player_role": roles[i % 10],
            "admission_date": TODAY - timedelta(days=90 + 15 * i),
        }, MGR[bid])
        ac.add_to_roster(team, {"player_id": p["player_id"], "jersey_number": 30 + i}, MGR[bid])
    # parents for some of the new players
    for i, (name, kids) in enumerate([("Imran Qureshi", ["hamza.qureshi@email.com"]), ("Farah Anwar", ["bilal.anwar@email.com", "saad.rehman@email.com"]),
                                      ("Kashif Mirza", ["danish.mirza@email.com"])]):
        ids = [r["player_id"] for r in [execute_query("SELECT p.player_id FROM players p JOIN users u ON u.user_id=p.user_id WHERE u.email=%s", (e,), fetch_one=True) for e in kids] if r]
        if ids and not execute_query("SELECT 1 FROM users WHERE email = %s", (name.lower().replace(" ", ".") + "@email.com",), fetch_one=True):
            ac.create_parent({"email": name.lower().replace(" ", ".") + "@email.com", "password": PASSWORD, "full_name": name,
                              "phone": next_phone(), "emergency_contact": "03001234567", "player_ids": ids}, MGR[1])
    mark("players")
    print("players/parents seeded")

# ---------------------------------------------------------------------------
# 2. TRAINING SESSIONS + ATTENDANCE (past and upcoming)
# ---------------------------------------------------------------------------
if not done("sessions"):
    plan = [  # (branch, team, ground, coach_id, title, type, day offset, start, end)
        (1, 1, 2, 1, "U-13 Batting Fundamentals", "BATTING", -21, "16:00", "18:00"),
        (1, 2, 3, 2, "U-16 Bowling Accuracy", "BOWLING", -18, "16:00", "18:00"),
        (1, 1, 2, 1, "U-13 Fielding Drills", "FIELDING", -14, "16:00", "18:00"),
        (1, 2, 1, 2, "U-16 Match Practice", "MATCH_PRACTICE", -11, "15:30", "18:30"),
        (1, 1, 2, 1, "U-13 Fitness & Agility", "FITNESS", -7, "07:00", "08:30"),
        (1, 2, 3, 2, "U-16 Batting vs Pace", "BATTING", -4, "16:00", "18:00"),
        (1, 1, 2, 1, "U-13 Nets Session", "NETS", -2, "16:00", "17:30"),
        (1, 2, 1, 2, "U-16 Fielding & Catching", "FIELDING", 1, "16:00", "18:00"),
        (1, 1, 2, 1, "U-13 Batting Technique", "BATTING", 3, "16:00", "18:00"),
        (1, 2, 3, 2, "U-16 Death-over Bowling", "BOWLING", 5, "16:30", "18:30"),
        (2, 3, 4, 3, "DHA U-16 Strikers Practice", "NETS", -6, "17:00", "19:00"),
        (2, 3, 4, 3, "DHA U-16 Fitness", "FITNESS", 2, "17:00", "18:30"),
        (3, 4, 6, 4, "NNZ U-13 Lions Training", "BATTING", -5, "16:00", "18:00"),
        (3, 5, 7, 4, "NNZ U-16 Eagles Training", "BOWLING", 4, "16:00", "18:00"),
    ]
    for bid, team, ground, coach, title, typ, off, st, en in plan:
        d = TODAY + timedelta(days=off)
        exists = execute_query("SELECT 1 FROM training_sessions WHERE branch_id=%s AND title=%s AND session_date=%s", (bid, title, d), fetch_one=True)
        if exists:
            continue
        s = ac.create_session({"branch_id": bid, "team_id": team, "ground_id": ground, "coach_id": coach, "title": title,
                               "session_date": d, "start_time": __import__("datetime").time(*map(int, st.split(":"))),
                               "end_time": __import__("datetime").time(*map(int, en.split(":"))), "session_type": typ,
                               "max_participants": 20, "notes": "Bring your own water bottle and kit."}, MGR[bid])
        if off < 0:
            roster = execute_query("SELECT player_id FROM team_rosters WHERE team_id=%s AND left_date IS NULL", (team,)) or []
            recs = [{"player_id": r["player_id"], "status": random.choices(["PRESENT", "ABSENT", "LATE", "LEAVE"], [78, 8, 9, 5])[0]} for r in roster]
            if recs:
                ac.mark_attendance(s["session_id"], recs, MGR[bid] if bid != 1 else COACH1)
                if off == -7:  # one correction to show attendance history
                    recs[0] = {"player_id": recs[0]["player_id"], "status": "LATE" if recs[0]["status"] != "LATE" else "PRESENT", "notes": "Arrived after warm-up - corrected by coach"}
                    ac.mark_attendance(s["session_id"], [recs[0]], COACH1)
            ac.update_session(s["session_id"], {"status": "COMPLETED"}, MGR[bid])
    mark("sessions")
    print("sessions/attendance seeded")

# ---------------------------------------------------------------------------
# 3. GROUND BOOKINGS
# ---------------------------------------------------------------------------
if not done("bookings"):
    from datetime import time
    items = [(1, 1, 2, time(9), time(12), "MATCH", "Junior Cup fixture"), (1, 2, 4, time(17), time(19), "RENTAL", "Corporate nets - Karachi Bankers XI"),
             (1, 3, 6, time(16), time(18), "TRAINING", "U-16 extra net session"), (1, 1, 9, time(8), time(10), "TRIAL", "Open trials day"),
             (2, 4, 3, time(18), time(21), "RENTAL", "Weekend floodlit match - hire"), (3, 6, 5, time(16), time(18), "TRAINING", "Eagles pre-season camp")]
    last = None
    for bid, ground, off, st, en, purpose, notes in items:
        try:
            last = ac.create_booking({"ground_id": ground, "booking_date": TODAY + timedelta(days=off), "start_time": st, "end_time": en,
                                      "purpose": purpose, "notes": notes}, MGR[bid])
        except Exception as e:  # already booked on re-run etc.
            print("booking skipped:", getattr(e, "detail", e))
    if last:
        ac.cancel_booking(last["booking_id"], MGR[3])  # shows a cancelled booking in history
    mark("bookings")
    print("bookings seeded")

# ---------------------------------------------------------------------------
# 4. TRIAL APPLICATIONS
# ---------------------------------------------------------------------------
if not done("trials"):
    apps = [(1, "Ayaan Farooqui", 2013, "03351112233", "BATSMAN", "INTERMEDIATE", None), (1, "Zohaib Lakhani", 2014, "03352223344", "BOWLER", "BEGINNER", "Local street cricket"),
            (2, "Mikael Fernandes", 2012, "03353334455", "ALL_ROUNDER", "ADVANCED", "St Patrick's School XI"), (3, "Owais Qazi", 2015, "03354445566", "WICKET_KEEPER", "BEGINNER", None),
            (1, "Haseeb Soomro", 2011, "03355556677", "BATSMAN", "ADVANCED", "Karachi U-16 district side")]
    ids = []
    for bid, name, year, phone, role, lvl, prev in apps:
        r = ac.submit_trial({"branch_id": bid, "full_name": name, "date_of_birth": date(year, 6, 15), "phone": phone, "email": None,
                             "parent_name": "Parent of " + name.split()[0], "parent_phone": "03001112233", "preferred_role": role,
                             "experience_level": lvl, "previous_academy": prev})
        ids.append(r["application_id"])
    ac.evaluate_trial(ids[0], {"status": "ACCEPTED", "evaluation_score": 82.5, "evaluator_notes": "Good balance and timing. Recommend U-13 Warriors."}, COACH1)
    ac.evaluate_trial(ids[2], {"status": "UNDER_EVALUATION", "evaluation_score": None, "evaluator_notes": "Second session booked."}, MGR[2])
    ac.evaluate_trial(ids[4], {"status": "WAITLISTED", "evaluation_score": 74.0, "evaluator_notes": "Strong, but U-16 squad is full this month."}, COACH1)
    ac.evaluate_trial(ids[1], {"status": "REJECTED", "evaluation_score": 41.0, "evaluator_notes": "Needs basic technique work; reapply in 3 months."}, COACH1)
    mark("trials")
    print("trials seeded")

# ---------------------------------------------------------------------------
# 5. FEES, PAYMENTS, RECEIPTS, REFUNDS
# ---------------------------------------------------------------------------
if not done("finance"):
    fee_for = {1: {1: 1, 2: 2}, 2: {3: 4}, 3: {4: 6, 5: 7}}  # branch -> team -> fee_structure
    players = execute_query(
        """SELECT p.player_id, p.branch_id, tr.team_id FROM players p
           JOIN team_rosters tr ON tr.player_id = p.player_id AND tr.left_date IS NULL
           WHERE p.status = 'ACTIVE' ORDER BY p.player_id"""
    ) or []
    this_month = TODAY.replace(day=1)
    last_month = (this_month - timedelta(days=1)).replace(day=1)
    pay_i = 0
    for pl in players:
        fs = fee_for.get(pl["branch_id"], {}).get(pl["team_id"])
        if not fs:
            continue
        mgr = MGR[pl["branch_id"]]
        acct = ACCT.get(pl["branch_id"], mgr)
        for due, tag in ((last_month + timedelta(days=9), "last"), (this_month + timedelta(days=9), "this")):
            try:
                fee = fin.assign_player_fee({"player_id": pl["player_id"], "fee_structure_id": fs, "due_date": due}, mgr)
            except Exception:
                continue
            pay_i += 1
            roll = pay_i % 7
            amt = fee["balance"]
            if tag == "last" and roll in (0, 1, 2, 3, 4):      # most last-month fees paid in full
                method = ["CASH", "EASYPAISA", "JAZZCASH", "CASH", "EASYPAISA"][roll]
                when = last_month + timedelta(days=3 + roll * 4)
            elif tag == "last" and roll == 5:                   # partial payment -> PARTIAL / OVERDUE
                amt, method, when = amt / 2, "CASH", last_month + timedelta(days=20)
            elif tag == "this" and roll in (1, 2, 4):           # some this month
                method = ["CASH", "EASYPAISA", "JAZZCASH"][roll % 3]
                when = this_month + timedelta(days=min(roll, TODAY.day - 1))
            else:
                continue
            if method == "CASH":
                p = fin.initiate_cash_payment({"player_id": pl["player_id"], "player_fee_id": fee["player_fee_id"], "amount": amt, "notes": "Paid at academy desk"}, acct)
                p = fin.confirm_cash_payment(p["payment_id"], {"notes": "Cash received at front desk"}, acct)
                backdate_payment(p["payment_id"], when)
            else:
                r = fin.initiate_online_payment({"player_id": pl["player_id"], "player_fee_id": fee["player_fee_id"], "amount": amt,
                                                 "payment_method": method, "customer_mobile": "03001234567"}, acct)
                pid = r["payment"]["payment_id"]
                if isinstance(r,dict) and isinstance(r.get("payment"),dict):
                    fin.process_sandbox_callback({"transaction_ref": r["payment"].get("transaction_ref"), "provider_ref": f"{method[:2]}-{random.randint(10**8, 10**9)}", "status": "SUCCESS", "amount": amt})
    mark("finance")
    print("fees/payments seeded")

if not done("finance_tail"):
    # a pending cash payment (waiting for accountant) and a failed online attempt
    pf = execute_query("SELECT player_fee_id, player_id FROM player_fees WHERE status IN ('PENDING','PARTIAL') AND due_date >= %s AND player_id IN (SELECT player_id FROM players WHERE branch_id = 1) ORDER BY player_fee_id LIMIT 2", (TODAY.replace(day=1),)) or []
    if pf:
        fin.initiate_cash_payment({"player_id": pf[0]["player_id"], "player_fee_id": pf[0]["player_fee_id"], "amount": 2000, "notes": "Part payment handed to coach"}, COACH1)
    if len(pf) > 1:
        r = fin.initiate_online_payment({"player_id": pf[1]["player_id"], "player_fee_id": pf[1]["player_fee_id"], "amount": 1500,
                                         "payment_method": "JAZZCASH", "customer_mobile": "03001234567"}, ACCT[1])
        if isinstance(r,dict) and isinstance(r.get("payment"),dict):
            fin.process_sandbox_callback({"transaction_ref": r["payment"].get("transaction_ref"), "provider_ref": "JC-FAILED-DEMO", "status": "FAILED", "amount": 1500})
    # refunds: one processed (partial), one requested (pending approval), one rejected
    paid = execute_query("SELECT payment_id, amount, player_id FROM payments p WHERE payment_status = 'PAID' AND payment_method <> 'COD' AND player_fee_id IS NOT NULL AND player_id IN (SELECT player_id FROM players WHERE branch_id = 1) ORDER BY payment_id DESC LIMIT 3") or []
    if len(paid) >= 3:
        rf = fin.request_refund({"payment_id": paid[0]["payment_id"], "amount": 1000, "reason": "Duplicate payment received - excess returned"}, ACCT[1])
        if isinstance(rf,dict) and rf.get("refund_id"):
            fin.process_refund(rf["refund_id"], {"action": "APPROVE"}, OWNER)
        fin.request_refund({"payment_id": paid[1]["payment_id"], "amount": 1500, "reason": "Player on leave for two weeks - partial refund requested"}, ACCT[1])
        rf3 = fin.request_refund({"payment_id": paid[2]["payment_id"], "amount": 500, "reason": "Parent asked for refund after training missed"}, ACCT[1])
        if isinstance(rf3,dict) and rf3.get("refund_id"):
            fin.process_refund(rf3["refund_id"], {"action": "REJECT"}, OWNER)
    mark("finance_tail")
    print("pending/failed payments and refunds seeded")

# ---------------------------------------------------------------------------
# 6. INVENTORY + ORDERS
# ---------------------------------------------------------------------------
if not done("inventory"):
    for bid, name, cat, sku, price, qty, reorder in [
        (1, "Youth Batting Pads", "PADS", "GUL-PAD-Y", 4500, 3, 5), (1, "Club Helmet - Junior", "HELMET", "GUL-HEL-J", 6500, 10, 4),
        (1, "Academy Jersey (Official)", "APPAREL", "GUL-JER-01", 2200, 40, 10), (1, "Leather Ball (White) - Pack of 6", "BALL", "GUL-BAL-W6", 9000, 7, 3),
        (2, "Thigh Guard Set", "KIT", "DHA-THG-01", 2800, 14, 4), (3, "Academy Jersey (Official)", "APPAREL", "NNZ-JER-01", 2200, 25, 8)]:
        try:
            fin.create_inventory_item({"branch_id": bid, "name": name, "category": cat, "sku": sku, "unit_price": price, "stock_quantity": qty, "reorder_level": reorder}, MGR[bid] if bid in MGR else OWNER)
        except Exception as e:
            print("inventory skipped:", getattr(e, "detail", e))
    p1 = execute_query("SELECT player_id FROM players WHERE branch_id=1 ORDER BY player_id LIMIT 4") or []
    if len(p1) >= 4:
        o1 = fin.create_equipment_order({"player_id": p1[0]["player_id"], "branch_id": 1, "payment_method": "COD", "items": [{"item_id": 1, "quantity": 1}, {"item_id": 3, "quantity": 1}], "notes": "Deliver at Saturday training"}, MGR[1])
        fin.collect_cod_payment(o1["order_id"], {"notes": "Collected on delivery"}, ACCT[1])
        o2 = fin.create_equipment_order({"player_id": p1[1]["player_id"], "branch_id": 1, "payment_method": "COD", "items": [{"item_id": 2, "quantity": 3}], "notes": "Match balls for team"}, MGR[1])
        fin.update_order_status(o2["order_id"], {"order_status": "CONFIRMED"}, ACCT[1])
        o3 = fin.create_equipment_order({"player_id": p1[2]["player_id"], "branch_id": 1, "payment_method": "COD", "items": [{"item_id": 3, "quantity": 2}]}, MGR[1])
        fin.update_order_status(o3["order_id"], {"order_status": "CONFIRMED"}, ACCT[1])
        fin.update_order_status(o3["order_id"], {"order_status": "SHIPPED"}, ACCT[1])
        fin.create_equipment_order({"player_id": p1[3]["player_id"], "branch_id": 1, "payment_method": "COD", "items": [{"item_id": 1, "quantity": 1}]}, MGR[1])
    mark("inventory")
    print("inventory/orders seeded")

# ---------------------------------------------------------------------------
# 7. TOURNAMENT + MATCHES (real ball-by-ball through the scoring service)
# ---------------------------------------------------------------------------
def play_innings(match_id, bat_team, bowl_team, target=None, max_balls=None, who=OWNER):
    bats = [r["player_id"] for r in execute_query(
        "SELECT player_id FROM team_rosters WHERE team_id=%s AND left_date IS NULL ORDER BY jersey_number", (bat_team,))]
    bowls = [r["player_id"] for r in execute_query(
        "SELECT player_id FROM team_rosters WHERE team_id=%s AND left_date IS NULL ORDER BY jersey_number", (bowl_team,))]
    bowlers = bowls[-5:]
    striker, non, nxt = bats[0], bats[1], 2
    runs_tot, balls, over = 0, 0, 0
    skill = random.uniform(0.9, 1.1)
    while True:
        bowler = bowlers[over % len(bowlers)]
        r = random.choices([0, 1, 2, 3, 4, 6], [30 / skill, 32, 10, 2, 13 * skill, 5 * skill])[0]
        extra, ex_runs, wicket = "NONE", 0, False
        roll = random.random()
        if roll < 0.05:
            extra, ex_runs, r = "WIDE", 1, 0
        elif roll < 0.07:
            extra, ex_runs = "NO_BALL", 1
        elif roll < 0.09:
            extra, ex_runs, r = "LEG_BYE", 1, 0
        elif roll < 0.09 + 0.055 / skill and extra == "NONE":
            wicket, r = True, 0
        payload = {"bowler_id": bowler, "striker_id": striker, "non_striker_id": non, "runs_off_bat": r,
                   "extras_type": extra, "extras_runs": ex_runs, "is_wicket": wicket}
        if wicket:
            payload["wicket_type"] = random.choice(["BOWLED", "CAUGHT", "LBW", "CAUGHT", "STUMPED"])
            payload["fielder_id"] = random.choice(bowls) if payload["wicket_type"] in ("CAUGHT", "STUMPED") else None
        sc.record_delivery(match_id, payload, who)
        legal = extra not in ("WIDE", "NO_BALL")
        runs_tot += r + ex_runs
        if legal:
            balls += 1
        if wicket:
            if nxt >= len(bats):
                break
            striker, nxt = bats[nxt], nxt + 1
        elif (r + ex_runs) % 2 == 1 and extra not in ("WIDE", "NO_BALL"):
            striker, non = non, striker
        elif extra == "WIDE" and ex_runs % 2 == 0:
            striker, non = non, striker
        if legal and balls % 6 == 0:
            striker, non = non, striker
            over += 1
        st = execute_query("SELECT status FROM matches WHERE match_id=%s", (match_id,), fetch_one=True)["status"]
        inn = execute_query("SELECT innings_number, is_completed FROM innings WHERE match_id=%s ORDER BY innings_number DESC LIMIT 1", (match_id,), fetch_one=True)
        if st == "COMPLETED" or (inn and inn["is_completed"] and inn["innings_number"] == 1) or (inn and inn["innings_number"] == 2 and st != "INNINGS2"):
            break
        if max_balls and balls >= max_balls:
            break
        if st == "INNINGS2" and not target_started(match_id, bat_team):
            break
    return runs_tot


def target_started(match_id, bat_team):
    r = execute_query("SELECT is_completed FROM innings WHERE match_id=%s AND batting_team_id=%s ORDER BY innings_number DESC LIMIT 1", (match_id, bat_team), fetch_one=True)
    return bool(r) and not r["is_completed"]


if not done("matches"):
    t = sc.create_tournament({"name": "Gulshan Junior Cup 2026", "format": "T10", "tournament_type": "LEAGUE",
                              "start_date": TODAY - timedelta(days=30), "end_date": TODAY + timedelta(days=20), "branch_id": 1,
                              "description": "Inter-team league for Gulshan branch (U-13 Warriors vs U-16 Titans)."}, OWNER)
    tid = t["tournament_id"]
    execute_write("UPDATE tournaments SET status='ONGOING' WHERE tournament_id=%s", (tid,))
    for off, t1, t2, toss_w, dec in [(-24, 1, 2, 1, "BAT"), (-10, 2, 1, 1, "BOWL")]:
        m = sc.create_match({"branch_id": 1, "team1_id": t1, "team2_id": t2, "match_date": TODAY + timedelta(days=off),
                             "start_time": __import__("datetime").time(10, 0), "format": "T10", "ground_id": 1, "tournament_id": tid}, MGR[1])
        sc.perform_toss(m["match_id"], {"toss_winner_id": toss_w, "toss_decision": dec}, MGR[1])
        guard = 0
        while sc.get_match(m["match_id"], OWNER)["status"] in ("INNINGS1", "INNINGS2") and guard < 2:
            inn = sc._current_innings(m["match_id"])
            play_innings(m["match_id"], inn["batting_team_id"], inn["bowling_team_id"])
            guard += 1
        print("completed match", m["match_id"], sc.get_match(m["match_id"], OWNER)["result_summary"])
    # a live match, a few overs in, so the scoring screen has something to continue
    live = sc.create_match({"branch_id": 1, "team1_id": 1, "team2_id": 2, "match_date": TODAY, "start_time": __import__("datetime").time(16, 0),
                            "format": "T10", "ground_id": 1, "tournament_id": tid}, MGR[1])
    sc.perform_toss(live["match_id"], {"toss_winner_id": 2, "toss_decision": "BAT"}, MGR[1])
    inn = sc._current_innings(live["match_id"])
    play_innings(live["match_id"], inn["batting_team_id"], inn["bowling_team_id"], max_balls=17)
    # an upcoming fixture
    sc.create_match({"branch_id": 1, "team1_id": 2, "team2_id": 1, "match_date": TODAY + timedelta(days=6), "start_time": __import__("datetime").time(10, 0),
                     "format": "T10", "ground_id": 1, "tournament_id": tid}, MGR[1])
    mark("matches")
    print("tournament/matches seeded")

# Demo accounts created by this seed are pre-verified so they can log in at the demo.
# (Accounts created later through the app must verify their email with the OTP.)
from app.core.database import execute_write as _ew
_ew("UPDATE users SET is_email_verified = TRUE WHERE is_email_verified = FALSE AND user_id > %s", (_BASELINE_MAX_USER_ID,))
print("Demo data complete.")
