import datetime
from conftest import GULSHAN, COACH, OWNER, ACCOUNTANT

API = "/api/v1"
D = datetime.date.today() + datetime.timedelta(days=40)


def _book(client, h, start, end, day=D, ground=1, purpose="TRAINING"):
    return client.post(f"{API}/bookings", headers=h, json={
        "ground_id": ground, "booking_date": str(day), "start_time": start, "end_time": end, "purpose": purpose})


def _bid(r):
    d = r.json()
    return d.get("booking_id") or d["booking"]["booking_id"]


def test_booking_lifecycle_overlap_and_back_to_back(client, auth):
    h = auth(GULSHAN)
    day = D + datetime.timedelta(days=1)
    first = _book(client, h, "10:00", "11:00", day)
    assert first.status_code == 201, first.text
    assert _book(client, h, "10:30", "11:30", day).status_code == 409          # overlap rejected
    assert _book(client, h, "09:00", "10:30", day).status_code == 409
    assert _book(client, h, "10:00", "11:00", day).status_code == 409          # identical
    back = _book(client, h, "11:00", "12:00", day)                              # back-to-back OK
    assert back.status_code == 201, back.text
    before = _book(client, h, "09:00", "10:00", day)
    assert before.status_code == 201, before.text


def test_cancelled_booking_frees_the_slot(client, auth):
    h = auth(GULSHAN)
    day = D + datetime.timedelta(days=2)
    r = _book(client, h, "14:00", "15:00", day)
    assert r.status_code == 201, r.text
    assert _book(client, h, "14:00", "15:00", day).status_code == 409
    c = client.post(f"{API}/bookings/{_bid(r)}/cancel", headers=h)
    assert c.status_code == 200, c.text
    assert _book(client, h, "14:00", "15:00", day).status_code == 201
    # cancelling twice is refused cleanly
    assert client.post(f"{API}/bookings/{_bid(r)}/cancel", headers=h).status_code in (400, 409)


def test_booking_validation(client, auth):
    h = auth(GULSHAN)
    assert _book(client, h, "12:00", "11:00").status_code == 422                       # end before start
    assert _book(client, h, "12:00", "12:00").status_code == 422
    assert _book(client, h, "12:00", "12:10").status_code == 422                       # too short
    assert _book(client, h, "10:00", "11:00", day=datetime.date.today() - datetime.timedelta(days=1)).status_code == 422


def test_complete_booking_only_after_start_and_by_manager(client, auth):
    h = auth(GULSHAN)
    future = _book(client, h, "16:00", "17:00", D + datetime.timedelta(days=3))
    assert client.post(f"{API}/bookings/{_bid(future)}/complete", headers=h).status_code in (400, 409)
    assert client.post(f"{API}/bookings/{_bid(future)}/complete", headers=auth(COACH)).status_code == 403


def test_coach_cannot_cancel_someone_elses_booking(client, auth):
    r = _book(client, auth(GULSHAN), "18:00", "19:00", D + datetime.timedelta(days=4))
    assert client.post(f"{API}/bookings/{_bid(r)}/cancel", headers=auth(COACH)).status_code == 403


def test_coach_cannot_book_rental_or_maintenance(client, auth):
    for purpose in ("RENTAL", "MAINTENANCE"):
        assert _book(client, auth(COACH), "20:00", "21:00", D + datetime.timedelta(days=5), purpose=purpose).status_code == 403


def test_other_branch_ground_rejected(client, auth):
    grounds = client.get(f"{API}/bookings/grounds", headers=auth(OWNER)).json()
    g2 = next(g for g in grounds if g["branch_id"] == 2)["ground_id"]
    assert _book(client, auth(GULSHAN), "10:00", "11:00", D + datetime.timedelta(days=6), ground=g2).status_code in (403, 404)


def test_accountant_cannot_book(client, auth):
    assert _book(client, auth(ACCOUNTANT), "10:00", "11:00", D + datetime.timedelta(days=7)).status_code == 403


# ============================================================================ DSA over the API
def test_jersey_lookup_binary_search(client, auth):
    h = auth(GULSHAN)
    players = client.get(f"{API}/players", headers=h, params={"page_size": 100}).json()
    items = players["items"] if isinstance(players, dict) else players
    withj = next(p for p in items if p.get("jersey_number") is not None)
    r = client.get(f"{API}/players/lookup", headers=h, params={"jersey_number": withj["jersey_number"]})
    assert r.status_code == 200, r.text
    assert any(p["player_id"] == withj["player_id"] for p in r.json()["items"])
    assert "log" in r.json()["complexity"].lower()
    miss = client.get(f"{API}/players/lookup", headers=h, params={"jersey_number": 999}).json()
    assert miss["items"] == []


def test_player_search_linear(client, auth):
    h = auth(GULSHAN)
    r = client.get(f"{API}/players/search", headers=h, params={"q": "ahmed"})
    assert r.status_code == 200, r.text
    assert any("ahmed" in p["full_name"].lower() for p in r.json()["items"])
    assert client.get(f"{API}/players/search", headers=h, params={"q": "zzzzqqq"}).json()["items"] == []


def test_players_list_search_actually_filters(client, auth):
    h = auth(GULSHAN)
    everyone = client.get(f"{API}/players", headers=h, params={"page_size": 100}).json()
    everyone = everyone["items"] if isinstance(everyone, dict) else everyone
    r = client.get(f"{API}/players", headers=h, params={"search": "ahmed", "page_size": 100}).json()
    r = r["items"] if isinstance(r, dict) else r
    assert 0 < len(r) < len(everyone)
    assert all("ahmed" in (p["full_name"] + p["email"]).lower() for p in r)
    assert client.get(f"{API}/players", headers=h, params={"search": "zzzzqqq"}).json()["items"] == []


def test_trial_queue_fifo_and_take_next(client, auth, unique_email):
    h = auth(GULSHAN)
    names = ["Zaid Khan", "Yusuf Ali", "Waqar Hassan"]
    for n in names:
        r = client.post(f"{API}/trials/apply", json={
            "full_name": n, "date_of_birth": "2012-05-01", "preferred_role": "BATSMAN", "branch_id": 1,
            "guardian_phone": "03001234567", "guardian_email": unique_email("g"), "phone": "03001234567",
            "parent_name": "Ali Khan", "parent_phone": "03001234567", "parent_email": unique_email("p")})
        assert r.status_code == 201, r.text
    q = client.get(f"{API}/trials/queue", headers=h).json()
    waiting = [t["full_name"] for t in q["items"]]
    assert waiting.index("Zaid Khan") < waiting.index("Yusuf Ali") < waiting.index("Waqar Hassan")
    first = q["items"][0]
    nxt = client.post(f"{API}/trials/queue/next", headers=h)
    assert nxt.status_code == 200, nxt.text
    assert nxt.json()["application"]["application_id"] == first["application_id"]
    after = [t["application_id"] for t in client.get(f"{API}/trials/queue", headers=h).json()["items"]]
    assert first["application_id"] not in after


def test_trial_queue_next_forbidden_for_accountant(client, auth):
    assert client.post(f"{API}/trials/queue/next", headers=auth(ACCOUNTANT)).status_code == 403


def test_training_rotation_circular_queue(client, auth):
    h = auth(GULSHAN)
    sessions = client.get(f"{API}/training/sessions", headers=h).json()
    sessions = sessions if isinstance(sessions, list) else sessions.get("items", [])
    r = client.get(f"{API}/training/sessions/{sessions[0]['session_id']}/rotation", headers=h)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["rounds"] and body["rounds"][0]["stations"]
    # every listed player appears exactly once per round
    for rnd in body["rounds"]:
        ids = [p["player_id"] for st in rnd["stations"] for p in st["players"]]
        assert len(ids) == len(set(ids))
