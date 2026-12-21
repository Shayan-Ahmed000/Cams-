"""
Schema-driven robustness test: every POST/PUT/PATCH/DELETE route must answer malformed,
negative, oversized or non-existent-id input with a clean 4xx - never an unhandled 500.

It reads the app's own OpenAPI schema, so new endpoints are covered automatically.
Only non-existent ids (999999 / 0) are used, so seeded data is never modified.
Login/registration/password-reset routes are skipped (lockout / rate-limit side effects).
"""
import itertools

import pytest

from conftest import OWNER, GULSHAN, COACH

SKIP_PREFIXES = ("/api/v1/auth/",)
BIG = 10 ** 12


def _resolve(schema, spec):
    while "$ref" in schema:
        schema = spec["components"]["schemas"][schema["$ref"].split("/")[-1]]
    for key in ("anyOf", "oneOf"):
        if key in schema:  # take the first non-null branch
            for branch in schema[key]:
                if branch.get("type") != "null":
                    return _resolve(branch, spec)
    if "allOf" in schema:
        return _resolve(schema["allOf"][0], spec)
    return schema


def _value(name, schema, spec, mode):
    s = _resolve(schema, spec)
    t = s.get("type")
    if "enum" in s:
        return s["enum"][0] if mode != "wrong" else 12345
    if mode == "null":
        return None
    if mode == "wrong":
        return "abc" if t in ("integer", "number", "boolean") else ([] if t == "string" else 12345)
    is_id = name.endswith("_id") or name == "id"
    if t in ("integer", "number"):
        if is_id:
            return BIG if mode == "big" else (-1 if mode == "neg" else 999999)
        return {"neg": -1, "big": BIG}.get(mode, 0)
    if t == "boolean":
        return True
    if t == "string":
        fmt = s.get("format")
        if fmt == "date":
            return "2099-01-01"
        if fmt == "time":
            return "10:00:00"
        if fmt in ("date-time",):
            return "2099-01-01T10:00:00"
        if fmt == "email":
            return "nobody@example.com"
        return "x" * 1000 if mode == "big" else ""
    if t == "array":
        item = _value(name, s.get("items", {}), spec, mode)
        return [item] if mode != "neg" else []
    if t == "object" or "properties" in s:
        return _object(s, spec, mode)
    return None


def _object(schema, spec, mode):
    s = _resolve(schema, spec)
    return {k: _value(k, v, spec, mode) for k, v in s.get("properties", {}).items()}


def _bodies(schema, spec):
    s = _resolve(schema, spec)
    yield {}
    for mode in ("wrong", "neg", "big", "zero", "null"):
        yield _object(s, spec, mode)
    yield []            # wrong top-level type
    yield "not-json-object"


def _path(path, value):
    import re
    return re.sub(r"\{[^}]+\}", str(value), path)


def _cases(spec):
    for path, item in spec["paths"].items():
        if path.startswith(SKIP_PREFIXES):
            continue
        for method, op in item.items():
            if method.upper() not in ("POST", "PUT", "PATCH", "DELETE"):
                continue
            body_schema = (op.get("requestBody", {}).get("content", {})
                           .get("application/json", {}).get("schema"))
            bodies = list(_bodies(body_schema, spec)) if body_schema else [None]
            for pid, body in itertools.product((999999, 0, -1, BIG), bodies):
                yield method.upper(), _path(path, pid), body


@pytest.mark.parametrize("who", [OWNER, GULSHAN, COACH])
def test_write_endpoints_never_500(client, auth, who):
    from app.main import app
    spec = app.openapi()
    headers = auth(who)
    failures, sent = {}, 0
    for method, url, body in _cases(spec):
        sent += 1
        try:
            if body is None:
                r = client.request(method, url, headers=headers)
            else:
                r = client.request(method, url, headers=headers, json=body)
            status, detail = r.status_code, r.text[:160]
        except Exception as exc:  # unhandled server exception re-raised by TestClient
            status, detail = 500, f"{type(exc).__name__}: {exc}"[:160]
        if status >= 500:
            failures.setdefault((method, url), []).append(
                (status, str(body)[:80], detail))
    assert sent > 50, "fuzz generated suspiciously few requests"
    report = "\n".join(f"{m} {u}: {v[0]}" for (m, u), v in sorted(failures.items()))
    assert not failures, f"{len(failures)} endpoint(s) returned 5xx:\n{report}"


def test_roster_jersey_number_is_bounded(client, auth):
    """Regression: negative / huge jersey numbers used to hit the unsigned SMALLINT column and return 500."""
    h = auth(GULSHAN)
    for bad in (-1, 1000, BIG):
        r = client.post("/api/v1/teams/1/roster", headers=h, json={"player_id": 1, "jersey_number": bad})
        assert r.status_code == 422, (bad, r.status_code, r.text[:120])
