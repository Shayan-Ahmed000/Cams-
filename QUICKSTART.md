# CAMS quick start (local demo)

Needs: MySQL 8, Python 3.11+ (tested on 3.13), Node 18+ (tested on 22). Run commands from the project root.

## 1. Database - one-time import
```bash
# create an empty database
mysql -u root -p -e "CREATE DATABASE cams_shayan CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
# import the demo snapshot (35 tables, 8 triggers, demo logins pre-verified)
mysql -u root -p cams_shayan < database/cams_shayan_demo_snapshot.sql
# app user - choose your OWN password
mysql -u root -p -e "CREATE USER 'cams_user'@'localhost' IDENTIFIED BY 'YOUR-DB-PASSWORD'; GRANT ALL ON cams_shayan.* TO 'cams_user'@'localhost'; FLUSH PRIVILEGES;"
```
Windows PowerShell: use `Get-Content database\cams_shayan_demo_snapshot.sql -Raw | mysql -u root -p cams_shayan` instead of `<`.
Already-imported databases are upgraded with `cd backend && python scripts/migrate.py status` (see `database/migrations/README.md`).
Do **not** import the snapshot on a public server (public demo password); for a clean DB use `database/database.sql` + `scripts/create_owner.py`.

## 2. `.env` setup (once)
```bash
cp backend/.env.example backend/.env           # Windows: copy backend\.env.example backend\.env
cp frontend/.env.example frontend/.env         # Windows: copy frontend\.env.example frontend\.env
```
Edit `backend/.env`:
* `MYSQL_PASSWORD=` the password from step 1
* `JWT_SECRET_KEY=` output of `python -c "import secrets; print(secrets.token_hex(32))"`
* optional: `GOOGLE_CLIENT_ID=` (same value in `frontend/.env` as `VITE_GOOGLE_CLIENT_ID=`; add `http://localhost:5174` as an authorized JavaScript origin), `SMTP_*` (Gmail App Password) for real OTP emails. Without SMTP the code is shown on screen (DEBUG=true).
* `CORS_ORIGINS` already lists 5173 and 5174 (one URL, comma-separated, or a JSON array all work).

If `backend/.env` is missing the backend refuses to start and tells you to copy `backend/.env.example` (do it from the `backend` folder). Keep `DEBUG=true` for the local demo; production sets `DEBUG=false` (see `.env.production.example`).
`APP_TIMEZONE=Asia/Karachi` is already in the example: MySQL sessions, `paid_at`, overdue checks and the `+05:00` offsets in API responses all follow it.
Old database that stored UTC times in DATETIME columns (paid_at, ...)? See the docstring of `backend/scripts/normalize_timestamps.py` (dry run by default, shifts once). The demo snapshot and fresh installs need nothing.

Never commit or zip `.env`. Rotate anything that was ever shared: `SECURITY_ROTATION.md`.

## 3. Backend (port 8000)
```bash
cd backend
python -m venv venv
source venv/bin/activate                       # Windows: venv\Scripts\activate
pip install -r requirements.lock               # Windows: pip install -r requirements.win.lock
python run.py                                  # http://localhost:8000/health
```

## 4. Frontend (port 5174) - second terminal
```bash
cd frontend
npm ci
npm run dev -- --port 5174 --strictPort        # open http://localhost:5174
```
`start.ps1` (Windows) does steps 3-4 for you after the one-time setup. Log in as `owner@shayancricket.pk` / `Password@123` (demo data only).

## 5. Run every check
```bash
cd backend
pip install -r requirements-dev.txt            # (the .lock files already include the dev tools)
export TEST_MYSQL_USER=root TEST_MYSQL_PASSWORD=YOUR-ROOT-PASSWORD   # needs CREATE/DROP DATABASE; PowerShell: $env:TEST_MYSQL_USER="root"
python -m pyflakes app scripts tests ../database/migrations ../package_final.py     # lint: prints nothing
python -m pytest                               # rebuilds database `cams_test` from the snapshot; never touches cams_shayan
cd ../frontend && npm test && npm run build    # Vitest + production build
```
Optional: `TEST_MYSQL_HOST`, `TEST_MYSQL_PORT`, `TEST_MYSQL_DATABASE` (default `cams_test`).
