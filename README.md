# SMART HOST — SMART BOY

SMART HOST is a FastAPI-based starter control panel for a Telegram bot hosting platform.

## Included in this stage
- Google OAuth sign-in (requires Google OAuth credentials)
- GitHub OAuth sign-in (requires a GitHub OAuth App)
- Database-backed user accounts (SQLite by default; configure PostgreSQL for production)
- User dashboard and protected sign-out
- Owner dashboard with recent accounts
- Owner access controlled by the verified email allowlist in `OWNER_EMAILS`
- Session cookies and a health endpoint

## Local setup
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Set the environment variables from `.env.example` in your deployment platform. OAuth redirect URLs must exactly match:
- `https://YOUR-DOMAIN/auth/google/callback`
- `https://YOUR-DOMAIN/auth/github/callback`

For local development, use `http://localhost:8000/auth/google/callback` and `http://localhost:8000/auth/github/callback` in the respective provider settings.

## Important
This commit adds the authentication and dashboard foundation; it does **not** yet run customer Telegram bots, isolate workloads, enforce CPU/RAM/disk quotas, or implement billing. Those require a separate worker/container runner, resource controls, monitoring, abuse prevention, and backups. Do not advertise unlimited resources. Use a strong `SECRET_KEY`, HTTPS, PostgreSQL, and a restricted `OWNER_EMAILS` allowlist in production. Never commit OAuth secrets, bot tokens, cookies, or passwords.
