from conftest import OWNER, COACH
from app.core.database import execute_write, execute_query

API = "/api/v1"


def test_notifications_come_out_in_priority_order(client, auth):
    uid = execute_query("SELECT user_id FROM users WHERE email = %s", (OWNER,), fetch_one=True)["user_id"]
    execute_write("DELETE FROM notifications WHERE user_id = %s", (uid,))
    for title, prio in [("Newsletter", "LOW"), ("Fee due", "MEDIUM"), ("Match cancelled", "HIGH"), ("Rain alert", "HIGH")]:
        execute_write("INSERT INTO notifications (user_id, title, message, priority, category) VALUES (%s, %s, 'x', %s, 'GENERAL')",
                      (uid, title, prio))
    r = client.get(f"{API}/notifications", headers=auth(OWNER))
    assert r.status_code == 200
    data = r.json()
    assert data["total"] == 4
    assert [i["title"] for i in data["items"]] == ["Rain alert", "Match cancelled", "Fee due", "Newsletter"]   # HIGH first, newest first inside a priority
    assert [i["title"] for i in client.get(f"{API}/notifications?limit=2", headers=auth(OWNER)).json()["items"]] == ["Rain alert", "Match cancelled"]


def test_notifications_are_private_and_need_login(client, auth):
    assert client.get(f"{API}/notifications").status_code == 401
    titles = [i["title"] for i in client.get(f"{API}/notifications", headers=auth(COACH)).json()["items"]]
    assert "Match cancelled" not in titles                       # another user's notification never leaks
    assert client.get(f"{API}/notifications?limit=0", headers=auth(COACH)).status_code == 422
