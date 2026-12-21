import datetime
from conftest import GULSHAN, DHA, ACCOUNTANT, OWNER, PLAYER, COACH

API = "/api/v1"
TODAY = datetime.date.today()


def _fee_structure(client, h, amount=5000, name="Test Monthly Fee"):
    r = client.post(f"{API}/finance/fee-structures", headers=h, json={
        "branch_id": 1, "name": name, "fee_type": "MONTHLY", "amount": amount,
        "effective_from": str(TODAY)})
    assert r.status_code == 201, r.text
    return r.json()


def _sid(obj):
    return obj.get("fee_structure_id") or obj["fee_structure"]["fee_structure_id"]


def _assign(client, h, player_id=1, amount=3000):
    fs = _fee_structure(client, h, amount)
    r = client.post(f"{API}/finance/player-fees", headers=h, json={
        "player_id": player_id, "fee_structure_id": _sid(fs),
        "due_date": str(TODAY + datetime.timedelta(days=10))})
    assert r.status_code == 201, r.text
    d = r.json()
    return d.get("player_fee_id") or d["player_fee"]["player_fee_id"]


def test_fee_creation_validation(client, auth):
    h = auth(GULSHAN)
    base = {"branch_id": 1, "name": "Fee X", "fee_type": "MONTHLY", "amount": 100, "effective_from": str(TODAY)}
    assert client.post(f"{API}/finance/fee-structures", headers=h, json={**base, "amount": 0}).status_code == 422
    assert client.post(f"{API}/finance/fee-structures", headers=h, json={**base, "amount": -1}).status_code == 422
    assert client.post(f"{API}/finance/fee-structures", headers=h, json={**base, "name": "@@##"}).status_code == 422


def test_manager_cannot_manage_other_branch_fees(client, auth):
    r = client.post(f"{API}/finance/fee-structures", headers=auth(DHA), json={
        "branch_id": 1, "name": "Sneaky Fee", "fee_type": "MONTHLY", "amount": 100, "effective_from": str(TODAY)})
    assert r.status_code == 403


def test_cash_payment_is_pending_until_confirmed_and_counts_in_reconciliation(client, auth):
    h = auth(GULSHAN)
    fee_id = _assign(client, h, 1, 3000)
    rec0 = client.get(f"{API}/finance/reconciliation", headers=h).json()
    r = client.post(f"{API}/finance/payments/cash", headers=h, json={"player_id": 1, "player_fee_id": fee_id, "amount": 1000})
    assert r.status_code == 201, r.text
    pay = r.json()
    pid = pay.get("payment_id") or pay["payment"]["payment_id"]
    assert (pay.get("payment_status") or pay["payment"]["payment_status"]) == "PENDING"

    rec1 = client.get(f"{API}/finance/reconciliation", headers=h).json()
    assert rec1["pending_cash_count"] == rec0["pending_cash_count"] + 1
    assert float(rec1["gross_collected"]) == float(rec0["gross_collected"])      # pending is NOT collected

    c = client.post(f"{API}/finance/payments/{pid}/confirm-cash", headers=h, json={})
    assert c.status_code == 200, c.text
    rec2 = client.get(f"{API}/finance/reconciliation", headers=h).json()
    assert float(rec2["gross_collected"]) == float(rec0["gross_collected"]) + 1000
    assert rec2["pending_cash_count"] == rec0["pending_cash_count"]


def test_reconciliation_numbers_add_up(client, auth):
    rec = client.get(f"{API}/finance/reconciliation", headers=auth(OWNER),
                     params={"from_date": "2000-01-01", "to_date": str(TODAY)}).json()
    parts = sum(float(rec[k]) for k in ("total_cash_confirmed", "total_easypaisa", "total_jazzcash", "total_cod_collected")
                if k in rec)
    gross = float(rec["gross_collected"])
    assert abs(parts - gross) < 0.01, rec
    assert abs(gross - float(rec["total_refunds"]) - float(rec["net_collected"])) < 0.01, rec


def test_reconciliation_rejects_reversed_dates(client, auth):
    r = client.get(f"{API}/finance/reconciliation", headers=auth(OWNER),
                   params={"from_date": str(TODAY), "to_date": "2020-01-01"})
    assert r.status_code == 422


def test_cash_payment_roles(client, auth):
    body = {"player_id": 1, "amount": 500}
    assert client.post(f"{API}/finance/payments/cash", headers=auth(COACH), json=body).status_code == 403
    assert client.post(f"{API}/finance/payments/cash", headers=auth(PLAYER), json=body).status_code == 403
    assert client.post(f"{API}/finance/payments/cash", headers=auth(ACCOUNTANT), json=body).status_code == 201


def test_cash_payment_other_branch_player_rejected(client, auth):
    owner_players = client.get(f"{API}/players", headers=auth(OWNER), params={"page_size": 100}).json()
    items = owner_players["items"] if isinstance(owner_players, dict) else owner_players
    dha_player = next(p for p in items if p["branch_id"] == 2)["player_id"]
    r = client.post(f"{API}/finance/payments/cash", headers=auth(GULSHAN), json={"player_id": dha_player, "amount": 500})
    assert r.status_code in (403, 404)


def test_payments_list_labels_what_each_payment_is_for(client, auth):
    rows = client.get(f"{API}/finance/payments", headers=auth(GULSHAN)).json()
    assert rows and all("linked_to" in r for r in rows)
    cod = [r for r in rows if r["payment_method"] == "COD"]
    assert any(str(r["linked_to"]).startswith("Equipment order") for r in cod)


def test_refund_cannot_exceed_payment(client, auth):
    h = auth(GULSHAN)
    rows = client.get(f"{API}/finance/payments", headers=h, params={"payment_status": "PAID"}).json()
    paid = next(r for r in rows if r["payment_status"] == "PAID")
    r = client.post(f"{API}/finance/refunds", headers=h, json={
        "payment_id": paid["payment_id"], "amount": float(paid["amount"]) + 1000, "reason": "too much"})
    assert r.status_code in (400, 409, 422), r.text
