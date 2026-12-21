# CAMS — Complete Run Instructions
## Shayan Cricket Academy (Karachi Multi-Branch)

Phases 1–6 are complete: MySQL schema, FastAPI backend, pure-Python DSA, React glossy UI.

---

## Prerequisites

- **MySQL 8.0+**
- **Python 3.11+**
- **Node.js 18+** and npm

---

## 1. Database

### Option A (fastest, recommended): demo snapshot

```bash
mysql -u root -p -e "CREATE DATABASE cams_shayan CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
mysql -u root -p cams_shayan < database/cams_shayan_demo_snapshot.sql
```

Full demo data, 35 tables, 8 triggers, and every demo login already works with `Password@123`. No hash script needed.

> **Demo data is for local use only.** Every demo account (the Owner too) has the PUBLIC password `Password@123`. Never import the
> snapshot into a public server. If you must, run `python scripts/rotate_demo_passwords.py` right after (backend/); with
> `DEBUG=false` the API refuses to start while a demo account still accepts that password.

### Option C (clean production database): schema only + your own Owner

```bash
mysql -u root -p < database/database.sql            # empty schema, no demo users
cd backend && python scripts/create_owner.py --email you@example.com --name "Your Name" --phone 03001234567
```

### Option B (manual / legacy): schema + sample data

```bash
mysql -u root -p < database/database.sql
mysql -u root -p < database/sample_data.sql
# then, from backend/ after step 2:  python scripts/hash_seed_passwords.py
```

Create a MySQL user (both options):

```sql
CREATE USER 'cams_user'@'localhost' IDENTIFIED BY '<your-own-db-password>';
GRANT ALL ON cams_shayan.* TO 'cams_user'@'localhost';
FLUSH PRIVILEGES;
```

(To run the test-suite this user also needs CREATE/DROP on `cams_test`, or use `TEST_MYSQL_USER` / `TEST_MYSQL_PASSWORD`.)

---

## 2. Backend

```bash
cd backend
python -m venv venv
# Windows: venv\Scripts\activate
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then set MYSQL_PASSWORD and JWT_SECRET_KEY (never commit .env)
python run.py
```

API docs: **http://localhost:8000/docs**  
Health: **http://localhost:8000/health**

**`DEBUG`:** the code default is `false`. `.env.example` sets `DEBUG=true` on purpose for local development (OTP / reset preview
without SMTP, auto-reload, `/docs`). With `DEBUG=false` the API refuses to start with a weak `JWT_SECRET_KEY`
(generate one with `openssl rand -hex 32`) or while a demo account still has `Password@123`, and `/docs`, `/redoc`, `/openapi.json` are switched off.

**`run.py` configuration:** `HOST` (default `127.0.0.1`), `PORT` (default `8000`), `RELOAD` (default = `DEBUG`) come from the environment / `.env`.
On a real server prefer `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 2 --no-proxy-headers` behind HTTPS (see `docs/DEPLOYMENT.md`).
Reproducible installs: `pip install -r requirements.lock` (Linux/macOS) or `requirements.win.lock` (Windows). Full step-by-step: `QUICKSTART.md`.

### Seeded logins (demo data only - Option A: ready to use; Option B: after the hash script)

| Email | Role | Password |
|-------|------|----------|
| owner@shayancricket.pk | OWNER | Password@123 |
| manager.gulshan@shayancricket.pk | BRANCH_MANAGER | Password@123 |
| coach.asif@shayancricket.pk | COACH | Password@123 |
| accounts.gulshan@shayancricket.pk | ACCOUNTANT | Password@123 |

---

## 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

App: **http://localhost:5174**

Frontend checks: `npm test` (Vitest: Navbar single bell, NotificationBell, Overview role gating, lazy routes, header config files) and `npm run build`.
Security headers for the frontend host: `public/_headers` (Netlify / Cloudflare Pages), `vercel.json`, nginx snippet in `docs/DEPLOYMENT.md`.

Vite proxies `/api` → `http://localhost:8000`.

Optional: set `VITE_API_URL=http://localhost:8000/api/v1` in `frontend/.env`. Login uses HttpOnly cookies, which are only sent between the **same site**: open the app as `http://localhost:5174` and use `localhost` (not `127.0.0.1`) everywhere. With the default Vite proxy nothing needs to be configured.

---

## 4. Quick smoke test

1. Open http://localhost:5174 — public site loads.
2. Go to **Trials** — submit application with phone `03001234567` and a past DOB.
3. Login as `owner@shayancricket.pk` / `Password@123`.
4. Dashboard → Players, Trials, Finance, Matches.
5. Confirm a PENDING cash payment (Finance) → view receipt.
   (A fee can never be overpaid, even if several confirmations are sent at the same time.)
   The bell in the top bar shows in-app notifications (payment confirmed, refund decision, trial result).
6. API: `POST /api/v1/auth/login` with same credentials.

---

## Upgrading an existing database

Versioned migrations live in `database/migrations/` and are applied with `python scripts/migrate.py` (see `database/migrations/README.md`).
`database.sql` starts with `DROP DATABASE`, so never run it on data you want to keep.
- **Safe fresh import:** `mysqldump` backup first -> `mysql < database/database.sql` -> reload your data from the dump (or start empty).
- **Additive changes:** the API creates/repairs a few things itself at start-up and is safe to restart repeatedly:
  the `email_verification_codes` table and the UNIQUE index on `payments.provider_ref` (added only if no duplicates exist).
- Anything else: apply the specific `ALTER TABLE` yourself on a backed-up copy first. See `docs/DBMS_DOCUMENTATION.md` section 7.

---

## Project layout

```
cams/
├── database/          # cams_shayan_demo_snapshot.sql (quick start), database.sql, sample_data.sql, dbms_queries.sql
├── docs/              # DBMS docs, DEPLOYMENT.md, FIXED_AND_REMAINING.md, TESTING_REPORT.md
├── backend/           # FastAPI + mysql-connector-python + DSA
│   ├── app/
│   │   ├── api/v1/    # auth, branches, players, … finance, scoring
│   │   ├── core/      # config, database pool, security, deps
│   │   ├── services/  # business logic
│   │   ├── schemas/   # Pydantic v2
│   │   ├── dsa/       # pure Python algorithms
│   │   └── utils/     # phone + DOB validators
│   ├── tests/         # pytest suite (python -m pytest tests)
│   ├── scripts/       # rotate_demo_passwords.py, create_owner.py, migrate.py, reconcile_payments.py, schema_check.py, ensure_demo_accounts.py, ...
│   ├── requirements.txt / requirements.lock (tested pins)
│   ├── .env.example / .env.production.example
│   └── run.py
├── frontend/          # React + Vite + Tailwind + Framer Motion
│   ├── src/
│   │   ├── pages/     # public + 6 role dashboards
│   │   ├── components/
│   │   ├── context/   # Auth
│   │   └── utils/     # api client, validators
│   ├── public/_headers, vercel.json   # security headers for the frontend host
│   └── package.json
├── README.md
└── RUN_INSTRUCTIONS.md
```

---

## Notes

- **No ORM** — all SQL is parameterized via `mysql-connector-python`.
- **Google OAuth** — set `GOOGLE_CLIENT_ID` in `.env`; otherwise `/auth/google-status` shows setup steps (never faked).
- **Easypaisa/JazzCash** — sandbox mode; use `/finance/payments/callback/sandbox`. **MPIN is never collected.**
- **Branch isolation** — enforced in backend deps; managers only see their branch.
- **Validation** — `03XXXXXXXXX` phone and non-future DOB on both frontend and backend.


## Windows quick checklist (local run)
1. Install Python 3.13, Node 22 LTS and **MySQL 8.0** (not MariaDB). Create the database user from the first section of this file.
2. `cd backend && python -m venv venv && venv\Scripts\activate && pip install -r requirements.lock`, copy `.env.example` to `.env` (keep `DEBUG=true` locally).
3. Import `database/cams_shayan_demo_snapshot.sql` (demo, Option A) - or `database.sql` + `scripts/create_owner.py` (clean, Option C).
4. `cd frontend && npm install`, then double-click `start.ps1` (API on 8000, app on 5174). Open **http://localhost:5174** (not 127.0.0.1).
5. Optional checks: `python scripts/schema_check.py`, `python -m pytest` (needs a MySQL test user with CREATE DATABASE rights), `npm test`.
6. Redis is optional (rate limits are then per process - fine for one worker). Leave `REDIS_URL` empty on Windows.
