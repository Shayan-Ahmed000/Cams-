# Cricket Academy Management System (CAMS)
## Shayan Cricket Academy – Karachi Multi-Branch

**Production-grade full-stack system** for a single cricket academy with multiple branches in Karachi (Gulshan-e-Iqbal, DHA Phase 6, North Nazimabad).

> **Scope:** ONE Academy • ONE Owner • Multiple Branches with strict data isolation.  
> **Not** a multi-tenant SaaS platform.

---

## Technology Stack

| Layer        | Technology                                      |
|--------------|-------------------------------------------------|
| Frontend     | React 18 + Vite, Tailwind CSS, React Router, Axios, Recharts, Framer Motion |
| Backend      | Python 3.11+, FastAPI, Pydantic v2, mysql-connector-python |
| Database     | MySQL 8.0+ (3NF, InnoDB)                        |
| Auth         | JWT + rotating refresh tokens, Google OAuth 2.0 (real), bcrypt |
| DSA          | Pure Python modules (Stack, Queue, Heap, Tree, Sorting, Searching) |

**Strictly banned:** SQLAlchemy / any ORM, SQLite, MongoDB, fake OAuth, fake payments, collecting MPINs.

---

## Phase Status

### Phase 1 ✔
- Project tree, `database.sql`, `sample_data.sql`
- ER Diagram, 1NF→3NF proof, Data Dictionary
- Phone + DOB validators (backend + frontend)
- Glossy design tokens

### Phase 2 ✔
- FastAPI app + mysql-connector-python connection pool (no ORM)
- Pydantic v2 schemas + config via pydantic-settings
- Email/Password auth with bcrypt, failed-login lockout, generic errors
- JWT access + rotating refresh tokens (hashed in DB)
- Forgot / Reset password (SHA-256 token, 15-min expiry, SMTP or dev preview)
- Genuine Google OAuth ID-token verification (`google-auth`) — clear banner if `GOOGLE_CLIENT_ID` unset
- RBAC (`OWNER`, `BRANCH_MANAGER`, `COACH`, `ACCOUNTANT`, `PLAYER`, `PARENT`)
- Strict `branch_id` isolation helpers

### Phase 3 ✔
- Branches CRUD (Owner-only create)
- Players list/create/update with branch isolation + search/pagination
- Parents create + parent↔player linking
- Coaches/Staff list + create
- Teams + roster management
- Training sessions + bulk attendance (UNIQUE constraint + audit on change)
- Trials: public apply → FIFO list → evaluate → **one-click convert to Player**
- Ground bookings with transactional overlap prevention (HTTP 409)

### Phase 4 ✔
- Fee structures (Monthly, Admission, Tournament, Equipment, etc.)
- Player fee assignment + overdue auto-mark + partial payments
- **Cash at Academy**: PENDING → Accountant confirm → PAID + receipt
- **Easypaisa / JazzCash sandbox**: unique txn ref, idempotent callback, amount check — **never stores MPIN**
- Printable receipt data endpoint
- Approval-based refunds (REQUESTED → APPROVED/PROCESSED or REJECTED)
- Equipment orders with **separate order_status vs payment_status**
- **COD collect**: atomic stock deduction + PAID payment on delivery
- Inventory CRUD per branch + low-stock flag
- Financial reconciliation dashboard (cash + EP + JC + COD − refunds)

### Phase 5 ✔
- Live ball-by-ball scoring (T10/T20/ODI) with innings aggregates
- **Stack undo**: LIFO snapshot restore + `scoring_undo_log` audit
- Tournaments: League points table + Net Run Rate; Knockout binary bracket tree
- Real player stats (batting/bowling/fielding) computed from deliveries
- Leaderboards ranked via pure Bubble/Merge sort (no `sorted()`)
- Full `backend/dsa/` package: Linear/Binary Search, Bubble/Selection/Merge/Quick Sort,
  Stack, FIFO Queue, Circular Queue, Priority Queue (heap), Hash Map, Tournament Tree
- `database/dbms_queries.sql` — JOINs, GROUP BY, HAVING, subqueries, VIEWS, transactions, EXPLAIN

---

## Quick Start

### 1. Database - fastest: import the demo snapshot (recommended)
```bash
mysql -u root -p -e "CREATE DATABASE cams_shayan CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
mysql -u root -p cams_shayan < database/cams_shayan_demo_snapshot.sql   # full demo data, every demo login uses Password@123
```
The snapshot already contains working password hashes, the 35 tables and 8 triggers, so no extra script is needed.
**Demo data is for local use only** (public password `Password@123`): on a real server use `database.sql` + `python scripts/create_owner.py`, or run
`python scripts/rotate_demo_passwords.py` after importing the snapshot. With `DEBUG=false` the API refuses to start while demo passwords are still active.
Demo logins: `docs/DEMO_CREDENTIALS.md`. Repair them any time with `python scripts/ensure_demo_accounts.py` (in `backend/`).

*Alternative (legacy, manual):* `mysql -u root -p < database/database.sql`, then `database/sample_data.sql`, then
`python scripts/hash_seed_passwords.py` from `backend/` (sample data ships placeholder hashes).

### 2. Backend
```bash
cd backend
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env       # edit MYSQL_* if needed
python run.py              # -> http://localhost:8000  |  docs: /docs
```
**`run.py`** reads `HOST` (default 127.0.0.1), `PORT` and `RELOAD` (default = `DEBUG`) from `.env`; on a server use `uvicorn app.main:app --host 0.0.0.0 --port 8000` (see `docs/DEPLOYMENT.md`).
**Pinned versions:** `requirements.txt` (runtime, exact pins), `requirements-dev.txt` (adds pytest / pyflakes / fakeredis), `requirements.lock` (Linux/macOS full freeze) and `requirements.win.lock` (Windows). Exact setup commands: `QUICKSTART.md`. Secret handling: `SECURITY_ROTATION.md`.

**`DEBUG`:** the code default is `DEBUG=false`. `.env.example` explicitly sets `DEBUG=true` for local development
(OTP / reset-token preview without SMTP, optional demo-account repair, auto-reload, `/docs`). With `DEBUG=false` the app refuses to start unless
`JWT_SECRET_KEY` is a random value of 32+ characters (`openssl rand -hex 32`); use `backend/.env.production.example` for a real server.

### 3. Frontend
```bash
cd frontend && npm ci && npm run dev      # -> http://localhost:5174  (see QUICKSTART.md)
```

### Run the tests (one command)
```bash
cd backend
pip install -r requirements.txt
python -m pytest tests
```
The tests build their **own** database (`cams_test`, rebuilt from `database/cams_shayan_demo_snapshot.sql` on every run) so your
real data is never touched. The MySQL user from `.env` needs CREATE/DROP rights; or set `TEST_MYSQL_USER`,
`TEST_MYSQL_PASSWORD`, `TEST_MYSQL_HOST`, `TEST_MYSQL_DATABASE`. Frontend checks: `cd frontend && npm test && npm run build`.
Data structures used by the app: `docs/DSA_USAGE.md`. Email / Google / no-SMTP setup: `docs/GOOGLE_AND_EMAIL_SETUP.md`.

### Seeded Accounts (role)
In the demo snapshot (password `Password@123`):
- `owner@shayancricket.pk` → OWNER
- `manager.gulshan@shayancricket.pk` → BRANCH_MANAGER (Gulshan)
- `coach.asif@shayancricket.pk` → COACH

---

## Key API Endpoints (`/api/v1`)

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/auth/login` | — | Email/password → tokens. Unknown email, wrong password and Google-only accounts all get the same `401 Invalid email or password`; the 403 hints (unverified / deactivated / temporarily locked) are only shown after the correct password |
| POST | `/auth/google` | — | Google ID token → tokens |
| POST | `/auth/forgot-password` | — | Request reset |
| POST | `/auth/reset-password` | — | Reset with token |
| GET  | `/auth/me` | ✓ | Current user |
| GET  | `/auth/google-status` | — | Is Google OAuth configured? |
| GET  | `/branches` | ✓ | List branches (scoped) |
| POST | `/branches` | Owner | Create branch |
| GET  | `/players` | ✓ | List/search players |
| POST | `/players` | Owner/Mgr | Register player |
| POST | `/parents` | Owner/Mgr | Create parent + links |
| GET  | `/coaches` | ✓ | List coaches |
| GET  | `/teams` | ✓ | List teams |
| POST | `/teams/{id}/roster` | ✓ | Add player to roster |
| GET  | `/training/sessions` | ✓ | List sessions |
| POST | `/training/sessions/{id}/attendance` | Coach+ | Mark attendance |
| POST | `/trials/apply` | Public | Submit trial application (rate-limited: `RATE_LIMIT_TRIAL_PER_MIN`, default 5/min/IP, then 429) |
| GET  | `/trials` | Staff | FIFO trial queue |
| PATCH| `/trials/{id}/evaluate` | Staff | Accept / Reject / Waitlist |
| POST | `/trials/{id}/convert` | Owner/Mgr | Convert to player |
| GET  | `/bookings/grounds` | ✓ | List grounds |
| POST | `/bookings` | Staff | Overlap-safe ground booking (409 on conflict) |
| GET  | `/finance/fee-structures` | ✓ | List fee structures |
| POST | `/finance/player-fees` | Acct+ | Assign fee to player |
| POST | `/finance/payments/cash` | Staff | Initiate PENDING cash payment |
| POST | `/finance/payments/{id}/confirm-cash` | Acct+ | Confirm cash → PAID |
| POST | `/finance/payments/online` | ✓ | Easypaisa/JazzCash sandbox init |
| POST | `/finance/payments/callback/sandbox` | signature | Provider webhook (403 until `SANDBOX_CALLBACK_SECRET` is set) |
| POST | `/finance/payments/simulate-sandbox` | login | Demo button (404 unless `DEBUG=true`) |
| GET  | `/finance/payments/{id}/receipt` | ✓ | Printable receipt data |
| POST | `/finance/refunds` | Acct+ | Request refund |
| POST | `/finance/refunds/{id}/action` | Owner/Mgr | Approve / Reject refund |
| GET  | `/finance/inventory` | ✓ | Branch inventory + low-stock |
| POST | `/finance/orders` | ✓ | Create equipment order (COD) |
| POST | `/finance/orders/{id}/collect-cod` | Acct+ | COD collect + atomic stock ↓ |
| GET  | `/finance/reconciliation` | Acct+ | Cash/EP/JC/COD − refunds report |
| GET  | `/notifications` | ✓ | My in-app notifications (HIGH priority first) + `unread` count |
| PATCH| `/notifications/{id}/read` | ✓ | Mark one of my notifications as read |
| POST | `/notifications/read-all` | ✓ | Mark all my notifications as read |

Interactive docs: **http://localhost:8000/docs** (only when `DEBUG=true` or `ENABLE_DOCS=true`; off by default in production)

---

## Validation Rules (Enforced Both Sides)

0. **Person names** – English letters and single spaces, at least 3 letters, max 120 (`Hamza Ali` ok; `Ali123`, `@@##`, `Al` rejected) on players, coaches, parents, staff, trial applications and sign-up.

1. **Pakistani Mobile** – Exactly `^03\d{9}$` (11 digits starting with 03).
2. **Date of Birth** – Must be ≤ today (Pydantic 422 + HTML max).
3. **Ground Double-Booking** – Transactional overlap check → **409 Conflict**.
4. **Duplicate Attendance** – `UNIQUE(session_id, player_id)` + audit trail on status change.

---

## Project Structure (Phases 1–3)

```
cams/
├── database/
│   ├── database.sql
│   └── sample_data.sql
├── docs/
│   └── DBMS_DOCUMENTATION.md
├── backend/
│   ├── requirements.txt
│   ├── .env.example
│   ├── run.py
│   └── app/
│       ├── main.py
│       ├── api/v1/
│       │   ├── auth.py
│       │   ├── branches.py
│       │   ├── players.py
│       │   ├── parents.py
│       │   ├── coaches.py
│       │   ├── teams.py
│       │   ├── training.py
│       │   ├── trials.py
│       │   └── bookings.py
│       ├── core/
│       │   ├── config.py
│       │   ├── database.py
│       │   ├── security.py
│       │   └── deps.py
│       ├── schemas/
│       │   ├── auth.py
│       │   └── common.py
│       ├── services/
│       │   ├── auth_service.py
│       │   └── academy_service.py
│       ├── utils/
│       │   └── validators.py
│       └── dsa/                  # Phase 5
└── frontend/                     # Phase 6
```

---

### Phase 6 ✔
- React + Vite + Tailwind + Framer Motion glossy sports UI
- Public site: Home, Programs, Coaches, Grounds, Trial apply, Contact
- Auth: Login, token refresh, role-based dashboard shell
- 6 role dashboards (Owner, Branch Manager, Coach, Accountant, Player, Parent)
- Players, Trials (FIFO + convert), Matches (live scorer + undo), Finance (cash confirm + receipts)
- Phone `03XXXXXXXXX` & DOB ≤ today validation on forms
- Notification bell (unread badge, list, mark as read) in the public navbar and the dashboard top bar
- Connected to Phases 1–5 APIs via Axios proxy

See **RUN_INSTRUCTIONS.md** for full setup.

---

**Academy:** Shayan Cricket Academy  
**Branches:** Gulshan-e-Iqbal • DHA Phase 6 • North Nazimabad


## Authentication setup (email verification + Google)

### Email/password signup
Public signup creates a PLAYER account only. The user must verify the 6-digit email code before login. The backend creates the `email_verification_codes` table automatically at startup, so an existing database does not need to be dropped or re-imported.

For real email delivery, set these values in `backend/.env`:

```env
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-16-character-google-app-password
SMTP_FROM_EMAIL=your-email@gmail.com
SMTP_USE_TLS=true
FRONTEND_URL=http://localhost:5174
EMAIL_OTP_EXPIRE_MINUTES=10
```

For Gmail, use a Google App Password (with 2-Step Verification enabled), not your normal account password. Do not share the app password or commit `.env`. When SMTP is not configured and `DEBUG=true`, the API returns a development-only OTP preview for local testing.

### Google Sign-In
Create an OAuth 2.0 Client ID for a Web application in Google Cloud Console. Add `http://localhost:5174` and `http://127.0.0.1:5174` (and 5173 if you use it) as authorized JavaScript origins, then set the resulting client ID in `backend/.env`:

```env
GOOGLE_CLIENT_ID=your-google-web-client-id.apps.googleusercontent.com
```

Restart the backend after changing `.env`. Google Sign-In creates a PLAYER account for a new Google identity; academy staff roles must be assigned by an authorized administrator.

### Password reset
When SMTP is configured, password reset sends a real link to the account email. Without SMTP in development mode, the API returns a development token preview.


## Security model in one paragraph (v5)
Login sets HttpOnly cookies (no token is ever readable from JavaScript) protected by CSRF tokens; access tokens last 15 minutes and are tied to a server-side session, so logout ends them at once; payments go through a pluggable gateway layer with a reconciliation script (`backend/scripts/reconcile_payments.py`); rate limits are shared through Redis when `REDIS_URL` is set; money paths run under `SELECT ... FOR UPDATE` row locks;
production start-up refuses weak secrets and demo passwords; `/docs` is off in production. Read `docs/DEPLOYMENT.md` before going live and `docs/FIXED_AND_REMAINING.md` for the honest list of what is left.
