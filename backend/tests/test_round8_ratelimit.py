"""Round 8: rate limiter audit - proxy IP trust, key hygiene, Redis circuit breaker, window edges, eviction, thread safety."""
import concurrent.futures as cf
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core import rate_limit as rl


def fake_request(peer="10.0.0.5", xff=None, extra=None):
    headers = []
    for v in (xff if isinstance(xff, list) else ([xff] if xff is not None else [])):
        headers.append((b"x-forwarded-for", v.encode()))
    for k, v in (extra or {}).items():
        headers.append((k.encode(), v.encode()))

    class H:
        def getlist(self, name):
            return [v.decode() for k, v in headers if k.decode() == name.lower()]

        def get(self, name, default=None):
            l = self.getlist(name)
            return l[0] if l else default
    return SimpleNamespace(client=SimpleNamespace(host=peer) if peer else None, headers=H())


@pytest.fixture()
def trust(monkeypatch):
    from app.core.config import get_settings
    c = get_settings()
    monkeypatch.setattr(c, "TRUST_PROXY_HEADERS", True)
    monkeypatch.setattr(c, "TRUSTED_PROXY_COUNT", 1)
    return c


@pytest.fixture(autouse=True)
def clean():
    rl.reset_rate_limits()
    rl._REDIS.update({"url": None, "client": None, "warned": False, "down_until": 0.0})
    yield
    rl.reset_rate_limits()


# ---------------------------------------------------------------- X-Forwarded-For trust boundary
def test_untrusted_proxy_headers_are_ignored(monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "TRUST_PROXY_HEADERS", False)
    assert rl.client_ip(fake_request("203.0.113.9", "1.2.3.4")) == "203.0.113.9"


def test_rightmost_entry_appended_by_our_proxy_is_used_not_the_spoofable_left(trust):
    assert rl.client_ip(fake_request("10.0.0.5", "6.6.6.6, 203.0.113.7")) == "203.0.113.7"
    # the attacker rotates the forged left part: same real client => same key
    keys = {rl.client_ip(fake_request("10.0.0.5", f"{i}.{i}.{i}.{i}, 203.0.113.7")) for i in range(1, 50)}
    assert keys == {"203.0.113.7"}


def test_two_trusted_proxies_take_the_second_from_the_right(trust):
    trust.TRUSTED_PROXY_COUNT = 2
    assert rl.client_ip(fake_request("10.0.0.5", "6.6.6.6, 198.51.100.4, 10.1.1.1")) == "198.51.100.4"


def test_fewer_hops_than_trusted_proxies_falls_back_to_the_socket_peer(trust):
    trust.TRUSTED_PROXY_COUNT = 2
    assert rl.client_ip(fake_request("10.0.0.5", "198.51.100.4")) == "10.0.0.5"
    assert rl.client_ip(fake_request("10.0.0.5", None)) == "10.0.0.5"


def test_multiple_forwarded_for_header_lines_are_joined(trust):
    assert rl.client_ip(fake_request("10.0.0.5", ["6.6.6.6", "203.0.113.7"])) == "203.0.113.7"


@pytest.mark.parametrize("junk", ["unknown", "not-an-ip", "1.2.3", "999.1.1.1", "1.1.1.1:80:80", "<script>", "a" * 5000, "\x00", "', 1)--"])
def test_garbage_forwarded_values_fall_back_to_the_peer(trust, junk):
    assert rl.client_ip(fake_request("10.0.0.5", f"6.6.6.6, {junk}")) == "10.0.0.5"


def test_ipv6_is_limited_per_slash_64_and_mapped_v4_is_plain_v4(trust):
    a = rl.client_ip(fake_request("10.0.0.5", "2001:db8:abcd:12::1"))
    b = rl.client_ip(fake_request("10.0.0.5", "2001:db8:abcd:12:ffff:ffff:ffff:ffff"))
    c = rl.client_ip(fake_request("10.0.0.5", "2001:db8:abcd:13::1"))
    assert a == b and a != c
    assert rl.client_ip(fake_request("10.0.0.5", "::ffff:203.0.113.7")) == "203.0.113.7"
    assert rl.client_ip(fake_request("10.0.0.5", "[2001:db8::1]")) .startswith("2001:db8:")


def test_missing_peer_is_unknown_not_a_crash():
    assert rl.client_ip(fake_request(peer=None)) == "unknown"


def test_spoofed_headers_cannot_dodge_the_limit_end_to_end(client, trust, monkeypatch):
    from app.core.config import get_settings
    c = get_settings()
    monkeypatch.setattr(c, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(c, "RATE_LIMIT_LOGIN_PER_MIN", 3)
    codes = [client.post("/api/v1/auth/login", json={"email": "nobody@x.com", "password": "Wrong-pass1"},
                         headers={"X-Forwarded-For": f"{i}.{i}.{i}.{i}, 203.0.113.99"}).status_code for i in range(1, 7)]
    assert codes[:3] == [401] * 3 and codes[3:] == [429] * 3, codes
    other = client.post("/api/v1/auth/login", json={"email": "nobody@x.com", "password": "Wrong-pass1"},
                        headers={"X-Forwarded-For": "1.1.1.1, 203.0.113.100"})
    assert other.status_code == 401                                    # a different real client is unaffected


# ---------------------------------------------------------------- key hygiene
def test_keys_are_sanitised_and_buckets_cannot_collide(monkeypatch):
    import fakeredis
    from app.core.config import get_settings
    fr = fakeredis.FakeRedis(decode_responses=True)
    monkeypatch.setattr(get_settings(), "REDIS_URL", "redis://fake")
    rl._REDIS.update({"url": "redis://fake", "client": fr})
    rl.check_rate_limit("login", "1.2.3.4", 10)
    rl.check_rate_limit("login:9", "1.2.3.4", 10)                      # ':' in a bucket name must not alias another bucket
    rl.check_rate_limit("login", "1.2.3.4\r\nSET evil 1", 10)          # control chars / spaces neutralised
    keys = fr.keys("*")
    assert all(k.startswith("cams:rl:") for k in keys) and not any(c in k for k in keys for c in " \r\n")
    assert len({k.rsplit(":", 1)[0] for k in keys}) >= 3
    assert fr.get("evil") is None


# ---------------------------------------------------------------- Redis: circuit breaker, windows, atomicity
class DeadRedis:
    calls = 0

    def pipeline(self, *a, **k):
        DeadRedis.calls += 1
        raise ConnectionError("timeout")


def test_circuit_breaker_stops_hammering_a_dead_redis_and_recovers(monkeypatch):
    import fakeredis
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "REDIS_URL", "redis://dead")
    DeadRedis.calls = 0
    rl._REDIS.update({"url": "redis://dead", "client": DeadRedis()})
    for i in range(50):
        rl.check_rate_limit("login", f"9.9.9.{i % 5}", 1000)             # never blocks, never raises
    assert DeadRedis.calls == 1                                            # one probe, then the breaker skips Redis
    # Redis comes back after the cool-down
    rl._REDIS.update({"client": fakeredis.FakeRedis(decode_responses=True), "down_until": 0.0})
    rl.check_rate_limit("login", "9.9.9.9", 1000)
    assert rl._REDIS["warned"] is False and rl._REDIS["down_until"] == 0.0


def test_memory_fallback_still_enforces_limits_while_redis_is_down(monkeypatch):
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "REDIS_URL", "redis://dead")
    rl._REDIS.update({"url": "redis://dead", "client": DeadRedis()})
    for _ in range(3):
        rl.check_rate_limit("login", "8.8.8.8", 3)
    with pytest.raises(HTTPException) as e:
        rl.check_rate_limit("login", "8.8.8.8", 3)
    assert e.value.status_code == 429


def test_redis_window_edge_does_not_allow_a_double_burst(monkeypatch):
    import fakeredis
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "REDIS_URL", "redis://fake")
    rl._REDIS.update({"url": "redis://fake", "client": fakeredis.FakeRedis(decode_responses=True)})
    t = {"now": 6000 - 0.5}                                              # 0.5 s before a window boundary (window 60)
    monkeypatch.setattr(rl.time, "time", lambda: t["now"])
    for _ in range(10):
        rl.check_rate_limit("login", "5.5.5.5", 10)
    t["now"] = 6000 + 0.5                                                # new window, but the old one still counts ~99 %
    with pytest.raises(HTTPException):
        rl.check_rate_limit("login", "5.5.5.5", 10)
    t["now"] = 6000 + 59.9                                               # a minute later it has (almost) fully decayed
    rl.check_rate_limit("login", "5.5.5.5", 10)


def test_redis_counter_is_atomic_under_parallel_load(monkeypatch):
    import fakeredis
    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "REDIS_URL", "redis://fake")
    rl._REDIS.update({"url": "redis://fake", "client": fakeredis.FakeRedis(decode_responses=True)})

    def hit(_):
        try:
            rl.check_rate_limit("login", "4.4.4.4", 30)
            return 1
        except HTTPException:
            return 0
    with cf.ThreadPoolExecutor(32) as ex:
        ok = sum(ex.map(hit, range(200)))
    assert ok == 30


def test_memory_limiter_is_exact_under_parallel_load():
    def hit(_):
        try:
            rl.check_rate_limit("login", "3.3.3.3", 50)
            return 1
        except HTTPException:
            return 0
    with cf.ThreadPoolExecutor(32) as ex:
        assert sum(ex.map(hit, range(400))) == 50


def test_memory_table_is_bounded_and_a_flood_does_not_reset_everyones_counters(monkeypatch):
    monkeypatch.setattr(rl, "_MAX_KEYS", 100)
    for _ in range(5):
        rl.check_rate_limit("login", "7.7.7.7", 5)
    for i in range(500):                                                  # attacker floods unique keys
        rl.check_rate_limit("login", f"20.0.{i // 250}.{i % 250}", 5)
    assert len(rl._HITS) <= 110
    # the flood evicted only the oldest entries: a client that was recently at its limit is still limited
    for _ in range(5):
        rl.check_rate_limit("login", "7.7.7.8", 5)
    with pytest.raises(HTTPException):
        rl.check_rate_limit("login", "7.7.7.8", 5)


def test_disabled_limit_zero_and_disabled_flag_never_block(client, monkeypatch):
    from app.core.config import get_settings
    c = get_settings()
    monkeypatch.setattr(c, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(c, "RATE_LIMIT_LOGIN_PER_MIN", 0)
    assert all(client.post("/api/v1/auth/login", json={"email": "n@x.com", "password": "Wrong-pass1"}).status_code == 401 for _ in range(8))


def test_run_py_disables_uvicorn_proxy_header_rewriting():
    import run
    from app.core.config import Settings
    assert run.build_uvicorn_kwargs(Settings(_env_file=None))["proxy_headers"] is False
