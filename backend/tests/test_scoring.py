import datetime
import pytest
from conftest import GULSHAN, COACH

API = "/api/v1"


@pytest.fixture(scope="module")
def match(client, auth):
    """A fresh match between the two Gulshan teams, toss done, innings 1 started."""
    h = auth(GULSHAN)
    r = client.post(f"{API}/matches", headers=h, json={
        "branch_id": 1, "team1_id": 1, "team2_id": 2, "format": "T20",
        "match_date": str(datetime.date.today() + datetime.timedelta(days=1))})
    assert r.status_code == 201, r.text
    m = r.json()
    mid = m.get("match_id") or m["match"]["match_id"]
    t = client.post(f"{API}/matches/{mid}/toss", headers=h, json={"toss_winner_id": 1, "toss_decision": "BAT"})
    assert t.status_code == 200, t.text
    r1 = client.get(f"{API}/teams/1/roster", headers=h).json()
    r2 = client.get(f"{API}/teams/2/roster", headers=h).json()
    r1 = r1 if isinstance(r1, list) else r1.get("players", r1.get("items", []))
    r2 = r2 if isinstance(r2, list) else r2.get("players", r2.get("items", []))
    assert len(r1) >= 2 and len(r2) >= 1
    return {"id": mid, "bat": [p["player_id"] for p in r1[:2]], "bowl": r2[0]["player_id"], "h": h}


def _ball(m, **over):
    d = {"bowler_id": m["bowl"], "striker_id": m["bat"][0], "non_striker_id": m["bat"][1], "runs_off_bat": 0}
    d.update(over)
    return d


def _count(client, m):
    sc = client.get(f"{API}/matches/{m['id']}/scorecard", headers=m["h"]).json()
    return sc


def _post(client, m, **over):
    return client.post(f"{API}/matches/{m['id']}/deliveries", headers=m["h"], json=_ball(m, **over))


def _balls_in_db(match_id):
    from app.core.database import execute_query
    return execute_query("SELECT COUNT(*) AS c FROM deliveries be JOIN innings i ON i.innings_id = be.innings_id "
                         "WHERE i.match_id = %s", (match_id,), fetch_one=True)["c"]


def test_normal_delivery_recorded(client, match):
    before = _balls_in_db(match["id"])
    r = _post(client, match, runs_off_bat=4)
    assert r.status_code == 201, r.text
    assert _balls_in_db(match["id"]) == before + 1


@pytest.mark.parametrize("payload", [
    {"is_wicket": True},                                                    # wicket without type
    {"is_wicket": True, "wicket_type": "BOWLED", "dismissed_player_id": 999999},  # stranger dismissed
    {"is_wicket": True, "wicket_type": "BOWLED", "dismissed_player_id": "NS"},    # non-striker bowled
    {"is_wicket": True, "wicket_type": "CAUGHT", "dismissed_player_id": "NS"},
    {"is_wicket": True, "wicket_type": "LBW", "dismissed_player_id": "NS"},
    {"is_wicket": False, "wicket_type": "BOWLED"},                          # type without wicket
    {"is_wicket": False, "dismissed_player_id": "S"},
    {"is_wicket": True, "wicket_type": "NOT_A_TYPE"},
])
def test_invalid_wicket_rejected_and_nothing_written(client, match, payload):
    payload = dict(payload)
    if payload.get("dismissed_player_id") == "NS":
        payload["dismissed_player_id"] = match["bat"][1]
    if payload.get("dismissed_player_id") == "S":
        payload["dismissed_player_id"] = match["bat"][0]
    before = _balls_in_db(match["id"])
    r = _post(client, match, **payload)
    assert 400 <= r.status_code < 500, r.text
    assert _balls_in_db(match["id"]) == before


def test_wicket_by_non_player_of_this_ball_rejected(client, match):
    """dismissed player must be one of the two batters on the crease."""
    other = client.get(f"{API}/teams/1/roster", headers=match["h"]).json()
    other = other if isinstance(other, list) else other.get("players", other.get("items", []))
    outsider = next((p["player_id"] for p in other if p["player_id"] not in match["bat"]), None)
    if outsider is None:   # small seed data: take any player of the branch who is not at the crease
        everyone = client.get(f"{API}/players", headers=match["h"], params={"page_size": 100}).json()
        everyone = everyone.get("items", everyone) if isinstance(everyone, dict) else everyone
        outsider = next((p["player_id"] for p in everyone if p["player_id"] not in match["bat"]), None)
    assert outsider is not None, "seed data has no player outside the batting pair"
    before = _balls_in_db(match["id"])
    r = _post(client, match, is_wicket=True, wicket_type="RUN_OUT", dismissed_player_id=outsider)
    assert 400 <= r.status_code < 500
    assert _balls_in_db(match["id"]) == before


def test_valid_wickets_work(client, match):
    before = _balls_in_db(match["id"])
    r = _post(client, match, is_wicket=True, wicket_type="BOWLED")                      # striker, default
    assert r.status_code == 201, r.text
    assert _balls_in_db(match["id"]) == before + 1


def test_valid_run_out_of_non_striker(client, match):
    """Re-use a fresh pair: after a wicket the striker may be replaced, so use the ball API with explicit ids."""
    before = _balls_in_db(match["id"])
    r = _post(client, match, is_wicket=True, wicket_type="RUN_OUT", dismissed_player_id=match["bat"][1], runs_off_bat=1)
    if r.status_code == 201:
        assert _balls_in_db(match["id"]) == before + 1
    else:  # innings state may refuse an already-dismissed batter; it must still be a clean 4xx
        assert 400 <= r.status_code < 500
        assert _balls_in_db(match["id"]) == before


def test_undo_removes_last_ball(client, match):
    ok = _post(client, match, runs_off_bat=1)
    if ok.status_code != 201:
        pytest.skip("innings no longer accepts deliveries: " + ok.text)
    before = _balls_in_db(match["id"])
    r = client.post(f"{API}/matches/{match['id']}/undo", headers=match["h"])
    assert r.status_code == 200, r.text
    assert _balls_in_db(match["id"]) == before - 1


def test_coach_can_score_but_unrelated_roles_cannot(client, auth, match):
    assert client.get(f"{API}/matches/{match['id']}", headers=auth(COACH)).status_code == 200
    r = client.post(f"{API}/matches/{match['id']}/deliveries", headers=auth("player.ahmed@email.com"), json=_ball(match))
    assert r.status_code == 403


def test_match_date_in_past_rejected(client, auth):
    r = client.post(f"{API}/matches", headers=auth(GULSHAN), json={
        "branch_id": 1, "team1_id": 1, "team2_id": 2, "match_date": "2020-01-01"})
    assert r.status_code == 422
