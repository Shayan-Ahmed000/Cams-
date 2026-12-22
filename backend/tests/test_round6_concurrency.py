"""Round 6: race-condition tests (real threads against the real MySQL test database)."""
import concurrent.futures as cf
import datetime
import uuid

import pytest

from conftest import GULSHAN, ACCOUNTANT
from test_finance import _assign

API = "/api/v1"
TODAY = datetime.date.today() + datetime.timedelta(days=1)


def _db():
    from app.core import database
    return database


def _parallel(fn, n):
    with cf.ThreadPoolExecutor(n) as ex:
        return list(ex.map(lambda i: fn(i), range(n)))


# ---------------------------------------------------------------- DB layer
def test_rowcount_counts_matched_rows_so_identical_updates_are_not_lost_races():
    db = _db()
    uid = db.execute_query("SELECT user_id FROM users LIMIT 1", fetch_one=True)["user_id"]
    assert db.execute_write("UPDATE users SET full_name = full_name WHERE user_id = %s", (uid,)) == 1


# ---------------------------------------------------------------- refunds
def _paid_cash_payment(client, hm, ha, amount=1000):
    fee = _assign(client, hm, player_id=1, amount=amount)
    pid = client.post(f"{API}/finance/payments/cash", headers=ha,
                      json={"player_id": 1, "player_fee_id": fee, "amount": amount}).json()["payment_id"]
    assert client.post(f"{API}/finance/payments/{pid}/confirm-cash", headers=hm, json={}).status_code == 200
    return fee, pid


def test_parallel_refund_requests_can_never_exceed_the_payment(client, auth):
    hm, ha = auth(GULSHAN), auth(ACCOUNTANT)
    _, pid = _paid_cash_payment(client, hm, ha, 1000)
    codes = _parallel(lambda i: client.post(f"{API}/finance/refunds", headers=ha,
                                            json={"payment_id": pid, "amount": 400, "reason": f"race {i}"}).status_code, 8)
    assert codes.count(201) == 2 and all(c in (201, 422) for c in codes), codes
    total = _db().execute_query("SELECT COALESCE(SUM(amount),0) AS t FROM refunds WHERE payment_id=%s", (pid,), fetch_one=True)["t"]
    assert total == 800


def test_approving_refunds_in_parallel_cannot_refund_more_than_paid(client, auth):
    """Legacy / manually inserted REQUESTED rows that together exceed the payment: only one may be PROCESSED."""
    hm, ha = auth(GULSHAN), auth(ACCOUNTANT)
    fee, pid = _paid_cash_payment(client, hm, ha, 1000)
    ids = [_db().execute_write("INSERT INTO refunds (payment_id, amount, reason, status, requested_by) VALUES (%s, 700, 'x', 'REQUESTED', 1)",
                               (pid,), return_lastrowid=True) for _ in range(2)]
    codes = _parallel(lambda i: client.post(f"{API}/finance/refunds/{ids[i % 2]}/action", headers=hm, json={"action": "APPROVE"}).status_code, 2)
    assert sorted(codes) == [200, 409], codes
    paid = _db().execute_query("SELECT amount_paid FROM player_fees WHERE player_fee_id=%s", (fee,), fetch_one=True)["amount_paid"]
    assert paid == 300                                                    # 1000 - one 700 refund, not -400 -> clamped 0


def test_same_refund_approved_twice_only_applies_once(client, auth):
    hm, ha = auth(GULSHAN), auth(ACCOUNTANT)
    fee, pid = _paid_cash_payment(client, hm, ha, 1000)
    assert client.post(f"{API}/finance/refunds", headers=ha, json={"payment_id": pid, "amount": 300, "reason": "duplicate approval test"}).status_code == 201
    rid = _db().execute_query("SELECT MAX(refund_id) AS m FROM refunds WHERE payment_id=%s", (pid,), fetch_one=True)["m"]
    codes = _parallel(lambda i: client.post(f"{API}/finance/refunds/{rid}/action", headers=hm, json={"action": "APPROVE"}).status_code, 5)
    assert codes.count(200) == 1 and all(c in (200, 400, 409) for c in codes), codes
    assert _db().execute_query("SELECT amount_paid FROM player_fees WHERE player_fee_id=%s", (fee,), fetch_one=True)["amount_paid"] == 700


# ---------------------------------------------------------------- equipment orders
def _new_item(client, h, stock):
    r = client.post(f"{API}/finance/inventory", headers=h, json={
        "branch_id": 1, "name": "Race Bat " + uuid.uuid4().hex[:4], "category": "BAT", "unit_price": 500, "stock_quantity": stock})
    assert r.status_code == 201, r.text
    return r.json()["item_id"]


@pytest.fixture()
def item(client, auth):
    return _new_item(client, auth(GULSHAN), 5)


def _order(client, h, item_id, qty=3):
    r = client.post(f"{API}/finance/orders", headers=h, json={"player_id": 1, "branch_id": 1, "payment_method": "COD",
                                                              "items": [{"item_id": item_id, "quantity": qty}]})
    assert r.status_code == 201, r.text
    return r.json()["order_id"]


def test_parallel_cod_collection_collects_and_deducts_stock_once(client, auth, item):
    h = auth(GULSHAN)
    oid = _order(client, h, item, 3)
    codes = _parallel(lambda i: client.post(f"{API}/finance/orders/{oid}/collect-cod", headers=h, json={}).status_code, 5)
    assert codes.count(200) == 1, codes
    assert _db().execute_query("SELECT stock_quantity FROM inventory_items WHERE item_id=%s", (item,), fetch_one=True)["stock_quantity"] == 2
    assert _db().execute_query("SELECT COUNT(*) AS c FROM payments WHERE payment_id IN (SELECT payment_id FROM equipment_orders WHERE order_id=%s)", (oid,), fetch_one=True)["c"] == 1


def test_stock_never_goes_negative_when_two_orders_compete_for_the_last_units(client, auth, item):
    h = auth(GULSHAN)
    a, b = _order(client, h, item, 3), _order(client, h, item, 3)          # 5 in stock: only one can be delivered
    codes = _parallel(lambda i: client.post(f"{API}/finance/orders/{(a, b)[i]}/collect-cod", headers=h, json={}).status_code, 2)
    assert sorted(codes) == [200, 409], codes
    assert _db().execute_query("SELECT stock_quantity FROM inventory_items WHERE item_id=%s", (item,), fetch_one=True)["stock_quantity"] == 2


def test_cancel_vs_cod_collect_never_ends_as_paid_and_cancelled(client, auth):
    h = auth(GULSHAN)
    item = _new_item(client, h, 50)
    for _ in range(6):
        oid = _order(client, h, item, 0 + 1)
        _parallel(lambda i: (client.post(f"{API}/finance/orders/{oid}/collect-cod", headers=h, json={}) if i == 0
                             else client.patch(f"{API}/finance/orders/{oid}/status", headers=h, json={"order_status": "CANCELLED"})).status_code, 2)
        row = _db().execute_query("SELECT order_status, payment_status FROM equipment_orders WHERE order_id=%s", (oid,), fetch_one=True)
        assert (row["order_status"], row["payment_status"]) in (("DELIVERED", "PAID"), ("CANCELLED", "PENDING")), row


# ---------------------------------------------------------------- trials
def _accepted_trial(client, h, unique_email):
    r = client.post(f"{API}/trials/apply", json={
        "full_name": "Race Runner", "date_of_birth": "2012-05-01", "preferred_role": "BATSMAN", "branch_id": 1,
        "guardian_phone": "03001234567", "guardian_email": unique_email("g"), "phone": "03001234567",
        "parent_name": "Ali Khan", "parent_phone": "03001234567", "parent_email": unique_email("p")})
    assert r.status_code == 201, r.text
    tid = r.json().get("application_id") or r.json()["application"]["application_id"]
    assert client.patch(f"{API}/trials/{tid}/evaluate", headers=h, json={"status": "ACCEPTED", "evaluation_score": 80}).status_code == 200
    return tid


def test_parallel_trial_conversion_creates_exactly_one_player(client, auth, unique_email):
    h = auth(GULSHAN)
    tid = _accepted_trial(client, h, unique_email)
    email = unique_email("conv")
    codes = _parallel(lambda i: client.post(f"{API}/trials/{tid}/convert", headers=h,
                                            json={"email": email, "password": "Abcdef12"}).status_code, 5)
    assert sum(c in (200, 201) for c in codes) == 1 and all(c < 500 for c in codes), codes
    assert _db().execute_query("SELECT COUNT(*) AS c FROM users WHERE email=%s", (email,), fetch_one=True)["c"] == 1
    row = _db().execute_query("SELECT status, converted_player_id FROM trial_applications WHERE application_id=%s", (tid,), fetch_one=True)
    assert row["status"] == "CONVERTED" and row["converted_player_id"]


def test_failed_conversion_releases_the_claim(client, auth, unique_email):
    h = auth(GULSHAN)
    tid = _accepted_trial(client, h, unique_email)
    bad = client.post(f"{API}/trials/{tid}/convert", headers=h, json={"email": "owner@shayancricket.pk", "password": "Abcdef12"})
    assert bad.status_code in (400, 409, 422)                            # e-mail already used
    assert _db().execute_query("SELECT status FROM trial_applications WHERE application_id=%s", (tid,), fetch_one=True)["status"] == "ACCEPTED"
    ok = client.post(f"{API}/trials/{tid}/convert", headers=h, json={"email": unique_email("ok"), "password": "Abcdef12"})
    assert ok.status_code in (200, 201), ok.text


def test_converted_trial_cannot_be_re_evaluated(client, auth, unique_email):
    h = auth(GULSHAN)
    tid = _accepted_trial(client, h, unique_email)
    assert client.post(f"{API}/trials/{tid}/convert", headers=h, json={"email": unique_email("c"), "password": "Abcdef12"}).status_code in (200, 201)
    assert client.patch(f"{API}/trials/{tid}/evaluate", headers=h, json={"status": "REJECTED"}).status_code == 409


# ---------------------------------------------------------------- team roster
def test_parallel_roster_adds_cannot_duplicate_a_player_or_a_jersey(client, auth):
    h = auth(GULSHAN)
    t = client.post(f"{API}/teams", headers=h, json={"branch_id": 1, "age_group_id": 1, "name": "Race XI " + uuid.uuid4().hex[:4], "max_players": 11})
    assert t.status_code == 201, t.text
    tid = t.json().get("team_id") or t.json()["team"]["team_id"]
    players = client.get(f"{API}/players", headers=h, params={"page_size": 100}).json()
    players = [p["player_id"] for p in (players["items"] if isinstance(players, dict) else players) if p["branch_id"] == 1 and p["status"] == "ACTIVE"]
    assert len(players) >= 3
    same = _parallel(lambda i: client.post(f"{API}/teams/{tid}/roster", headers=h, json={"player_id": players[0], "jersey_number": 7}).status_code, 6)
    assert same.count(200) + same.count(201) == 1, same
    jersey = _parallel(lambda i: client.post(f"{API}/teams/{tid}/roster", headers=h, json={"player_id": players[1 + i % 2], "jersey_number": 9}).status_code, 4)
    assert sum(c in (200, 201) for c in jersey) == 1, jersey
    n = _db().execute_query("SELECT COUNT(*) AS c FROM team_rosters WHERE team_id=%s AND left_date IS NULL", (tid,), fetch_one=True)["c"]
    assert n == 2


# ---------------------------------------------------------------- live scoring
@pytest.fixture()
def live(client, auth):
    h = auth(GULSHAN)
    r = client.post(f"{API}/matches", headers=h, json={"branch_id": 1, "team1_id": 1, "team2_id": 2, "format": "T20", "match_date": str(TODAY)})
    assert r.status_code == 201, r.text
    mid = r.json().get("match_id") or r.json()["match"]["match_id"]
    assert client.post(f"{API}/matches/{mid}/toss", headers=h, json={"toss_winner_id": 1, "toss_decision": "BAT"}).status_code == 200
    rost = lambda t: [p["player_id"] for p in (lambda x: x if isinstance(x, list) else x.get("players", x.get("items", [])))(client.get(f"{API}/teams/{t}/roster", headers=h).json())]
    bat, bowl = rost(1), rost(2)
    return {"id": mid, "h": h, "bat": bat[:2], "bowl": bowl[0]}


def _ball(client, m, runs=1):
    return client.post(f"{API}/matches/{m['id']}/deliveries", headers=m["h"], json={
        "bowler_id": m["bowl"], "striker_id": m["bat"][0], "non_striker_id": m["bat"][1], "runs_off_bat": runs})


def test_parallel_deliveries_get_unique_ball_numbers_and_correct_totals(client, live):
    codes = _parallel(lambda i: _ball(client, live, 1).status_code, 6)
    assert all(c == 201 for c in codes), codes
    rows = _db().execute_query("SELECT d.over_number, d.ball_number FROM deliveries d JOIN innings i ON i.innings_id=d.innings_id WHERE i.match_id=%s", (live["id"],))
    assert len({(r["over_number"], r["ball_number"]) for r in rows}) == 6               # no duplicated ball
    inn = _db().execute_query("SELECT total_runs, total_overs FROM innings WHERE match_id=%s", (live["id"],), fetch_one=True)
    assert inn["total_runs"] == 6 and float(inn["total_overs"]) == 1.0                  # no lost update


def test_undo_uses_the_database_not_a_stale_process_local_stack(client, live):
    from app.services import scoring_service as ss
    for r in (1, 2, 4):
        assert _ball(client, live, r).status_code == 201
    # simulate ANOTHER worker having a stale / foreign entry on top of this process's stack
    ss._get_stack(live["id"]).push_delivery({"delivery_id": 999999999, "innings_id": 1})
    u = client.post(f"{API}/matches/{live['id']}/undo", headers=live["h"])
    assert u.status_code == 200, u.text
    assert u.json()["restored_score"]["runs"] == 3                                      # the 4 was removed, not something else
    ss._undo_stacks.pop(live["id"], None)                                               # "restart": empty stack
    assert client.post(f"{API}/matches/{live['id']}/undo", headers=live["h"]).json()["restored_score"]["runs"] == 1


def test_parallel_undos_remove_exactly_one_ball_each(client, live):
    for _ in range(2):
        assert _ball(client, live, 1).status_code == 201
    codes = _parallel(lambda i: client.post(f"{API}/matches/{live['id']}/undo", headers=live["h"]).status_code, 4)
    assert codes.count(200) == 2 and codes.count(400) == 2, codes
    assert _db().execute_query("SELECT total_runs FROM innings WHERE match_id=%s", (live["id"],), fetch_one=True)["total_runs"] == 0
