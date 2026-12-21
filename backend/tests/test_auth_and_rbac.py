import pytest
from conftest import (login, OWNER, GULSHAN, DHA, NNZ, NAZIMABAD, COACH, COACH2, ACCOUNTANT,
                      PLAYER, PARENT, PARENT_ALI)

API = "/api/v1"

ALL_SEEDED = [OWNER, GULSHAN, DHA, NNZ, NAZIMABAD, COACH, COACH2, ACCOUNTANT,
              "accounts.dha@shayancricket.pk", PLAYER, PARENT, "parent.nadia@email.com", PARENT_ALI]
ROLE_OF = {OWNER: "OWNER", GULSHAN: "BRANCH_MANAGER", DHA: "BRANCH_MANAGER", NNZ: "BRANCH_MANAGER",
           NAZIMABAD: "BRANCH_MANAGER", COACH: "COACH", ACCOUNTANT: "ACCOUNTANT", PLAYER: "PLAYER",
           PARENT: "PARENT", PARENT_ALI: "PARENT"}


@pytest.mark.parametrize("email", ALL_SEEDED)
def test_seeded_demo_logins_work(client, email):
    r = login(client, email)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["access_token"]
    if email in ROLE_OF:
        assert body["user"]["role"] == ROLE_OF[email]


def test_wrong_password_and_unknown_user_rejected(client):
    assert login(client, OWNER, "Wrong@12345").status_code == 401
    assert login(client, "nobody@example.com").status_code == 401


def test_me_endpoint_requires_token(client, auth):
    assert client.get(f"{API}/auth/me").status_code in (401, 403)
    assert client.get(f"{API}/auth/me", headers=auth(COACH)).json()["role"] == "COACH"


# ----------------------------------------------------------------------- registration / names
@pytest.mark.parametrize("bad", ["Ali123", "@@##", "A", "Al", "1221sssa", " Ali  Raza"])
def test_register_rejects_bad_names(client, unique_email, bad):
    r = client.post(f"{API}/auth/register", json={"email": unique_email(), "password": "Abcdef12",
                                                  "full_name": bad, "phone": "03001234567"})
    assert r.status_code == 422, r.text


def test_register_rejects_bad_phone_and_weak_password(client, unique_email):
    base = {"email": unique_email(), "password": "Abcdef12", "full_name": "Hamza Ali", "phone": "03001234567"}
    assert client.post(f"{API}/auth/register", json={**base, "phone": "12345"}).status_code == 422
    assert client.post(f"{API}/auth/register", json={**base, "phone": "0300123456a"}).status_code == 422
    assert client.post(f"{API}/auth/register", json={**base, "password": "abcdefgh"}).status_code == 422
    assert client.post(f"{API}/auth/register", json={**base, "password": "12345678"}).status_code == 422


# ----------------------------------------------------------------------- email OTP
def _register(client, email, name="Hamza Ali"):
    return client.post(f"{API}/auth/register", json={"email": email, "password": "Abcdef12",
                                                     "full_name": name, "phone": "03001234567"})


def test_unverified_user_cannot_login_then_correct_code_works(client, unique_email):
    email = unique_email("otp")
    r = _register(client, email)
    assert r.status_code in (200, 201), r.text
    code = r.json()["dev_preview"]["verification_code"]          # DEBUG=true, SMTP not configured
    blocked = login(client, email, "Abcdef12")
    assert blocked.status_code == 403, blocked.text              # unverified
    ok = client.post(f"{API}/auth/verify-email", json={"email": email, "code": code})
    assert ok.status_code == 200, ok.text
    assert login(client, email, "Abcdef12").status_code == 200


def test_wrong_code_rejected_and_five_wrong_attempts_lock(client, unique_email):
    email = unique_email("lock")
    code = _register(client, email).json()["dev_preview"]["verification_code"]
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        r = client.post(f"{API}/auth/verify-email", json={"email": email, "code": wrong})
        assert r.status_code in (400, 429), r.text
    # even the CORRECT code is refused once locked
    r = client.post(f"{API}/auth/verify-email", json={"email": email, "code": code})
    assert r.status_code in (400, 429), r.text
    assert login(client, email, "Abcdef12").status_code == 403


def test_duplicate_email_any_case(client, unique_email):
    email = unique_email("dup")
    code = _register(client, email).json()["dev_preview"]["verification_code"]
    client.post(f"{API}/auth/verify-email", json={"email": email, "code": code})
    r = _register(client, email.upper())
    assert r.status_code == 409, r.text
    assert _register(client, OWNER.upper()).status_code == 409


def test_public_signup_cannot_take_over_unverified_staff_account(client, auth, unique_email):
    email = unique_email("staff")
    r = client.post(f"{API}/staff", headers=auth(OWNER), json={
        "email": email, "password": "Abcdef12", "full_name": "Sara Khan", "phone": "03001234567",
        "role": "ACCOUNTANT", "branch_id": 1})
    assert r.status_code == 201, r.text
    again = _register(client, email, "Sara Khan")
    assert again.status_code == 409, again.text


def test_owner_can_mark_email_verified_only_owner(client, auth, unique_email):
    email = unique_email("mv")
    r = client.post(f"{API}/staff", headers=auth(OWNER), json={
        "email": email, "password": "Abcdef12", "full_name": "Sara Khan", "phone": "03001234567",
        "role": "ACCOUNTANT", "branch_id": 1})
    uid = r.json().get("user_id") or r.json().get("staff", {}).get("user_id")
    if uid is None:
        uid = next(s["user_id"] for s in client.get(f"{API}/staff", headers=auth(OWNER)).json() if s["email"] == email)
    assert login(client, email, "Abcdef12").status_code == 403
    assert client.post(f"{API}/users/{uid}/mark-email-verified", headers=auth(GULSHAN)).status_code == 403
    assert client.post(f"{API}/users/{uid}/mark-email-verified", headers=auth(OWNER)).status_code == 200
    assert login(client, email, "Abcdef12").status_code == 200


# ----------------------------------------------------------------------- Google OAuth
def test_google_status_endpoint(client):
    r = client.get(f"{API}/auth/google-status")
    assert r.status_code == 200 and r.json()["configured"] is True


def test_google_invalid_token_rejected(client, monkeypatch):
    def boom(*a, **k):
        raise ValueError("Wrong number of segments in token")
    monkeypatch.setattr("google.oauth2.id_token.verify_oauth2_token", boom)
    r = client.post(f"{API}/auth/google", json={"id_token": "not-a-real-token" * 3})
    assert r.status_code in (400, 401)


def test_google_new_user_defaults_to_player_and_is_verified(client, unique_email, monkeypatch):
    email = unique_email("g")
    info = {"email": email, "email_verified": True, "sub": "sub-" + email, "name": "Google Person",
            "iss": "https://accounts.google.com"}
    monkeypatch.setattr("google.oauth2.id_token.verify_oauth2_token", lambda *a, **k: info)
    r = client.post(f"{API}/auth/google", json={"id_token": "x" * 40})
    assert r.status_code == 200, r.text
    assert r.json()["user"]["role"] == "PLAYER"
    assert r.json()["user"]["email"] == email
    # logging in again with Google works (verified, no OTP needed)
    assert client.post(f"{API}/auth/google", json={"id_token": "y" * 40}).status_code == 200


def test_google_unverified_google_email_rejected(client, unique_email, monkeypatch):
    info = {"email": unique_email("gx"), "email_verified": False, "sub": "s", "name": "X Y Z",
            "iss": "https://accounts.google.com"}
    monkeypatch.setattr("google.oauth2.id_token.verify_oauth2_token", lambda *a, **k: info)
    assert client.post(f"{API}/auth/google", json={"id_token": "x" * 40}).status_code in (400, 401)


# ----------------------------------------------------------------------- RBAC / branch isolation
def test_coach_cannot_read_finance(client, auth):
    h = auth(COACH)
    for path in ("/finance/payments", "/finance/player-fees", "/finance/fee-structures",
                 "/finance/inventory", "/finance/orders", "/finance/reconciliation"):
        assert client.get(API + path, headers=h).status_code == 403, path


def test_coach_cannot_record_cash_payment(client, auth):
    r = client.post(f"{API}/finance/payments/cash", headers=auth(COACH), json={"player_id": 1, "amount": 100})
    assert r.status_code == 403


def test_accountant_cannot_see_matches_teams_or_register_players(client, auth):
    h = auth(ACCOUNTANT)
    assert client.get(f"{API}/matches", headers=h).status_code == 403
    assert client.get(f"{API}/teams", headers=h).status_code == 403
    assert client.get(f"{API}/bookings", headers=h).status_code == 403
    assert client.get(f"{API}/finance/payments", headers=h).status_code == 200


def test_player_cannot_use_staff_endpoints(client, auth):
    h = auth(PLAYER)
    assert client.get(f"{API}/staff", headers=h).status_code == 403
    assert client.get(f"{API}/coaches", headers=h).status_code == 403
    assert client.get(f"{API}/finance/reconciliation", headers=h).status_code == 403


def test_manager_sees_only_own_branch_players(client, auth):
    for email, branch in ((GULSHAN, 1), (DHA, 2), (NNZ, 3)):
        r = client.get(f"{API}/players", headers=auth(email), params={"page_size": 100})
        assert r.status_code == 200
        items = r.json()["items"] if isinstance(r.json(), dict) else r.json()
        assert items, email
        assert {p["branch_id"] for p in items} == {branch}, email


def test_manager_cannot_create_player_in_other_branch(client, auth, unique_email):
    r = client.post(f"{API}/players", headers=auth(GULSHAN), json={
        "email": unique_email("pl"), "password": "Abcdef12", "full_name": "Hamza Ali", "phone": "03001234567",
        "branch_id": 2, "date_of_birth": "2012-05-01"})
    assert r.status_code == 403, r.text


def test_manager_cannot_open_other_branch_player(client, auth):
    owner_list = client.get(f"{API}/players", headers=auth(OWNER), params={"page_size": 100}).json()
    items = owner_list["items"] if isinstance(owner_list, dict) else owner_list
    other = next(p for p in items if p["branch_id"] == 2)
    assert client.get(f"{API}/players/{other['player_id']}", headers=auth(GULSHAN)).status_code in (403, 404)


def test_parent_sees_only_linked_children_fees(client, auth):
    r = client.get(f"{API}/finance/player-fees", headers=auth(PARENT_ALI))
    assert r.status_code == 200
    names = {f.get("player_name") for f in r.json()}
    assert names <= {"Ali Raza"}
