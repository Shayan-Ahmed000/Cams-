# Google sign-in and email verification

## Email verification (OTP) - how it works
| Who | How the account is created | Email verification |
|---|---|---|
| Player (self signup) | Register page | 6-digit code emailed; must verify before login |
| Player / Coach / Parent | Created by Owner/Manager | Code emailed to the new user; must verify before first login |
| Branch Manager / Accountant | Owner (managers) or Manager (accountants) -> Staff page | Code emailed; must verify before first login |
| Anyone via Google | "Continue with Google" | Google already verified the email |
| Demo accounts in sample data | Seed | Pre-verified so the demo works |

If a user tries to log in unverified, the login page shows "Verify your email" (enter code / Resend code).
Before this change: self-signup had OTP, but accounts created by staff (coach/player/parent) were saved as unverified with no
way to verify (they could never log in), and there was no way to create Manager/Accountant accounts from the app.

### Sending real emails
Without SMTP, the code is shown on screen / in a toast ("dev code") so the demo works offline. To send real emails set in backend/.env:
SMTP_HOST, SMTP_PORT (587), SMTP_USER, SMTP_PASSWORD, SMTP_FROM_EMAIL, SMTP_USE_TLS=true
(Gmail: use an App Password, smtp.gmail.com). If an App Password ever leaves your machine (zip, chat, screenshot, git), revoke it and create a new one: see `SECURITY_ROTATION.md`.

## Google sign-in
The "Continue with Google" button is always enabled. It becomes the real Google button once a Client ID is set:
1. https://console.cloud.google.com -> APIs & Services -> Credentials -> Create credentials -> OAuth client ID -> Web application.
2. Authorized JavaScript origins: `http://localhost:5174` and `http://127.0.0.1:5174` (plus `5173` if you also use it, and your deployed URL).
3. Put the Client ID in `backend/.env`:  `GOOGLE_CLIENT_ID=1234-abc.apps.googleusercontent.com`
4. Restart the backend, reload the login page.
New Google users become PLAYER accounts without a branch (an Owner/Manager must link them to a player profile).
A Google email that matches an existing staff/player account signs into that account.

## When email (SMTP) is NOT set up
Three situations, one rule each:

| Situation | What happens |
|---|---|
| `DEBUG=true`, no SMTP (local demo) | The 6-digit code is shown on screen / in a toast (development preview only). |
| `DEBUG=false`, no SMTP (a real deployment before email is configured) | No code is shown and nothing is emailed. The API answers `email_delivery: "not_configured"` and the screen says: *"this academy has not set up email sending yet - ask the Owner to mark your email as verified"*. |
| SMTP configured | Code is emailed. |

**Owner fallback - "Mark verified":** on the Players, Coaches and Staff pages the Owner sees a **Mark verified** button next
to every account whose email is not verified. It calls `POST /api/v1/users/{user_id}/mark-email-verified`
(Owner only, any other role gets 403). The action is written to the audit log (`EMAIL_MARKED_VERIFIED`) with the
user, role and who did it. Only use it when you know the person owns that address. Setting up SMTP is still the proper fix.

Other rules worth knowing:
* A public sign-up can never overwrite an existing unverified staff / parent account (it answers 409).
* A Google login always counts as a verified email; it never needs the code. New Google users become `PLAYER`.
* Five wrong codes lock that code; request a new one (resend) to continue.
* Demo accounts need none of this: `python scripts/ensure_demo_accounts.py` makes sure they exist and are verified.
