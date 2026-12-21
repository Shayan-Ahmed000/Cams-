# Fixed errors
1. Owner login mismatch: canonical owner is owner@shayancricket.pk; docs/credentials updated; no fake demo owner.
2. Google sign-in "Unable to check configuration": Vite proxy used `localhost` (IPv6 ::1) while the API listens on IPv4; now 127.0.0.1.
   Backend also rejects placeholder client IDs, and the button shows a clear message when not configured.
3. Trials dashboard: queries/UI use `trial_applications`; trials convert-to-player, duplicate/blank phone, double-convert guarded.
4. database.sql failed to import on MySQL 8 (CURDATE() / FK-column CHECKs): replaced with triggers.
5. /bookings returned 500 (missing ground_id filter) and booking insert used non-existent columns.
6. Time columns returned as timedelta -> JSON errors; normalized to HH:MM:SS.
7. Branch isolation was fail-open; now fail-closed. Parents/players scoped to their own (linked) players.
8. Finance: atomic payments/refunds/COD with row locks, over-pay/over-refund blocked, reconciliation corrected, receipts scoped.
9. Scoring: roster/side validation, wide/no-ball rules, chase ends match, result text, undo (Decimal crash fixed), audit logging.
10. Duplicate branch code returned 500; now 409. overs_limit validated (1-50).
11. Frontend: role route guard, mobile navigation, mobile overflow, role-gated forms.
12. Added missing UI: coaches, teams+roster, branches, training+attendance+history, bookings, fees/cash/refunds/orders, inventory, My Fees
    pay online, match scheduling/toss/scoring panel. Existing look and layout kept (same components, colours, patterns).
13. Activity history: audit_logs written for all key actions; attendance corrections in attendance_audit.

14. Email verification: staff-created accounts were unverifiable (could never log in) - now they get an OTP and verify on the login page;
    new Staff page + /staff API to create Branch Managers and Accountants (also OTP-verified). Trial-convert accounts too.
15. Google button was a dead disabled button - now always enabled (real Google button with a Client ID, setup steps without one).

# Audit round 2 (Part A + Tasks 1-6)

## Part A
- **A1 black screens** (`/dashboard/finance`, `/dashboard/matches`): the crash could NOT be reproduced on the demo data (all roles, all
  pages open without errors). Hardened instead: a new `ErrorBoundary` around every dashboard page (shows "This page hit a problem - Try again"
  instead of a black screen, and resets when you change page) and around the whole app; list responses go through `asList()` so a
  null / object response cannot crash `.map()`; cards no longer start fully transparent; Finance and Matches have null guards.
- **A2 logins / roles**: all seeded logins verified by tests. `manager.nazimabad@shayancricket.pk` and `parent.ali@shayancricket.pk` did not
  exist in the old snapshot: now created by `scripts/ensure_demo_accounts.py` and included in the new snapshot (password `Password@123`).
  RBAC tightened: coaches can no longer read finance data or record cash payments, and can only cancel their own bookings (never rental /
  maintenance); accountants can no longer read matches, teams, grounds, bookings, sessions or the coach list; players/parents cannot read
  teams, rosters or bookings. Branch isolation re-tested for the three branch managers. Public sign-up can no longer overwrite an unverified staff
  account. Google login always counts as a verified email; new Google users are PLAYER.
- **A3 validation** (backend schemas + matching frontend checks): person names, Pakistani phone `03XXXXXXXXX`, DOB (age 5-60, not future),
  admission date, session / booking / match dates and times (not in the past, start before end, sensible length), money amounts (> 0, upper
  limit), stock / quantities, team Max Players 11-30 (was accepting 1), password (8+ with a letter and a number), entity names (no `@#$%`).
  Branch dropdown in the player form was hard-coded to 1/2/3 and defaulted to Gulshan (broke DHA / Nazimabad managers): Owner now picks from the
  real branch list, managers are locked to their own branch.
- **A4 finance**: "Total Collected" was an all-time total while the reconciliation was current month and net of refunds. Both now come from the
  same reconciliation and one period selector (This month / Last 30 days / All time / Custom); the screen shows
  `Cash + Easypaisa + JazzCash + COD = Gross - Refunds = Net` and pending cash separately. Overview uses the same numbers (labelled net, all time).
  The unlinked Rs.15,700 payment is a real COD payment for equipment order #1; the payments table now has a **For** column
  ("Equipment order #1", "Fee: Monthly Fee - Under-13"). One money format `Rs.` everywhere (the Indian-rupee sign came from an icon).
  Reconciliation rejects from-date after to-date.
- **Bookings**: statuses are explained in the UI (Confirmed = slot reserved, Cancelled = slot free again, greyed out, Completed). Cancel asks for
  confirmation, managers can "Mark completed" (`POST /bookings/{id}/complete`), the past cannot be booked or cancelled.
- **Trials**: queue position shown, "Take next in queue" button, accepted vs converted explained (coaches see "waiting for the Branch Manager to convert").
- **Players search** ("A" matched everyone): short terms now match the start of a name, longer terms match name / phone / email; live search
  with a short delay and a clear "no players match" message.

## Task 1 - names
`validate_person_name()` in `backend/app/utils/validators.py` is applied to players, coaches, parents, staff, trial applications
(applicant + parent) and sign-up; the same rule (`getNameError`, `sanitizeName`) is used in the forms. Tests: `tests/test_validation.py`.

## Task 2 - wicket validation
`wicket_type` is required if and only if `is_wicket`; the dismissed player must be the striker or non-striker (only a run-out may dismiss the
non-striker); the old silent default to BOWLED was removed. Rejected deliveries return 4xx and nothing is written to `deliveries`. The scoring
screen requires "How out" and limits "Batter out" accordingly. Valid wickets and undo still work (tests/test_scoring.py).

## Task 3 - DSA wired in
`GET /trials/queue`, `POST /trials/queue/next`, `GET /players/lookup`, `GET /players/search`, `GET /training/sessions/{id}/rotation`,
a "DSA tools" page and `docs/DSA_USAGE.md`. Unit tests for every DSA module.

## Task 4 - tests
`cd backend && python -m pytest tests` (separate `cams_test` database, `with TestClient(app)`): 122 tests at that time (see "Hardening rounds 1-3" for the current count) - logins for all roles, validation, duplicate
emails in any case, role / branch isolation, email OTP (unverified blocked, wrong code, 5-attempt lock, correct code), Google paths with a mocked
token check, scoring + wicket rules + undo, fees / cash / reconciliation / refunds, ground double-booking (overlap rejected, back-to-back allowed),
booking lifecycle, DSA modules and endpoints.

## Task 5 - email without SMTP
DEBUG=true: dev code preview as before. DEBUG=false and no SMTP: clear message and the Owner's audit-logged **Mark verified** button
(`POST /users/{id}/mark-email-verified`). See `docs/GOOGLE_AND_EMAIL_SETUP.md`.

## Task 6 - cleanup
pyflakes is clean (shadowed `status` parameters renamed, unused variables / imports removed). One-off scripts moved to `backend/scripts/`
(`fix_trials.py`, a stale code patcher, was deleted). No `.env` in the delivered zip, only `.env.example`. `database/cams_shayan_demo_snapshot.sql`
was imported on MySQL 8.0.46 (tables identical to `database.sql`, 8 triggers, 52 users) and regenerated with the two new demo accounts.

# Hardening rounds 1-3 (final review preparation)

## Round 1 (applied earlier, per project notes)
`requests` added to requirements; `start.ps1` uses `$PSScriptRoot`; `seed_demo_data.py` indentation and safety guards cleaned; sandbox callback and
password-reset / SMTP errors handled safely (dev preview only when `DEBUG`); `.gitignore`, `.env.example` / `.env.production.example`, production guard for weak `JWT_SECRET_KEY`, flexible `CORS_ORIGINS`,
`ENV_FILE` resolved from the backend folder, `run.py` reads `HOST` / `PORT`.

## Round 2
- `finance_service.process_sandbox_callback` rewritten: `provider_ref` required (max 150), status normalised, `amount` must be a positive number (400, not 500),
  signature compared with `hmac.compare_digest`; `SANDBOX_CALLBACK_SECRET` (settings, then environment) is **required** - since the release-hardening pass an empty secret means 403 in dev as well (earlier: check skipped for demos).
  Order: signature -> input -> lookup -> **replay of an already-final payment returns 200 "Already processed"** -> amount check -> duplicate `provider_ref` on another
  payment = **409** -> guarded UPDATE (a lost race re-reads and answers 200, never a false 409).
- `academy_service.update_session`: status transitions validated (SCHEDULED -> ONGOING/COMPLETED/CANCELLED, ONGOING -> COMPLETED/CANCELLED, COMPLETED and CANCELLED are final) -> 409.
- Optional MySQL TLS: `DB_SSL` (default false) and `SSL_CA` (verifies the server certificate; missing file fails fast). Documented in both `.env` examples.
- Tests: `tests/test_round2_hardening.py` (mock based, no SQL).

## Round 3
- **Notification events** (`app/services/notification_events.py`, in-app, best effort, sent after commit): payment confirmed (cash confirmed, online success, COD collected),
  payment failed / cancelled (HIGH priority), refund approved / declined (with the manager's note), trial result (ACCEPTED / REJECTED / WAITLISTED only, once per change,
  to the branch's managers and to an applicant who already has a login with the same e-mail). Recipients for payments and refunds are the player plus linked parents only.
  `GET /notifications` serves them through the min-heap priority queue (`app/dsa/notification_pq.py`): HIGH first, newest first inside a priority.
- **Input robustness**: new schema-driven test `tests/test_no_500_fuzz.py` sends empty, wrong-type, negative, zero, huge and null bodies and non-existent / negative / huge ids to every
  POST / PUT / PATCH / DELETE route (Owner, Branch Manager, Coach) and fails on any 5xx. It found one real bug: `POST /teams/{id}/roster` returned 500 for a negative or huge
  `jersey_number` (unsigned SMALLINT column); the schema now bounds it to 0-999 (422).
- **Schema**: `email_verification_codes` is now defined in `database/database.sql` and `database/cams_shayan_demo_snapshot.sql` (35 tables). The API start-up still runs
  `CREATE TABLE IF NOT EXISTS` for it, so older databases keep working. Table and column parity between the two SQL files was checked; the only difference is `BOOLEAN` vs `tinyint(1)` notation.
- Tests: `tests/test_notification_events.py` (cash / refund / online callback / replay / duplicate provider_ref / trial / failure isolation / priority order).

## Verification status
**Verified by automated tests** (MySQL 8.0.46, Python 3.13, `python -m pytest`): **371 passed, 0 failed, 0 skipped** after round 7 / v5 (277 after round 6, 210 after round 5). Frontend: `npm test` **78 passed**, `npm run build` OK (no chunk-size warning).
`python -m py_compile` is clean for every `.py` file in `backend/`. New tests fail on the previous code and pass now (online-payment races, expiry, Navbar double bell, Accountant Overview gating).
**Verified in a browser** (Chromium, 6 roles x 15 dashboard pages x desktop + mobile): no blank page, error boundary, JS error, 4xx/5xx or horizontal overflow; bell polls once.

**Needs manual / live testing before the teacher review** (cannot be proven by unit tests):
- Browser click-through of every role (Owner, Branch Manager, Coach, Accountant, Player, Parent) including the notification list after a cash confirmation, a refund decision and a trial evaluation.
- Mobile layout on a real phone or browser device mode.
- Real Google sign-in (needs your real `GOOGLE_CLIENT_ID`) and real SMTP delivery (OTP, password reset).
- Real Easypaisa / JazzCash - only the sandbox simulation exists; do not describe it as live payments.
- Parent form write-flow (parent creating / editing records through the UI).
- Load / concurrency testing (the suite is functional, not a load test).
- Deployment on Render / Railway, including `DB_SSL` / `SSL_CA` against the hosted MySQL and `DEBUG=false` start-up with a strong `JWT_SECRET_KEY`.

# Round 4 (final fixes)
- **Cash confirmation race (HIGH):** `finance_service.confirm_cash_payment` now opens its transaction first, locks the `player_fees` row with
  `SELECT ... FOR UPDATE`, checks the remaining balance under that lock, then marks the payment PAID and updates the fee. Before: the balance
  was checked outside the transaction, so 4 simultaneous confirmations of Rs.800 on a Rs.1000 fee all succeeded (Rs.3200 paid). Now exactly one succeeds
  (the others get 422) and the rejected payment stays PENDING. Tests: `tests/test_round4_hardening.py` (4 parallel confirmations, repeated 3 times;
  sequential over-pay still blocked; exact-balance payment allowed).
- **Security headers (MEDIUM):** middleware in `app/main.py` adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: strict-origin-when-cross-origin`, `X-XSS-Protection: 0`, `Permissions-Policy` (and HSTS when served over HTTPS) to every response, errors included.
  No Content-Security-Policy on purpose (Swagger UI at `/docs` loads assets from a CDN). CORS is unchanged (tested).
- **`DEBUG` default (MEDIUM):** `config.py` now defaults to `DEBUG=false`. `backend/.env.example` still sets `DEBUG=true` explicitly, with a comment, so local demos keep the OTP /
  reset preview; `.env.production.example`, README and RUN_INSTRUCTIONS describe the same behaviour. Consequence: with `DEBUG=false` the app refuses to start with a weak `JWT_SECRET_KEY`.
  A test checks the default in a fresh process and scans the docs for the old wording.
- **Accountant Overview 403s (MEDIUM):** `Overview.jsx` builds its request list per role. Accountants no longer call `/training/sessions` and `/matches`
  (both are 403 for that role); every other role keeps the same calls. Verified in a browser for all 6 roles: no 4xx/5xx responses on the Overview page.
- **Notifications UI (LOW):** new `components/NotificationBell.jsx` (bell, unread badge, dropdown list with priority + time, click to mark read, "Mark all read", refresh every 60 s)
  in the public `Navbar` (desktop and mobile, logged-in users only) and in the dashboard top bar. Backend additions needed for it:
  `GET /notifications` now also returns `unread`, plus `PATCH /notifications/{id}/read` and `POST /notifications/read-all` (own notifications only; 404 for someone else's).
- **Docs (LOW):** removed references to files that are not in the archive (`Dockerfile`, `Procfile`, `.dockerignore`, `requirements-dev.txt`, pinned versions); RUN_INSTRUCTIONS and README now
  put the demo-snapshot import first; `.gitignore` no longer hides `.env.production.example`.

# Round 5 (deployment hardening, concurrency, frontend quality)
- **Demo passwords (HIGH):** snapshot now carries a DEMO-ONLY warning header; `scripts/rotate_demo_passwords.py` (random passwords or `--deactivate`) and `scripts/create_owner.py` (clean `database.sql` install) added;
  with `DEBUG=false` the API **refuses to start** while any demo account still accepts `Password@123` (`ALLOW_DEMO_CREDENTIALS=true` only for a private test server). Files: `app/core/demo_accounts.py`, `app/main.py`, `config.py`.
- **`run.py`:** reads `HOST` (default 127.0.0.1), `PORT`, `RELOAD` (default = `DEBUG`) from settings; no hardcoded `reload=True` / `0.0.0.0`. Docs recommend `uvicorn app.main:app --host ... --port ...` for servers.
- **`/docs`, `/redoc`, `/openapi.json`:** disabled unless `DEBUG=true` or `ENABLE_DOCS=true`.
- **Online payment race (HIGH):** initiation locks the fee row and reserves live PENDING online amounts; the SUCCESS callback locks the fee row and rejects an overpay (payment -> FAILED + "return to payer" note); expiry cancels stale PENDING online payments
  (`ONLINE_PAYMENT_EXPIRE_MINUTES`, default 30); `payments.provider_ref` is UNIQUE in `database.sql`, in the snapshot and via an idempotent start-up guard (`ensure_payment_constraints`); a 1062 duplicate becomes HTTP 409.
- **Rate limiting:** per-IP sliding window on login, google, register, verify-email, resend-verification, forgot-password, reset-password (`app/core/rate_limit.py`), HTTP 429 + `Retry-After`, generous defaults, `X-Forwarded-For` only with `TRUST_PROXY_HEADERS=true`.
- **HttpOnly cookie (optional backend support, v3):** superseded in v4 - cookie auth is now the default for the SPA too (see Round 6).
- **Frontend host headers:** `frontend/public/_headers`, `frontend/vercel.json`, nginx snippet in docs/DEPLOYMENT.md (CSP allows Google Sign-In / Fonts).
- **Bell double mount:** `Navbar` mounts ONE `NotificationBell` for all screen sizes (one poll, one set of requests).
- **Code splitting + fonts:** every page is `React.lazy` (entry chunk ~88 kB, largest chunk ~164 kB, no chunk-size warning); system-font fallbacks in Tailwind, design tokens and `index.html`.
- **Frontend tests:** Vitest + Testing Library (`npm test`, 19 tests).
- **Database safety docs:** destructive-script warning at the top of `database.sql`; "no migration tool" section in `RUN_INSTRUCTIONS.md` and `DBMS_DOCUMENTATION.md`.
- **Dependencies:** `backend/requirements.lock` (tested pins).
- **Tests:** backend 210 passed (181 + 29 in `tests/test_round5_hardening.py`); the existing sandbox-callback unit test fake was extended because the callback now locks the fee row.

# Round 6 (v4: auth storage, shared rate limits, race audit, DB safety, frontend quality)
- **HttpOnly cookie auth is now the default, end to end** (`app/core/cookies.py`, `api/v1/auth.py`, `core/deps.py`, `main.py` CSRF middleware; frontend `utils/authSession.js`, `utils/api.js`, `context/AuthContext.jsx`):
  access + refresh tokens live in HttpOnly cookies, the SPA stores no token and no user object (only a `cams_session=1` hint), CSRF token (HMAC of the access cookie) in memory, `X-Requested-With`+Origin checks on refresh/logout,
  single shared refresh for parallel 401s, `VITE_AUTH_MODE=token` as the explicit tested fallback. **Refresh-token rotation is now atomic** (a replayed / parallel token gets 401; before, two parallel refreshes could both succeed).
- **Shared rate limiting:** `REDIS_URL` -> Redis counters exact across workers/servers (live-tested with 2 uvicorn workers: exactly 20 logins allowed, 10 x 429); outage falls back to in-memory; without `REDIS_URL` it stays per worker process (documented).
- **Race-condition audit - real bugs found and fixed** (each has a test that FAILS on the v3 code):
  live scoring (parallel deliveries got duplicate ball numbers and lost-update innings totals; undo used a process-local stack that could delete the wrong ball with several workers - now match row lock + DB is the source of truth),
  refund approve (could process refunds beyond the payment total; now payment row locked, compare-and-set), refund request (check + insert now one locked transaction), equipment order cancel vs COD collect (could end PAID + CANCELLED),
  trial -> player conversion (two clicks created two players; now claimed atomically and released on failure; a converted trial cannot be re-evaluated), team roster (duplicate player / over capacity / duplicate jersey under parallel adds), booking cancel vs complete (compare-and-set).
  MySQL pool now uses `FOUND_ROWS` so `rowcount` means "rows matched" and compare-and-set updates are reliable.
- **Payment callbacks:** refused (403) in every mode unless `SANDBOX_CALLBACK_SECRET` is set; HMAC-SHA256 per-callback signature (amount/status tamper-proof); replays idempotent; `provider_ref` UNIQUE. Re-audited: cash confirm, online initiate/callback, COD stock deduction - all under row locks.
- **Database:** `database.sql` and the snapshot are verified identical (619 column/index/FK/trigger/check facts); `scripts/schema_check.py` (+ `--parity`); versioned migrations (`database/migrations/`, `scripts/migrate.py`, backup flag required); every FK has a supporting index and no orphan rows; no FLOAT money columns.
- **Start-up checks (DEBUG=false):** weak/placeholder JWT secret, `*`/empty CORS, default DB password on a remote host, SameSite=None without Secure, demo passwords -> refuses to start; warnings for DB without TLS, no Redis, http origins.
- **Frontend:** label<->input association fixed in the shared `Input` (a11y bug: labels were not linked to fields); React-Router v7 future flags enabled (no console warnings); dashboard role guard tests; Login/Register form tests; link/route and XSS-sink static tests.
- **Tests:** backend 277 passed (210 + 67 new: `test_round6_security.py`, `test_round6_concurrency.py`, `test_round7_db.py`), frontend 58 passed (19 + 39 new).

# Round 7 (v5: sessions, gateway layer, reconciliation, limiter, migrations, frontend tests)
- **Session hardening:** access token 15 min by default (validated 1-120, production refuses > 60); `sid` claim + `refresh_tokens.family_id` (migration `002`, in `database.sql` and the snapshot); logout / password reset / deactivation / `revoke_all_sessions` end access tokens immediately; refresh rotation keeps the session; parallel refresh has one winner; malformed Authorization headers / cookies / CSRF tokens -> 401/403, never 500; token-mode sets no cookies and needs no CSRF.
- **Payment gateway layer + reconciliation:** `app/services/payment_gateways/` (adapter interface, sandbox adapter with guard, registry, `PAYMENT_GATEWAY_MODE=live` refuses without a real adapter and writes nothing); `app/services/reconciliation_service.py`, `scripts/reconcile_payments.py`, OWNER-only `GET /finance/payment-integrity`; late SUCCESS after expiry is now recorded. Re-audited with tests: parallel callbacks sharing a `provider_ref` (1 wins, rest 409), cash confirm vs online callback on the same fee (never overpaid), partial refunds in the ledger, COD cancel vs collect.
- **Rate limiter:** X-Forwarded-For is only read when `TRUST_PROXY_HEADERS=true`, Nth-from-right (`TRUSTED_PROXY_COUNT`), IPv6 /64 and IPv4-mapped normalised, key sanitising/length cap, Redis circuit breaker (`RATE_LIMIT_REDIS_COOLDOWN`), weighted two-window counter (no boundary burst), bounded memory fallback (evicts oldest tenth instead of clearing everything).
- **Migrations:** `migrate.py` has `--dry-run`, blocks destructive statements without `--allow-destructive`, does not record a failed file and stops the run, warns about edited files; `002` is idempotent (tested by dropping and re-running).
- **Frontend:** NotificationBell edge tests (no leaked interval or listeners after unmount, poll failure + recovery, malformed payloads, bad dates, 99+, failed mark-read re-sync, outside click / Escape), branch label isolation, axe-core accessibility tests for Login, Register, bell and the dashboard shell for 4 roles. axe found a real issue (two unlabelled `<nav>` landmarks) - fixed.
- **Tests:** backend 371 passed (277 + 94 new: `test_round8_session.py`, `test_round8_ratelimit.py`, `test_round8_payments.py`, `test_round8_migrate.py`), frontend 78 passed (58 + 20 new).

# Remaining issues / notes
- Not packaged: no `Dockerfile`, `Procfile`, `.dockerignore` or `requirements-dev.txt`. `requirements.txt` has minimum versions; `requirements.lock` pins the tested set (Python 3.13, Linux, MySQL 8.0.46).
- Without `REDIS_URL` rate limiting is per worker process (exact with one worker or with Redis, see docs/DEPLOYMENT.md). Cookie auth needs the SPA and API on the same site (or the `VITE_AUTH_MODE=token` fallback).
- Access tokens are bound to a server-side session (v5): logout / reset / deactivation end them immediately. The cost is one indexed DB lookup per request; pre-v5 tokens (no `sid`) are rejected once after upgrading.
- Dashboard form pages (Players, Finance, ...) have no per-page unit tests; the shared Input, Login, Register, auth, role/branch guards, NotificationBell, a11y (axe) and Overview are covered, and browser sweeps cover every page per role.
- A provider SUCCESS callback for an online payment that was already auto-cancelled (expired) is not applied; since v5 it is recorded and shown by `scripts/reconcile_payments.py` / `GET /finance/payment-integrity` as LATE_SUCCESS_NEEDS_REVIEW (refund the payer or re-apply by hand).
- Only the sandbox gateway exists; a real Easypaisa/JazzCash adapter must be written against the provider's documentation and merchant sandbox (interface ready, see DEPLOYMENT.md section 4).
- Real Google OAuth and real SMTP sending were NOT tested (no network access to Google / a mail server here): the Google paths are tested with a mocked token check, the OTP flow with the development preview.
- The black-screen crash could not be reproduced (see A1); the error boundary now contains any such crash to one page. If it still happens, the on-screen error text will say which component failed.
- `binary_search_range` in `dsa/binary_search.py` is a linear scan with early exit (not used by any endpoint).
- Browser sweeps are run by Playwright scripts outside the repo (not part of `npm test`).
- Notifications are in-app only (no e-mail / SMS push) and are written after the action commits; if the notifications table is unavailable the payment / refund / trial action still succeeds and the failure is only logged.
- Branch code cannot be edited after creation (API has no field for it).
- First delivery in a 1-over match: a wide/no-ball as first ball shows over "0.0" in the response (cosmetic).

# Using your existing database safely
`database/database.sql` starts with DROP DATABASE, so DO NOT run it on a database you want to keep.
- Fresh demo DB (fastest): import `database/cams_shayan_demo_snapshot.sql` - nothing else needed.
  Manual alternative: run database.sql, sample_data.sql, then `python scripts/hash_seed_passwords.py`, then `python scripts/seed_demo_data.py`.
- Existing DB: back it up first (`mysqldump`), apply only the triggers block at the end of database.sql, then
  `python scripts/set_demo_passwords.py` (touches only the demo emails) and `python scripts/seed_demo_data.py` (additive, safe to re-run).
- Never run backend/scripts/seed_demo.py (legacy, disabled).
