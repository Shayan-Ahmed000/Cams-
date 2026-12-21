import pytest
from conftest import OWNER, GULSHAN

API = "/api/v1"
BAD_NAMES = ["Ali123", "@@##", "A", "Al", "Ali_Raza", "  "]


def _player(email, name="Hamza Ali", **over):
    d = {"email": email, "password": "Abcdef12", "full_name": name, "phone": "03001234567",
         "branch_id": 1, "date_of_birth": "2012-05-01"}
    d.update(over)
    return d


@pytest.mark.parametrize("bad", BAD_NAMES)
def test_player_name_rejected(client, auth, unique_email, bad):
    assert client.post(f"{API}/players", headers=auth(GULSHAN), json=_player(unique_email(), bad)).status_code == 422


def test_player_valid_name_accepted(client, auth, unique_email):
    r = client.post(f"{API}/players", headers=auth(GULSHAN), json=_player(unique_email()))
    assert r.status_code == 201, r.text


def test_player_phone_dob_rules(client, auth, unique_email):
    h = auth(GULSHAN)
    for bad_phone in ("0300123", "04001234567", "03001234567x", "+923001234567"):
        assert client.post(f"{API}/players", headers=h, json=_player(unique_email(), phone=bad_phone)).status_code == 422
    assert client.post(f"{API}/players", headers=h, json=_player(unique_email(), date_of_birth="2999-01-01")).status_code == 422
    assert client.post(f"{API}/players", headers=h, json=_player(unique_email(), date_of_birth="1900-01-01")).status_code == 422
    assert client.post(f"{API}/players", headers=h, json=_player(unique_email(), jersey_number=-1)).status_code == 422


def test_duplicate_player_email_any_case(client, auth, unique_email):
    email = unique_email("dupp")
    assert client.post(f"{API}/players", headers=auth(GULSHAN), json=_player(email)).status_code == 201
    r = client.post(f"{API}/players", headers=auth(GULSHAN), json=_player(email.upper()))
    assert r.status_code == 409, r.text


@pytest.mark.parametrize("bad", BAD_NAMES)
def test_coach_staff_name_rejected(client, auth, unique_email, bad):
    coach = {"email": unique_email(), "password": "Abcdef12", "full_name": bad, "phone": "03001234567", "branch_id": 1}
    assert client.post(f"{API}/coaches", headers=auth(OWNER), json=coach).status_code == 422
    staff = {"email": unique_email(), "password": "Abcdef12", "full_name": bad, "phone": "03001234567",
             "role": "ACCOUNTANT", "branch_id": 1}
    assert client.post(f"{API}/staff", headers=auth(OWNER), json=staff).status_code == 422


def test_coach_and_staff_valid_accepted(client, auth, unique_email):
    coach = {"email": unique_email(), "password": "Abcdef12", "full_name": "Hamza Ali", "phone": "03001234567", "branch_id": 1}
    assert client.post(f"{API}/coaches", headers=auth(OWNER), json=coach).status_code == 201
    staff = {"email": unique_email(), "password": "Abcdef12", "full_name": "Hamza Ali", "phone": "03001234567",
             "role": "ACCOUNTANT", "branch_id": 1}
    assert client.post(f"{API}/staff", headers=auth(OWNER), json=staff).status_code == 201


@pytest.mark.parametrize("bad", BAD_NAMES)
def test_parent_name_rejected(client, auth, unique_email, bad):
    body = {"email": unique_email(), "password": "Abcdef12", "full_name": bad, "phone": "03001234567", "player_ids": [1]}
    assert client.post(f"{API}/parents", headers=auth(OWNER), json=body).status_code == 422


def test_parent_valid_accepted(client, auth, unique_email):
    body = {"email": unique_email(), "password": "Abcdef12", "full_name": "Hamza Ali", "phone": "03001234567", "player_ids": [1]}
    assert client.post(f"{API}/parents", headers=auth(OWNER), json=body).status_code == 201


def _trial(**over):
    d = {"full_name": "Hamza Ali", "date_of_birth": "2012-05-01", "preferred_role": "BATSMAN",
         "branch_id": 1, "guardian_phone": "03001234567", "guardian_email": "g@example.com",
         "parent_name": "Ali Khan", "parent_phone": "03001234567", "parent_email": "g@example.com", "phone": "03001234567"}
    d.update(over)
    return d


@pytest.mark.parametrize("bad", BAD_NAMES)
def test_trial_application_names_rejected(client, bad):
    assert client.post(f"{API}/trials/apply", json=_trial(full_name=bad)).status_code == 422
    if bad.strip():   # a blank optional parent name is simply treated as "not given"
        assert client.post(f"{API}/trials/apply", json=_trial(parent_name=bad)).status_code == 422


def test_trial_application_valid_name_passes_name_validation(client):
    r = client.post(f"{API}/trials/apply", json=_trial())
    assert r.status_code == 201, r.text


def test_team_max_players_range(client, auth):
    base = {"branch_id": 1, "name": "Validation Test XI", "age_group_id": 1}
    for bad in (0, 1, 5, 10, 31, 100):
        r = client.post(f"{API}/teams", headers=auth(GULSHAN), json={**base, "max_players": bad})
        assert r.status_code == 422, (bad, r.text)


def test_money_amounts_validated(client, auth):
    h = auth(GULSHAN)
    for amount in (0, -5, 99999999999):
        r = client.post(f"{API}/finance/payments/cash", headers=h, json={"player_id": 1, "amount": amount})
        assert r.status_code == 422, amount
