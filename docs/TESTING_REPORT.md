# CAMS manual testing report

Tested by running the real app (FastAPI + MySQL 8 + Vite) and driving it with a real browser (Playwright/Chromium)
and direct API calls, checking MySQL after actions.

## Automated-by-hand workflow suite (API, 126 checks, all passing)
Auth (bad password, unknown email), branches (owner only, duplicate code 409), players (validation, duplicates, cross-branch 403,
status change, staff-created player can log in), parents, coaches, teams (duplicate name, roster add/remove, team-full, cross-branch),
training sessions (time validation, attendance mark + correction + audit history), ground bookings (overlap 409, past date 422,
cancel), trials (public apply, duplicate, blank phone, evaluate, convert, convert twice blocked), fees (assign, duplicate, overpay,
cash pending -> confirm -> PARTIAL, receipt, parent/player isolation), refunds (over-refund blocked, accountant cannot approve,
manager approves, fee balance recalculated), online payment sandbox (amount mismatch, idempotent callback), orders (stock,
ownership), reconciliation, full 1-over match (toss, validation errors, undo, innings 2, chase ends match + result text), stats,
audit-log permissions.

## UI tour, all 6 roles x all dashboard routes (no console/page/HTTP errors)
Owner, Branch Manager, Coach, Accountant, Player, Parent. Role route guard verified: a Player opening /dashboard/coaches,
/finance or /inventory by URL is redirected to /dashboard. Mobile (390px): no horizontal overflow on any page for any role.

## UI forms tested in the browser (with MySQL verification)
Add Coach, Create Team, roster add (201 + row), Add Branch (owner), Schedule Session, attendance + correction history, Book Ground
(overlap/past-date errors shown), cancel booking, Assign Fee, Cash Payment (overpay rejected), Confirm Cash, Receipt modal, Refund
request/approve/reject, Collect COD, Add Inventory (low-stock badge), Parent Pay Online + sandbox success, Schedule Match, Toss,
full ball-by-ball scoring incl. wide/no-ball/wicket/undo, chase completion and result.

## Email verification + Google (added in round 2)
- 43/43 checks: Branch Manager, Accountant, Coach, Player, Parent and self-signup accounts are blocked at login until the OTP is
  verified (wrong code rejected, correct code verifies, login then works). Manager cannot create managers or other-branch staff; coach cannot create staff.
- Browser: login -> "Verify your email" panel -> wrong code stays, correct code opens the dashboard. Owner adds a manager from the new Staff page.
- Google button is enabled; clicking it shows setup steps when no Client ID is configured.
- Google backend logic tested with a MOCKED Google token (new user -> PLAYER, existing manager keeps role, unverified email / wrong issuer / wrong audience rejected).
  A branchless Google player opens all dashboards with no errors.

## NOT tested / limitations
- The real Google popup and real token (needs your Client ID + internet); real SMTP email delivery (needs SMTP details).
- Real Google sign-in (needs a Google Client ID + internet; the button shows a clear "needs GOOGLE_CLIENT_ID" message otherwise).
- All-out (10 wickets) and tied-match flows; failed/cancelled sandbox payment callbacks from the UI; printing receipts;
  a parent with several children in the Pay Online flow; real SMS/email delivery (not configured).
- Edit Branch form, trial Accept/Reject buttons clicked through the browser were verified through the API workflow and code, but
  the Edit Branch form itself was only opened, not submitted.


---
## Round 4 (v2) and Round 5 (v3) - automated results
| Check | Round 3 / v2 | Round 5 / v3 |
|---|---|---|
| Backend pytest (MySQL 8.0.46) | 181 passed | **210 passed** (+29 in `tests/test_round5_hardening.py`) |
| Frontend tests (Vitest) | none | **19 passed** (Navbar single bell, NotificationBell, Overview gating, lazy App, header files) |
| `npm run build` | OK, one chunk > 500 kB warning | OK, no warning (entry ~88 kB, largest chunk ~164 kB) |
| Tables / triggers | 35 / 8 | 35 / 8 (`provider_ref` UNIQUE in both SQL files) |

Round 4 covered: confirm-cash row lock, security headers middleware, `DEBUG=false` default, Accountant Overview 403 gating, NotificationBell + mark-read endpoints.
Round 5 covered: online-payment race + reservation + expiry + UNIQUE `provider_ref`, rate limiting, demo-credential start-up guard + rotate/create-owner scripts, `/docs` toggle, `run.py` env config, optional HttpOnly cookie, bell double mount, route lazy loading, font fallbacks, frontend tests, `requirements.lock`.
Mutation checks: the new race tests fail against v2 `finance_service`; the Navbar test fails against v2 `Navbar.jsx`; the Overview test fails against the original `Overview.jsx`.
Still manual: real SMTP/OTP, real Google Sign-In, real Easypaisa/JazzCash, hosted-MySQL SSL, real-phone check.

## Round 6 (v4) - automated + runtime results
| Check | v3 | v4 |
|---|---|---|
| Backend pytest | 210 passed | **277 passed, 0 failed, 0 skipped** |
| Frontend Vitest | 19 passed | **58 passed** (11 files) |
| `npm run build` | OK | OK (entry ~88 kB, largest chunk 164 kB, no warning) |
| Tables / triggers | 35 / 8 | 35 / 8; `database.sql` == snapshot (parity check) |

New backend test files: `test_round6_security.py` (cookie auth, CSRF, origin check, refresh rotation + parallel refresh, logout revocation, JWT alg=none / tampered / expired, SQLi strings, CORS, lockout,
Redis limiter on login/register/forgot/reset incl. shared counters, TTL and outage fallback, callback signature / replay), `test_round6_concurrency.py` (14 race tests with real threads: refunds, COD, stock, cancel-vs-collect,
trial conversion, roster, parallel scoring, undo) and `test_round7_db.py` (start-up guard, TLS options, 35/8/FK/index/orphan/DECIMAL audit, snapshot parity, migrations).
Mutation proof: against the v3 services the race tests fail (7 of 14 fail deterministically).
Runtime probes (live server, DEBUG=false, 2 workers, Redis): 1131 fuzz requests over every write route with injected/garbage payloads -> 0 server errors (the only 503 is `/auth/google` when no Google client id is configured, by design), 0 tracebacks;
login rate limit exact across 2 workers (20 allowed, 10 x 429); unsigned callback 401; `/docs` `/redoc` `/openapi.json` 404; security headers present; CORS only for the configured origin.
Browser (Chromium, 6 roles x desktop + mobile, 12 sessions): 0 JS errors, 0 console warnings, 0 unexpected 4xx/5xx on any page (Accountant Overview included), tokens only in HttpOnly cookies (nothing secret readable from JS),
session survives reload, logout clears cookies and guards the dashboard, one bell, one polling timer (1 request per minute; a dev-server StrictMode double effect shows 2 on first load, production builds make 1).
Blocked by the sandbox (verify yourself): real Gmail SMTP/OTP, real Google OAuth, real Easypaisa/JazzCash, Windows `start.ps1`, physical phone, Google Fonts CDN (blocked here - the system-font fallback is what rendered).

## Round 7 (v5) - automated + runtime results
| Check | v4 | v5 |
|---|---|---|
| Backend pytest | 277 passed | **371 passed, 0 failed, 0 skipped** |
| Frontend Vitest | 58 passed (11 files) | **78 passed** (13 files) |
| Tables / triggers / FKs | 35 / 8 / 78 | 35 / 8 / 78 (+ `refresh_tokens.family_id` and its index in both SQL files; parity OK) |
New backend tests: `test_round8_session.py` (sessions, logout, CSRF/cookie/header edge cases, token mode), `test_round8_ratelimit.py` (proxy trust, IPv6, key hygiene, Redis outage + recovery, atomicity),
`test_round8_payments.py` (gateway registry, live-mode refusal, late success, provider_ref races, reconciliation detect/repair), `test_round8_migrate.py` (destructive guard, failure handling, idempotency).
New frontend tests: `NotificationBell.edge.test.jsx`, `src/test/a11y.test.jsx` (axe-core), branch label tests in `DashboardLayout.test.jsx`.
Live checks and browser results for v5 are listed in `CAMS_v5_Signoff_Report.md`.
