"""
Round-2 hardening tests: sandbox callback, session transitions, optional DB SSL.
These use monkeypatching only (no SQL executed), so they are fast and deterministic.
"""
from contextlib import contextmanager
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core import database
from app.services import academy_service as ac
from app.services import finance_service as fs


# ----------------------------------------------------------------- helpers
class FakeCursor:
    def __init__(self, rowcount=1):
        self.rowcount = rowcount
        self.executed = []

    def execute(self, sql, params=()):
        self.executed.append((" ".join(sql.split()), params))

    def fetchone(self):
        # the callback now locks the fee row (SELECT ... FOR UPDATE): report a fee with plenty of balance
        return {"amount_due": Decimal("100000.00"), "amount_paid": Decimal("0.00"), "discount_amount": Decimal("0.00")}

    def payment_update(self):
        return next(e for e in self.executed if e[0].startswith("UPDATE payments"))


def make_payment(status="PENDING", amount="1500.00", fee_id=7):
    return {"payment_id": 42, "player_id": 1, "payment_status": status, "amount": Decimal(amount),
            "payment_method": "JAZZCASH", "player_fee_id": fee_id, "branch_id": 1, "transaction_ref": "JC-1"}


@pytest.fixture()
def env(monkeypatch):
    """Wire finance_service to in-memory fakes; returns a mutable state object."""
    st = SimpleNamespace(payment=make_payment(), dup=None, cursor=FakeCursor(1),
                         fee_calls=[], logs=[], notes=[], latest_status="PAID")

    def fake_query(sql, params=None, fetch_one=False, fetch_all=True):
        if "JOIN players" in sql:
            return st.payment
        if "provider_ref = %s AND payment_id <>" in sql:
            return st.dup
        if "SELECT payment_status FROM payments" in sql:
            return {"payment_status": st.latest_status}
        raise AssertionError(f"unexpected query: {sql}")

    @contextmanager
    def fake_cursor():
        yield st.cursor

    monkeypatch.setattr(fs, "execute_query", fake_query)
    monkeypatch.setattr(fs, "get_cursor", fake_cursor)
    monkeypatch.setattr(fs, "_apply_fee_delta", lambda cur, fid, amt: st.fee_calls.append((fid, amt)))
    monkeypatch.setattr(fs, "log_action", lambda *a, **k: st.logs.append((a, k)))
    # notification hooks (round 3) are recorded, not executed: these tests never touch SQL
    monkeypatch.setattr(fs, "notify_payment_confirmed", lambda *a, **k: st.notes.append(("confirmed", a)), raising=False)
    monkeypatch.setattr(fs, "notify_payment_failed", lambda *a, **k: st.notes.append(("failed", a)), raising=False)
    # callbacks need a secret (they are refused without one); the business-logic tests below sign with UNIT_SECRET
    monkeypatch.delenv("SANDBOX_CALLBACK_SECRET", raising=False)
    monkeypatch.setattr(fs.settings, "SANDBOX_CALLBACK_SECRET", UNIT_SECRET, raising=False)
    return st


UNIT_SECRET = "unit-test-secret"


def cb(**over):
    base = {"transaction_ref": "JC-1", "provider_ref": "JA-1", "status": "SUCCESS", "amount": 1500,
            "signature": UNIT_SECRET}
    base.update(over)
    return base


def code_of(fn, *a, **k):
    with pytest.raises(HTTPException) as e:
        fn(*a, **k)
    return e.value.status_code


# ----------------------------------------------------------------- callback
def test_success_marks_paid_and_applies_fee(env):
    out = fs.process_sandbox_callback(cb(status=" success "))
    assert out["payment_status"] == "PAID"
    sql, params = env.cursor.payment_update()
    assert "payment_status = 'PAID'" in sql and params[0] == "JA-1"
    assert env.fee_calls == [(7, Decimal("1500.00"))]
    assert env.logs, "audit log should be written"
    assert [n[0] for n in env.notes] == ["confirmed"] and env.notes[0][1][1] == 1


def test_failed_path_uses_provider_ref_without_fee_delta(env):
    out = fs.process_sandbox_callback(cb(status="FAILED"))
    assert out["payment_status"] == "FAILED"
    assert [n[0] for n in env.notes] == ["failed"]
    assert env.cursor.payment_update()[1] == ("FAILED", "JA-1", 42)
    assert env.fee_calls == []


@pytest.mark.parametrize("amount", [None, "abc", 0, -5, "NaN", "Infinity"])
def test_bad_amount_is_400_not_500(env, amount):
    assert code_of(fs.process_sandbox_callback, cb(amount=amount)) == 400


@pytest.mark.parametrize("over", [{"provider_ref": ""}, {"provider_ref": None}, {"provider_ref": "x" * 151},
                                  {"transaction_ref": ""}, {"status": "MAYBE"}, {"status": None}])
def test_missing_or_bad_fields_are_400(env, over):
    assert code_of(fs.process_sandbox_callback, cb(**over)) == 400


def test_unknown_transaction_is_404(env):
    env.payment = None
    assert code_of(fs.process_sandbox_callback, cb()) == 404


def test_replay_returns_200_even_with_different_amount_or_provider_ref(env):
    env.payment = make_payment(status="PAID")
    env.dup = {"payment_id": 99}  # would be a 409 if the order were wrong
    out = fs.process_sandbox_callback(cb(amount=1, provider_ref="OTHER"))
    assert out["message"] == "Already processed" and out["payment_status"] == "PAID"
    assert env.cursor.executed == [] and env.fee_calls == [] and env.notes == []


def test_amount_mismatch_is_400(env):
    assert code_of(fs.process_sandbox_callback, cb(amount=1499)) == 400


def test_duplicate_provider_ref_on_other_payment_is_409(env):
    env.dup = {"payment_id": 99}
    assert code_of(fs.process_sandbox_callback, cb()) == 409
    assert env.cursor.executed == []


def test_lost_race_reports_final_state_not_409(env):
    env.cursor = FakeCursor(rowcount=0)
    out = fs.process_sandbox_callback(cb())
    assert out["message"] == "Already processed"
    assert env.fee_calls == [] and env.logs == [] and env.notes == []


# ----------------------------------------------------------------- secret
def test_no_secret_means_callbacks_are_disabled(env, monkeypatch):
    monkeypatch.setattr(fs.settings, "SANDBOX_CALLBACK_SECRET", "", raising=False)
    # fail closed: without SANDBOX_CALLBACK_SECRET nothing can mark a payment PAID (dev mode included)
    assert code_of(fs.process_sandbox_callback, cb()) == 403
    assert code_of(fs.process_sandbox_callback, cb(signature="anything")) == 403
    assert not env.fee_calls


def test_secret_from_settings_requires_matching_signature(env, monkeypatch):
    monkeypatch.setattr(fs.settings, "SANDBOX_CALLBACK_SECRET", "s3cret", raising=False)
    assert code_of(fs.process_sandbox_callback, cb()) == 401
    assert code_of(fs.process_sandbox_callback, cb(signature="wrong")) == 401
    assert fs.process_sandbox_callback(cb(signature="s3cret"))["payment_status"] == "PAID"


def test_secret_from_env_fallback(env, monkeypatch):
    monkeypatch.setattr(fs.settings, "SANDBOX_CALLBACK_SECRET", "", raising=False)   # settings empty -> env is used
    monkeypatch.setenv("SANDBOX_CALLBACK_SECRET", "envsecret")
    assert code_of(fs.process_sandbox_callback, cb(signature="nope")) == 401
    assert fs.process_sandbox_callback(cb(signature="envsecret"))["payment_status"] == "PAID"


# ----------------------------------------------------------------- sessions
@pytest.mark.parametrize("old,new,ok", [
    ("SCHEDULED", "ONGOING", True), ("SCHEDULED", "COMPLETED", True), ("SCHEDULED", "CANCELLED", True),
    ("ONGOING", "COMPLETED", True), ("ONGOING", "CANCELLED", True), ("CANCELLED", "CANCELLED", True),
    ("CANCELLED", "SCHEDULED", False), ("CANCELLED", "COMPLETED", False),
    ("COMPLETED", "CANCELLED", False), ("COMPLETED", "SCHEDULED", False), ("ONGOING", "SCHEDULED", False),
])
def test_session_transitions(old, new, ok):
    if ok:
        ac._check_session_transition(old, new)
    else:
        assert code_of(ac._check_session_transition, old, new) == 409


def test_session_transition_ignores_missing_status():
    ac._check_session_transition("CANCELLED", None)


def test_update_session_blocks_reviving_cancelled(monkeypatch):
    row = {"session_id": 5, "branch_id": 1, "status": "CANCELLED", "start_time": "09:00:00", "end_time": "10:00:00"}
    monkeypatch.setattr(ac, "execute_query", lambda *a, **k: row)
    monkeypatch.setattr(ac, "enforce_branch_access", lambda *a, **k: None)
    monkeypatch.setattr(ac, "execute_write", lambda *a, **k: pytest.fail("must not write"))
    user = SimpleNamespace(role="OWNER", user_id=1)
    assert code_of(ac.update_session, 5, {"status": "SCHEDULED"}, user) == 409


# ----------------------------------------------------------------- DB SSL
def test_ssl_off_by_default(monkeypatch):
    monkeypatch.setattr(database.settings, "DB_SSL", False, raising=False)
    assert database._ssl_options() == {}


def test_ssl_on_without_ca_encrypts_but_does_not_verify(monkeypatch):
    monkeypatch.setattr(database.settings, "DB_SSL", True, raising=False)
    monkeypatch.setattr(database.settings, "SSL_CA", None, raising=False)
    assert database._ssl_options() == {"ssl_disabled": False}


def test_ssl_with_ca_verifies_cert(monkeypatch, tmp_path):
    ca = tmp_path / "ca.pem"
    ca.write_text("dummy")
    monkeypatch.setattr(database.settings, "DB_SSL", True, raising=False)
    monkeypatch.setattr(database.settings, "SSL_CA", str(ca), raising=False)
    opts = database._ssl_options()
    assert opts["ssl_ca"] == str(ca) and opts["ssl_verify_cert"] is True and opts["ssl_disabled"] is False


def test_ssl_missing_ca_file_fails_fast(monkeypatch, tmp_path):
    monkeypatch.setattr(database.settings, "DB_SSL", True, raising=False)
    monkeypatch.setattr(database.settings, "SSL_CA", str(tmp_path / "nope.pem"), raising=False)
    with pytest.raises(RuntimeError):
        database._ssl_options()
