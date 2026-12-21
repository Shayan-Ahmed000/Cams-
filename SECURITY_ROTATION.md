# Secret hygiene and rotation (do this once, before you share or deploy)

## Why
The earlier archive (`cams-final-ready-v5`) contained real `backend/.env` and `frontend/.env` files. Anything that was in them
(Gmail App Password, database password, JWT secret, callback secret) has left your machine and must be treated as **compromised**.
This archive contains **no** `.env`, only `*.example` templates. Deleting the old zip does not undo the exposure, so rotate.

**Gmail App Password - revoke every one that was ever shared.** If an App Password appeared in any older zip (`cams-final-ready-v5`, `cams-presentation-ready`, any earlier archive), email, chat message or screenshot, it is burned, even if you have since deleted the file or the chat: revoke it now at Google Account -> Security -> 2-Step Verification -> App passwords (delete the old entry), then create a new one. Replace it everywhere it was used (your local `backend/.env` and any hosting dashboard). Do not paste the new one into chats or archives. Gmail itself lets you see which App Passwords exist and when each was last used; an entry you do not recognise should be deleted too.

Rotate all four, then put the new values only in your local `backend/.env` (git-ignored, never zipped).

| # | Secret | Where it is used | How to rotate |
|---|--------|------------------|---------------|
| 1 | **Gmail App Password** | `SMTP_PASSWORD` | Google Account -> Security -> 2-Step Verification -> **App passwords**. Delete the old entry (this revokes it at once), create a new one, paste the 16 characters (no spaces needed) into `SMTP_PASSWORD`. |
| 2 | **Database password** | `MYSQL_PASSWORD` | In MySQL: `ALTER USER 'cams_user'@'localhost' IDENTIFIED BY '<new long random password>'; FLUSH PRIVILEGES;` then update `MYSQL_PASSWORD`. If the old one was reused elsewhere, change it there too. |
| 3 | **JWT secret** | `JWT_SECRET_KEY` | `python -c "import secrets; print(secrets.token_hex(32))"` (or `openssl rand -hex 32`). Restarting with a new key signs everybody out (all old tokens become invalid) - that is the point. |
| 4 | **Callback secret** | `SANDBOX_CALLBACK_SECRET` | `python -c "import secrets; print(secrets.token_urlsafe(32))"`. Any payment provider / script that signs callbacks must use the new value. Empty = callbacks disabled (403). |

Not secrets (safe to keep): `GOOGLE_CLIENT_ID` / `VITE_GOOGLE_CLIENT_ID` (public by design). If you ever created a Google **client secret**, rotate it in Google Cloud Console -> Credentials too; this app does not use one.

## Check yourself
```bash
# nothing sensitive may be tracked or zipped
git ls-files | grep -E '(^|/)\.env($|\.)' | grep -v example     # must print nothing
git log --all --oneline -- backend/.env frontend/.env            # must print nothing; if it does, see below
```
If a `.env` was ever committed, rotating is mandatory and the history should be purged (`git filter-repo --path backend/.env --invert-paths`, then force-push) - rotation alone is what actually protects you.

## Packaging
`python package_final.py` builds the submission zip and **refuses** to include `.env` files, `*.bak`, `*.db`, `*.log`, venvs, `node_modules`, `dist`, `.git`; it then re-opens the zip, verifies this and scans for obvious key patterns.

## Demo accounts
The demo snapshot gives every demo login the public password `Password@123`. Local use only. On any shared server run `python scripts/rotate_demo_passwords.py`; with `DEBUG=false` the API refuses to start while a demo account still accepts it.

## Payment callbacks
`POST /api/v1/finance/payments/callback/sandbox` is **disabled (403) whenever `SANDBOX_CALLBACK_SECRET` is empty - dev included**. With a secret, a callback must carry `signature` = `hex(HMAC-SHA256(secret, "transaction_ref|provider_ref|STATUS|amount"))` (body field or `X-Sandbox-Signature` header). The Fees page demo button does not use this webhook; it calls `POST /finance/payments/simulate-sandbox`, which requires a login and answers 404 unless `DEBUG=true`.
