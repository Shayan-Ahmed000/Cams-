"""
Lightweight per-IP rate limiting for sensitive auth endpoints (no extra dependency).

* Two backends:
    - REDIS_URL set   -> shared fixed-window counters in Redis (INCR + EXPIRE): exact across all workers / servers.
                         If Redis becomes unreachable the limiter falls back to the in-memory one (fail-open to per-process
                         limits, logged once) instead of blocking logins.
    - REDIS_URL empty -> sliding window in memory, PER WORKER PROCESS (fine for one worker; with N workers the
                         effective limit is up to N x the setting).
  Either way it complements (does not replace) the per-account lockout in auth_service.
* The client IP is the socket peer (`request.client.host`). X-Forwarded-For is only used when TRUST_PROXY_HEADERS=true, and then
  the entry that your OWN proxy appended is taken: the N-th address from the RIGHT, N = TRUSTED_PROXY_COUNT (default 1).
  Anything a client puts on the left of the header is ignored, so it cannot choose its own rate-limit key. Invalid addresses,
  too few hops or a missing header fall back to the socket peer. IPv6 clients are limited per /64, IPv4-mapped IPv6 as IPv4.
* Redis uses a two-window weighted counter (no 2x burst at window edges). While Redis is unreachable a circuit breaker
  skips it for RATE_LIMIT_REDIS_COOLDOWN seconds (no 1 s connect timeout on every request) and the in-memory limiter is used.
* Limits are generous (20 logins / minute / IP by default) so a school or office behind one NAT is not blocked.
"""
import ipaddress
import logging
import re
import threading
import time
from collections import defaultdict, deque
from typing import Callable, Deque, Dict, Tuple

from fastapi import HTTPException, Request

from app.core.config import get_settings

_LOCK = threading.Lock()
_HITS: Dict[Tuple[str, str], Deque[float]] = defaultdict(deque)
_WINDOW_SECONDS = 60
_MAX_KEYS = 20000  # hard cap so the table cannot grow without bound
logger = logging.getLogger("cams.rate_limit")
_REDIS = {"url": None, "client": None, "warned": False, "down_until": 0.0}
_COOLDOWN = 10.0
_BUCKET_RE = re.compile(r"[^a-z0-9_]")
_KEY_RE = re.compile(r"[^0-9a-fA-F:.?]")


def _redis_client():
    """Return a redis client for REDIS_URL (cached), or None when not configured."""
    url = (get_settings().REDIS_URL or "").strip()
    if not url:
        return None
    if _REDIS["client"] is None or _REDIS["url"] != url:
        import redis  # imported lazily: only needed when REDIS_URL is set
        _REDIS["client"] = redis.Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1, decode_responses=True)
        _REDIS["url"] = url
    return _REDIS["client"]


def _redis_hit(client, bucket: str, ip: str, limit: int, window: int) -> None:
    now = time.time()
    slot = int(now // window)
    base = f"cams:rl:{bucket}:{ip}:"
    pipe = client.pipeline()
    pipe.incr(base + str(slot))
    pipe.expire(base + str(slot), window * 2 + 1)
    pipe.get(base + str(slot - 1))
    count, _, prev = pipe.execute()
    frac = (now % window) / window
    weighted = int(count) + float(prev or 0) * (1 - frac)      # sliding approximation: no 2x burst at the window edge
    if weighted > limit:
        retry = max(1, int(window - (now % window)) + 1)
        raise HTTPException(status_code=429, detail="Too many attempts. Please wait a minute and try again.",
                            headers={"Retry-After": str(retry)})


def _normalise_ip(raw: str):
    """Canonical rate-limit key for an address, or None when it is not a valid IP."""
    try:
        ip = ipaddress.ip_address(raw.strip().strip("[]"))
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            return str(ip.ipv4_mapped)
        return str(ipaddress.ip_network(f"{ip}/64", strict=False).network_address)  # one key per /64
    return str(ip)


def client_ip(request: Request) -> str:
    cfg = get_settings()
    peer = (request.client.host if request.client else "") or ""
    fallback = _normalise_ip(peer) or "unknown"
    if cfg.TRUST_PROXY_HEADERS:
        hops = []
        for line in request.headers.getlist("x-forwarded-for"):
            hops += [h for h in line.split(",") if h.strip()]
        n = max(1, int(cfg.TRUSTED_PROXY_COUNT))
        if len(hops) >= n:                      # fewer hops than trusted proxies => header cannot be trusted
            return _normalise_ip(hops[-n]) or fallback
    return fallback


def reset_rate_limits() -> None:
    """Forget all counters (used by tests)."""
    with _LOCK:
        _HITS.clear()


def check_rate_limit(bucket: str, ip: str, limit: int, window: int = _WINDOW_SECONDS) -> None:
    """Record one hit; raise HTTP 429 (with Retry-After) when `limit` hits in `window` seconds were exceeded."""
    bucket = _BUCKET_RE.sub("_", bucket)[:32]
    ip = _KEY_RE.sub("?", str(ip))[:48]                     # keys can only contain hex digits, ':' '.' '?'
    client = None
    if time.monotonic() >= _REDIS["down_until"]:
        try:
            client = _redis_client()
        except Exception as exc:  # bad URL / redis package missing
            logger.warning("REDIS_URL unusable (%s); using in-memory rate limiting", exc)
            _REDIS["down_until"] = time.monotonic() + _COOLDOWN
    if client is not None:
        try:
            _redis_hit(client, bucket, ip, limit, window)
            if _REDIS["warned"]:
                _REDIS["warned"] = False
                logger.warning("Redis rate limiter recovered")
            return
        except HTTPException:
            raise
        except Exception as exc:
            _REDIS["down_until"] = time.monotonic() + _COOLDOWN   # circuit breaker: skip Redis for a few seconds
            if not _REDIS["warned"]:
                _REDIS["warned"] = True
                logger.warning("Redis rate limiter unavailable (%s); falling back to in-memory limits", exc)
    now = time.monotonic()
    key = (bucket, ip)
    with _LOCK:
        if len(_HITS) > _MAX_KEYS:  # drop expired keys first, then (worst case) everything
            for k in [k for k, q in _HITS.items() if not q or now - q[-1] > window]:
                _HITS.pop(k, None)
            if len(_HITS) > _MAX_KEYS:                # evict the OLDEST tenth, never everything (a flood must not reset all counters)
                for k in list(_HITS)[: _MAX_KEYS // 10]:
                    _HITS.pop(k, None)
        q = _HITS[key]
        while q and now - q[0] > window:
            q.popleft()
        if len(q) >= limit:
            retry = max(1, int(window - (now - q[0])) + 1)
            raise HTTPException(
                status_code=429,
                detail="Too many attempts. Please wait a minute and try again.",
                headers={"Retry-After": str(retry)},
            )
        q.append(now)


def rate_limit(bucket: str, setting_name: str) -> Callable:
    """FastAPI dependency factory: `Depends(rate_limit("login", "RATE_LIMIT_LOGIN_PER_MIN"))`."""

    def _dep(request: Request) -> None:
        cfg = get_settings()
        if not cfg.RATE_LIMIT_ENABLED:
            return
        limit = int(getattr(cfg, setting_name))
        if limit > 0:
            check_rate_limit(bucket, client_ip(request), limit)

    return _dep
