# CAMS - Deployment notes (read before going live)

## 0. Checklist
0. Check the database any time: `python scripts/schema_check.py` (35 tables, 8 triggers, unique `provider_ref`, foreign keys) and `python scripts/schema_check.py --parity` (database.sql == demo snapshot).
1. Database: `database.sql` (empty) + `python scripts/create_owner.py`. **Do not import the demo snapshot** (public password `Password@123`).
   If you did: `python scripts/rotate_demo_passwords.py`. With `DEBUG=false` the API refuses to start while a demo account still accepts that password.
2. Backend env (start from `backend/.env.production.example`): `DEBUG=false`, `JWT_SECRET_KEY=$(openssl rand -hex 32)`, `CORS_ORIGINS=["https://your-frontend"]`,
   `FRONTEND_URL`, MySQL credentials (`DB_SSL`/`SSL_CA` for hosted MySQL), SMTP for OTP / reset e-mails, `GOOGLE_CLIENT_ID` if you want Google sign-in.
3. Run the API with a process manager, not with auto-reload:
   `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2 --no-proxy-headers` (or `python run.py` with `HOST`/`PORT` set; it never reloads when `DEBUG=false`).
   `pip install -r requirements.lock` gives the tested dependency versions.
4. Put HTTPS in front (nginx / Caddy / the platform's proxy). The API adds HSTS when it sees HTTPS (`X-Forwarded-Proto: https`).
5. `/docs`, `/redoc`, `/openapi.json` are off when `DEBUG=false` (`ENABLE_DOCS=true` turns them back on).
6. Frontend: `VITE_API_URL=https://your-api/api/v1 npm run build`, upload `dist/`, and keep the header config of your host (section 2).
7. Rotate the Gmail App Password if it was ever shared; never commit `.env`.

## 1. Rate limiting (one worker, many workers, many servers)
Per client IP: login/google 20 per minute, register 10, forgot-password and resend 5, reset 10, verify-email 10 (`RATE_LIMIT_*` in `.env`, `0` disables a bucket,
`RATE_LIMIT_ENABLED=false` disables all). It complements the per-account lockout (5 bad passwords -> 15 min).
- **`REDIS_URL` set** (e.g. `redis://127.0.0.1:6379/0`): counters live in Redis (fixed 60 s window, `INCR`+`EXPIRE`), so the limit is **exact across all workers and servers**.
  If Redis goes down the limiter logs one warning and falls back to the in-memory limiter, so logins keep working (fail-open to per-process limits).
- **`REDIS_URL` empty:** in-memory sliding window **per worker process**. Single node, one worker: exact. Single node with N workers: the effective limit can be up to N x the setting - either run
  one worker, set `REDIS_URL`, or add nginx `limit_req` in front. The start-up log warns about this when `DEBUG=false`.
- Behind a reverse proxy set `TRUST_PROXY_HEADERS=true` so the real client IP (X-Forwarded-For) is used - **never** enable it without a proxy, clients could fake the header.
- Install Redis on Ubuntu: `sudo apt install redis-server` (bind to 127.0.0.1, keep it off the internet). `pip install -r requirements.lock` already contains the `redis` client.
Example nginx: `limit_req_zone $binary_remote_addr zone=auth:10m rate=30r/m;` and `location /api/v1/auth/ { limit_req zone=auth burst=10 nodelay; proxy_pass http://127.0.0.1:8000; }`.

## 2. Security headers on the frontend host
The API already sends `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `X-XSS-Protection: 0`, `Permissions-Policy`. The static frontend host needs them too:
- **Netlify / Cloudflare Pages:** `frontend/public/_headers` is copied into `dist/` by `npm run build`.
- **Vercel:** `frontend/vercel.json` (also contains the SPA rewrite).
- **nginx:**
```nginx
server {
  root /var/www/cams/dist;
  location / { try_files $uri /index.html; }
  location /assets/ { add_header Cache-Control "public, max-age=31536000, immutable"; }
  add_header X-Content-Type-Options "nosniff" always;
  add_header X-Frame-Options "DENY" always;
  add_header Referrer-Policy "strict-origin-when-cross-origin" always;
  add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;
  add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
  add_header Content-Security-Policy "default-src 'self'; script-src 'self' https://accounts.google.com; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://accounts.google.com; font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https:; connect-src 'self' https:; frame-src https://accounts.google.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'; object-src 'none'" always;
}
```
The CSP allows Google Sign-In and Google Fonts. `connect-src 'self' https:` is deliberately loose so a cross-origin API works out of the box: **tighten it to your API origin** (`connect-src 'self' https://api.example.com https://accounts.google.com`). Test the login page and Google button after changing it.

## 3. Token storage: HttpOnly cookies (default) and the token fallback
**Default - cookie mode (`AUTH_COOKIES=true` in the API, nothing to set in the frontend):**
- Login / Google login / refresh set two **HttpOnly** cookies: `cams_access_token` (Path `/api/v1`) and `cams_refresh_token` (Path `/api/v1/auth`), `SameSite=Lax` by default, `Secure` when `DEBUG=false`.
  The SPA never sees either token and stores nothing secret: only a harmless `cams_session=1` hint in `localStorage` (so public visitors make no pointless calls) and the CSRF token in memory.
- **CSRF protection:** every POST/PUT/PATCH/DELETE authenticated only by the access cookie must send `X-CSRF-Token` = HMAC of the access cookie (returned by login/refresh and `GET /auth/csrf`).
  `/auth/refresh` and `/auth/logout` need the header `X-Requested-With: CAMS` (a cross-site form cannot send it). An `Origin` that is not in `CORS_ORIGINS` is rejected. A request that carries
  an `Authorization: Bearer` header is not cookie-authenticated and needs no CSRF token (API clients, Postman). Provider webhooks (`/payments/callback/*`) are signature-authenticated and exempt.
- **Refresh:** the browser client refreshes once on a 401 (parallel 401s share one refresh) and retries. Refresh tokens rotate on every use; the rotation is atomic, so a replayed or parallel-used token is rejected (401).
- **Sessions and logout (v5):** every login creates a session id (`family_id` on `refresh_tokens`, claim `sid` in the access JWT). Each request checks that the session still has an unrevoked, unexpired refresh row, so **logout, password reset, user deactivation and `revoke_all_sessions(user_id)` end the access token immediately** (401 "Session ended"), even a copied one. Refresh rotation keeps the same session id. Access tokens live `ACCESS_TOKEN_EXPIRE_MINUTES` (default **15**, allowed 1-120; production start-up refuses > 60). Tokens without `sid` (issued before v5) are rejected: users sign in once after the upgrade. Cost: one indexed lookup per authenticated request. Hook for admins/support: call `auth_service.revoke_all_sessions(user_id)` (e.g. from a script) to sign a user out everywhere.
- **Same-site requirement.** Cookies are only sent when the SPA and API are on the same *site*: `localhost` + `localhost` (any ports), or `app.example.com` + `api.example.com`. `localhost` and `127.0.0.1` are different sites - use one name consistently.
  In development the Vite proxy (`/api` -> `127.0.0.1:8000`) keeps everything same-origin, so no setup is needed. For different registrable domains (e.g. `*.vercel.app` + `*.onrender.com`) cookies need `COOKIE_SAMESITE=none` and HTTPS, and many browsers block such third-party cookies:
  use one parent domain, or the fallback below. Safari does not store `Secure` cookies for plain `http://localhost`; run `DEBUG=true` locally.
- Set `COOKIE_DOMAIN=.example.com` only if the API and SPA use different sub-domains.

**Fallback - token mode (explicit opt-in):** build the frontend with `VITE_AUTH_MODE=token`. Tokens are then kept in `localStorage` and sent as `Authorization: Bearer` (the old behaviour, same API, no CSRF needed).
It is less safe against XSS and exists only for deployments that cannot share a site. Both modes are covered by automated tests (`src/utils/authSession.test.js`, `tests/test_round6_security.py`).
Mitigations that apply to both: React escaping, no `dangerouslySetInnerHTML`/`eval` anywhere (enforced by `src/test/links.test.js`), a CSP on the frontend host, 15-minute access tokens with server-side session revocation, hashed + rotating refresh tokens.
Set `AUTH_COOKIES=false` on the API to turn cookies off completely (then the frontend must be built with `VITE_AUTH_MODE=token`).

## 4. Online payments (sandbox) - what is guaranteed
- **Callback authentication:** the sandbox callback is **refused (403) in every mode (dev included) unless `SANDBOX_CALLBACK_SECRET` is set**. (The Fees page demo button uses the authenticated `POST /finance/payments/simulate-sandbox`, which only exists while `DEBUG=true`.) The signature is `hex(HMAC-SHA256(secret, "transaction_ref|provider_ref|STATUS|amount"))`
  (header `X-Sandbox-Signature` or body field `signature`), so a captured callback cannot be re-used for another payment or amount; the plain shared secret is still accepted for the simple demo.
  Replays are idempotent ("Already processed", 200) and never apply a payment twice.
- Initiating an Easypaisa / JazzCash payment locks the fee row and counts other live PENDING online payments as reserved, so parallel initiations cannot exceed the balance.
- A SUCCESS callback locks the fee row again; if the fee was settled meanwhile (e.g. by cash) the payment is marked FAILED with a note "return the money to the payer" instead of overpaying the fee.
- PENDING online payments older than `ONLINE_PAYMENT_EXPIRE_MINUTES` (30) are cancelled automatically (on the next initiation / payments list). A provider SUCCESS that arrives after that is answered "Already processed" and must be reconciled manually.
- `payments.provider_ref` is UNIQUE in the database (a parallel duplicate gets 409, only one payment keeps the reference).
- **Gateway layer (v5):** `app/services/payment_gateways/` defines `PaymentGateway` (`verify_callback`, `initiate`, `query_status`). `SandboxGateway` is the only built-in adapter and carries the sandbox guard (no secret + `DEBUG=false` = 403).
  A real provider is a subclass registered with `register_gateway("EASYPAISA", MyGateway())` at start-up; set `PAYMENT_GATEWAY_MODE=live` so an online payment is **refused (503, nothing written)** instead of silently simulated when no real adapter is registered. Real Easypaisa / JazzCash still needs merchant keys and their webhook format - not testable here.
- **Reconciliation (v5):** `python scripts/reconcile_payments.py [--fix] [--query-gateway] [--json]` (run hourly from cron / Task Scheduler) and the OWNER-only read-only `GET /api/v1/finance/payment-integrity`. It reports stale PENDING online payments, fee `amount_paid` that differs from PAID payments minus PROCESSED refunds, PAID online payments without `provider_ref`, wrong REFUNDED states, overpaid fees, orders PAID without a payment, COD delivered but not collected, provider-SUCCESS-but-local-PENDING (with `--query-gateway`) and **late provider SUCCESS after expiry** (callback is recorded as `ONLINE_PAYMENT_LATE_SUCCESS`). `--fix` only expires stale pending payments and recomputes fee totals from the ledger; everything involving money received stays a human decision. Back up before `--fix`. On the demo data it reports 2 expected errors (two seeded PAID Easypaisa/JazzCash rows have no `provider_ref`); a real database should report none.

## 5. Start-up refusals (DEBUG=false)
The API will not start when: `JWT_SECRET_KEY` is shorter than 32 chars, a placeholder (contains change-me / secret / password / ...), or low-variety; `CORS_ORIGINS` is empty or `*`;
`MYSQL_PASSWORD` is empty/default for a non-local DB host; `COOKIE_SAMESITE=none` without secure cookies; or any demo account still accepts `Password@123` (`ALLOW_DEMO_CREDENTIALS=true` is the explicit opt-out).
Warnings (it still starts): remote DB without `DB_SSL`, `DB_SSL` without `SSL_CA` (encrypted, certificate not verified), no `REDIS_URL`, plain `http://` CORS origin, empty `SANDBOX_CALLBACK_SECRET`.
`DB_SSL=true` + `SSL_CA=/path/ca.pem` gives verified TLS to hosted MySQL.

## 5b. Rate limiting behind a proxy (v5)
`TRUST_PROXY_HEADERS=false` (default): the client IP is the socket peer. Behind nginx/a load balancer set `TRUST_PROXY_HEADERS=true` and `TRUSTED_PROXY_COUNT=<number of proxies you control>` (default 1): the client is the Nth entry **from the right** of `X-Forwarded-For`, so anything a caller prepends is ignored.
Too few hops, an invalid IP or a missing header falls back to the socket peer. IPv6 clients are limited per /64. Redis uses a two-window weighted sliding counter (atomic INCR, keys are sanitised); if Redis is down the limiter falls back to in-memory for `RATE_LIMIT_REDIS_COOLDOWN` seconds (default 10) before retrying, so an outage costs no latency per request. Without `REDIS_URL` limits are per worker process. **Always start uvicorn with `--no-proxy-headers`** (`run.py` does): uvicorn's own proxy-header handling would otherwise replace the client address from `X-Forwarded-For` whenever the peer is 127.0.0.1 (found in the v5 live test: a spoofed header gave every request a fresh rate-limit bucket), bypassing `TRUSTED_PROXY_COUNT`.

## 6. Schema upgrades
There is no ORM migration framework; instead `database/migrations/` + `python scripts/migrate.py status | baseline | up --i-have-a-backup` (checksummed, ordered, idempotent, refuses to run without the backup flag; `up --dry-run` lists what would run; files containing DROP/TRUNCATE/DELETE-without-WHERE/MODIFY/RENAME are blocked unless `--allow-destructive`; a failed file is not recorded and stops the run - MySQL cannot roll back DDL, so the backup is your rollback).
Details: `database/migrations/README.md`. A fresh install from `database.sql` runs `migrate.py baseline` once. `database.sql` itself starts with a destructive-script warning - it DROPs the database.
