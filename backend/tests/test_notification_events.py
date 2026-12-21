"""
Notification events end to end: payment confirmed/failed, refund decided, trial result,
the priority-queue ordering served by GET /notifications, and failure isolation.
Seed facts used: player 1 = player.ahmed (branch 1) with parent.hassan; parent.ali belongs to player 2.
"""
import datetime
import uuid

from conftest import GULSHAN, ACCOUNTANT, COACH, PLAYER, PARENT, PARENT_ALI, signed_callback

API = "/api/v1"
TODAY = datetime.date.today()


def _titles(client, auth, who, limit=100):
    r = client.get(f"{API}/notifications?limit={limit}", headers=auth(who))
    assert r.status_code == 200, r.text
    return r.json()["items"]


def _count(client, auth, who, title):
    return sum(1 for i in _titles(client, auth, who) if i["title"] == title)


def _confirmed_cash_payment(client, auth, amount=1000):
    h = auth(GULSHAN)
    fs = client.post(f"{API}/finance/fee-structures", headers=h, json={
        "branch_id": 1, "name": f"Notif Fee {uuid.uuid4().hex[:6]}", "fee_type": "MONTHLY",
        "amount": 3000, "effective_from": str(TODAY)}).json()
    fs_id = fs.get("fee_structure_id") or fs["fee_structure"]["fee_structure_id"]
    fee = client.post(f"{API}/finance/player-fees", headers=h, json={
        "player_id": 1, "fee_structure_id": fs_id, "due_date": str(TODAY + datetime.timedelta(days=10))}).json()
    fee_id = fee.get("player_fee_id") or fee["player_fee"]["player_fee_id"]
    pay = client.post(f"{API}/finance/payments/cash", headers=h,
                      json={"player_id": 1, "player_fee_id": fee_id, "amount": amount}).json()
    pid = pay.get("payment_id") or pay["payment"]["payment_id"]
    assert client.post(f"{API}/finance/payments/{pid}/confirm-cash", headers=auth(ACCOUNTANT), json={}).status_code == 200
    return pid


def test_cash_confirmation_notifies_player_and_linked_parent_only(client, auth):
    before_p = _count(client, auth, PLAYER, "Payment received")
    before_parent = _count(client, auth, PARENT, "Payment received")
    before_other = _count(client, auth, PARENT_ALI, "Payment received")
    _confirmed_cash_payment(client, auth, 1000)
    assert _count(client, auth, PLAYER, "Payment received") == before_p + 1
    assert _count(client, auth, PARENT, "Payment received") == before_parent + 1
    assert _count(client, auth, PARENT_ALI, "Payment received") == before_other      # unrelated parent never notified
    newest = next(i for i in _titles(client, auth, PLAYER) if i["title"] == "Payment received")
    assert "1,000" in newest["message"] and newest["category"] == "FEE" and newest["priority"] == "MEDIUM"


def test_refund_decisions_notify_with_note(client, auth):
    pid = _confirmed_cash_payment(client, auth, 1000)
    h = auth(GULSHAN)
    a = client.post(f"{API}/finance/refunds", headers=h, json={"payment_id": pid, "amount": 200, "reason": "Duplicate payment"})
    assert a.status_code == 201, a.text
    a_id = a.json().get("refund_id") or a.json()["refund"]["refund_id"]
    b = client.post(f"{API}/finance/refunds", headers=h, json={"payment_id": pid, "amount": 100, "reason": "Missed sessions"})
    assert b.status_code == 201, b.text
    b_id = b.json().get("refund_id") or b.json()["refund"]["refund_id"]

    ok0, no0 = _count(client, auth, PLAYER, "Refund approved"), _count(client, auth, PLAYER, "Refund declined")
    assert client.post(f"{API}/finance/refunds/{a_id}/action", headers=h, json={"action": "APPROVE"}).status_code == 200
    assert client.post(f"{API}/finance/refunds/{b_id}/action", headers=h,
                       json={"action": "REJECT", "notes": "Sessions were attended"}).status_code == 200
    assert _count(client, auth, PLAYER, "Refund approved") == ok0 + 1
    assert _count(client, auth, PLAYER, "Refund declined") == no0 + 1
    declined = next(i for i in _titles(client, auth, PLAYER) if i["title"] == "Refund declined")
    assert "Sessions were attended" in declined["message"]
    # a second action on a decided refund is a clean 400, and sends nothing new
    assert client.post(f"{API}/finance/refunds/{a_id}/action", headers=h, json={"action": "APPROVE"}).status_code == 400
    assert _count(client, auth, PLAYER, "Refund approved") == ok0 + 1


def _online(client, auth, amount=1500, method="EASYPAISA"):
    r = client.post(f"{API}/finance/payments/online", headers=auth(GULSHAN), json={
        "player_id": 1, "amount": amount, "payment_method": method, "customer_mobile": "03001234567"})
    assert r.status_code == 201, r.text
    return r.json()["checkout"]["transaction_ref"]


def test_sandbox_callback_notifies_once_and_failed_payment_is_high_priority(client, auth):
    ref = _online(client, auth, 1500)
    ok0 = _count(client, auth, PLAYER, "Payment received")
    body = {"transaction_ref": ref, "provider_ref": "EA-" + uuid.uuid4().hex[:8], "status": "SUCCESS", "amount": 1500}
    assert client.post(f"{API}/finance/payments/callback/sandbox", json=signed_callback(body)).status_code == 200
    assert _count(client, auth, PLAYER, "Payment received") == ok0 + 1
    replay = client.post(f"{API}/finance/payments/callback/sandbox", json=signed_callback(body))
    assert replay.status_code == 200 and replay.json()["message"] == "Already processed"
    assert _count(client, auth, PLAYER, "Payment received") == ok0 + 1           # replay never re-notifies

    ref2 = _online(client, auth, 700, "JAZZCASH")
    bad = {"transaction_ref": ref2, "provider_ref": "JC-" + uuid.uuid4().hex[:8], "status": "FAILED", "amount": 700}
    assert client.post(f"{API}/finance/payments/callback/sandbox", json=signed_callback(bad)).status_code == 200
    items = _titles(client, auth, PLAYER)
    assert items[0]["title"] == "Payment not completed" and items[0]["priority"] == "HIGH"   # priority queue: HIGH first
    prios = [{"HIGH": 1, "MEDIUM": 2, "LOW": 3}[i["priority"]] for i in items]
    assert prios == sorted(prios)                                               # never out of order


def test_duplicate_provider_ref_across_payments_is_409(client, auth):
    shared = "EA-" + uuid.uuid4().hex[:8]
    r1, r2 = _online(client, auth, 500), _online(client, auth, 500)
    assert client.post(f"{API}/finance/payments/callback/sandbox",
                       json=signed_callback({"transaction_ref": r1, "provider_ref": shared, "status": "SUCCESS", "amount": 500})).status_code == 200
    dup = client.post(f"{API}/finance/payments/callback/sandbox",
                      json=signed_callback({"transaction_ref": r2, "provider_ref": shared, "status": "SUCCESS", "amount": 500}))
    assert dup.status_code == 409


def test_trial_results_notify_branch_manager_once_and_only_for_final_outcomes(client, auth):
    before = _count(client, auth, GULSHAN, "Trial result: accepted")
    r = client.patch(f"{API}/trials/1/evaluate", headers=auth(COACH),
                    json={"status": "UNDER_EVALUATION", "evaluation_score": 60})
    assert r.status_code == 200, r.text
    assert _count(client, auth, GULSHAN, "Trial result: accepted") == before              # not final -> silent
    for _ in range(2):                                                                     # same result twice -> one notification
        assert client.patch(f"{API}/trials/1/evaluate", headers=auth(COACH),
                           json={"status": "ACCEPTED", "evaluation_score": 85}).status_code == 200
    assert _count(client, auth, GULSHAN, "Trial result: accepted") == before + 1
    # the evaluator himself (a manager) is not notified about his own decision
    r2 = client.patch(f"{API}/trials/2/evaluate", headers=auth(GULSHAN), json={"status": "REJECTED"})
    assert r2.status_code == 200, r2.text
    assert _count(client, auth, GULSHAN, "Trial result: not selected") == 0


def test_notification_failure_never_breaks_the_business_action(client, auth, monkeypatch):
    from app.services import notification_events as ne

    def boom(*a, **k):
        raise RuntimeError("notifications table exploded")

    monkeypatch.setattr(ne, "execute_write", boom)
    pid = _confirmed_cash_payment(client, auth, 400)       # asserts the confirm call returned 200
    got = client.get(f"{API}/finance/payments/{pid}", headers=auth(GULSHAN))
    assert got.status_code == 200 and got.json()["payment_status"] == "PAID"
