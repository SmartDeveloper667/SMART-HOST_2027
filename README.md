# SMART HOST — SMART BOY

Starter control panel for Telegram bot hosting.

## Included
- Responsive dashboard UI
- FastAPI application and health endpoint
- Docker deployment setup
- Environment-based configuration

## Run locally
```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open http://localhost:8000

## Important production note
This is a panel foundation only. It does not yet execute customer bots or enforce CPU, RAM, and storage quotas. Production hosting requires authenticated users, a database, an isolated container runner/worker, resource limits, monitoring, backups, and abuse controls.

Never commit bot tokens, cookies, passwords, or private keys.