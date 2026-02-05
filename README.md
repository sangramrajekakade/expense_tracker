# Pulse Ledger — Personal Finance + AI

Pulse Ledger is a full-featured personal finance tracker built with Django. It includes advanced budgeting, goals, debt, investments, net worth snapshots, AI insights, and a separate admin portal.

## Features
- Accounts, transactions, categories, budgets, recurring bills
- Goals, debt tracking, investments, net worth snapshots
- Tags + watchlists (track spend targets by category or tag)
- Spending Plan + Budget Shield insights
- AI Insights (auto-generated on dashboard)
- AI Transaction Assistant (auto-suggest category/type)
- AI Assistant Q&A
- AI Chat with saved threads
- CSV export for transactions
- Custom Admin Portal (separate from Django admin)
- Modern, user-friendly UI

## Tech Stack
- Django 5.2.x
- SQLite (default)
- Chart.js (CDN)
- LM Studio (OpenAI-compatible API)

## Installation
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open the app:
- User portal: `http://127.0.0.1:8000/`
- Django admin: `http://127.0.0.1:8000/admin/`
- Admin portal (staff only): `http://127.0.0.1:8000/admin-portal/`

## Demo Data (Seed)
Demo data is auto-seeded for the **first user**.  
To seed demo data manually for any user:
```bash
python manage.py seed_demo --username <your_username>
```
Or for all users:
```bash
python manage.py seed_demo --all
```

## AI Setup (LM Studio)
Defaults (already in settings):
- `LMSTUDIO_BASE_URL` = `http://172.20.10.3:7777`
- `LMSTUDIO_MODEL` = `local-model`
- `LMSTUDIO_TIMEOUT` = `30`
- `LMSTUDIO_ENABLED` = `1`

You can override with environment variables:
```bash
export LMSTUDIO_BASE_URL="http://your-lm-studio-host:port"
export LMSTUDIO_MODEL="your-model-name"
export LMSTUDIO_TIMEOUT=30
export LMSTUDIO_ENABLED=1
```

## Auth & Security
- Signup, login, logout (POST)
- Password reset + change
- Staff-only Admin Portal

## Export
Download transactions as CSV:
```
/transactions/export/
```

## Notes
- Default database is SQLite (`db.sqlite3`).
- Demo data can be re-run via the management command.
- The app supports multiple users, each isolated to their own data.
