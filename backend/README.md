# UniOLX Backend: Setup Guide

This is the server (API) of UniOLX. It stores users, listings, chats and trades in a PostgreSQL
database, and runs the Campus Buddy AI search. No prior Python experience is assumed.

## What you need first

- **Python 3.11, 3.12 or 3.13** (check with `python --version`). Newer versions are not supported yet.
- **A PostgreSQL database.** A free [Supabase](https://supabase.com) project works well.
- A terminal (PowerShell on Windows).

## Step 1: Go to the project root

All commands below run from the **project root** (the folder that contains `package.json`), not from `backend/`.

## Step 2: Make a virtual environment and install the packages

A virtual environment is a private box for this project's Python packages.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"           # or: pip install -r backend/requirements.txt
```

## Step 3: Add your settings

Copy `.env.example` (in the project root) to a new file called `.env` in the same place, then fill in:

| Setting | What it is |
|---|---|
| `DATABASE_URL` | Your PostgreSQL connection string |
| `UNIOLX_JWT_SECRET` | Long random value that protects login tokens |
| `PIN_SECRET` | Another long random value that protects trade PINs |
| `DEV_MODE` | `true` prints sign-up OTPs in the terminal (use it while testing, never in production) |
| `EMAIL_API_KEY`, `EMAIL_SENDER` | Brevo email details, needed to send real OTP emails |
| `OPENROUTER_API_KEY` | Only for Campus Buddy AI search |

Make a random value with: `python -c "import secrets; print(secrets.token_hex(32))"`

## Step 4: Start the server

```powershell
uvicorn backend.app.main:app --reload --port 8000
```

The first start creates any missing tables and adds new columns to your existing ones automatically
(for example chat read-marks and the trade PIN fields). Nothing else needs to be run.

- Health check: <http://localhost:8000/health>
- Try every endpoint in the browser: <http://localhost:8000/docs> (log in, then click **Authorize**)

Optional: `python -m backend.app.seed` loads the sample listings from `data/listings.json`.
Run it only if you want that sample data.

## Step 5: Start the website

In a second terminal, from the project root:

```powershell
npm install        # or: bun install
$env:VITE_API_BASE_URL="http://localhost:8000"; npm run dev
```

If `npm install` complains about `esbuild`, use `npm install --legacy-peer-deps` or `bun install`.
Without `VITE_API_BASE_URL` the website runs on demo data and does not use this server.

## Run the tests

```powershell
pytest
```

## What is where

```text
backend/
├── app/        the API: main.py (routes), db.py (tables + connection), auth.py, schemas.py, config.py
├── ragolx/     Campus Buddy AI search
├── requirements.txt
└── DEPENDENCIES.md   what each Python package is for
```
