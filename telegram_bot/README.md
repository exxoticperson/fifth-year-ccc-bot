# Fifth Year Clinical & Academic Assistant

Centralized Telegram AI assistant for Fifth Year Dental School connected to Google Drive & Google Sheets.

## What's Inside
- `bot.py` — Telegram polling bot with User-ID authorization, SQLite idempotency, 1-tap inline clarification buttons, raw media upload, and partial-failure warnings.
- `ai_classifier.py` — Gemini structured JSON classifier with a dental shorthand glossary and Zero-Guess clarification rules.
- `google_workspace.py` — Deterministic Google Drive & Sheets client using a Google Service Account and `../config/drive_registry.json`.
- `state_db.py` — SQLite state for duplicate update protection, album caching, and pending clarifications.
- `Dockerfile` & `../render.yaml` — Ready for free 24/7 cloud hosting (Render / Koyeb).
- `start_bot.bat` — 1-click Windows launcher for local runs.

## Supported Commands
- `/start` — Verify authorization & view quick examples
- `/summary` — Live CCC & Academic Events snapshot
- `/unsigned` — List all CCC procedures still waiting for supervisor signature
- `/events` — List upcoming quizzes, exams, and deadlines
- `/status` — Check Google Drive/Sheets connection & active AI model
- `/cancel` — Clear a pending clarification

## Setup
1. Copy `.env.example` to `.env` and fill in your credentials.
2. Place `service_account.json` in `telegram_bot/` (or set `GOOGLE_SERVICE_ACCOUNT_JSON` in cloud env vars).
3. Run locally:
```powershell
cd telegram_bot
.\.venv\Scripts\python.exe bot.py
```
4. Run tests:
```powershell
cd telegram_bot
.\.venv\Scripts\pytest.exe -v
```
