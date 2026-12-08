# UniOLX — normal local operation on Windows

This is the single-origin production build, not Vite dev mode and not demo mode. FastAPI serves the compiled React frontend and all API/WebSocket routes at http://127.0.0.1:8000. The server must be started from this project root. The deployment target for these instructions is a local Windows machine, not a public hosting platform.

## Prerequisites
- Node.js 22.12+ (22 LTS or newer compatible version), npm, and Python 3.11–3.13.
- A working PostgreSQL database; Supabase Session pooler (port 5432) with TLS is recommended for IPv4. Use the exact connection string provided by your project dashboard. URL-encode special characters in passwords. Never expose database credentials.
- Real registration sends OTP via Brevo, so `EMAIL_API_KEY` and `EMAIL_SENDER` must be valid; sender must be verified in Brevo. Existing verified users can log in without Brevo. There is no test-code bypass in normal mode.
- AI search additionally requires OpenRouter and an indexed dataset. It is not needed for ordinary registration, browsing or chat.

## CMD (not PowerShell)
Extract into a new folder; don't overwrite the old installation. Open CMD at the extracted `UniOLX-main` folder (where package.json is). Run each command separately, stop if one fails:

```cmd
node -v
python --version
python -m venv .venv
.venv\Scripts\activate
python -m pip install --upgrade pip
python -m pip install -r backend\requirements.txt
npm ci --legacy-peer-deps
copy .env.example .env
notepad .env
```

Fill the root `.env` with your actual credentials. You can copy the relevant settings from the working old `.env` instead of making a new file. Preserve existing JWT/PIN secrets if you need old tokens/trade PINs to remain valid. Set `DEV_MODE=false`. Generate a new random secret if necessary with `python -c "import secrets; print(secrets.token_hex(32))"` (run twice for independent JWT and PIN secrets). Set `DATABASE_URL` to your Supabase session pooler URI, ideally with `?sslmode=require` if not already specified. Set `EMAIL_API_KEY` and `EMAIL_SENDER` for OTP. Do not set a frontend API URL in production. Keep `.env` private.

```cmd
set "VITE_API_BASE_URL="
set "VITE_DEMO_MODE=false"
set "DEV_MODE=false"
python -u -m backend.app.init_db
```

Expected: `Database schema ready.`. This creates/updates schema and default colleges once. It does not remove existing data. If it times out, check pooler/credentials/network or database locks. If old data violates constraints, fix that data explicitly rather than deleting the database. The migration is transactional.

Optional, **only for a test/project demonstration database**, populate 126 synthetic listings (123 RVCE, 3 BMSCE):

```cmd
python -u -m backend.app.seed --sample-data
```

Existing listing IDs are preserved. Sample sellers are not real users and newly seeded seller accounts have random, undisclosed passwords. The script does not create the old hardcoded admin account. Old seed accounts from earlier versions may still have publicly known passwords; do not use an old seeded database for a public deployment without disabling/removing those accounts. No deletion occurs automatically.

Build and run:

```cmd
npm run build
python -m uvicorn backend.app.production:app --host 127.0.0.1 --port 8000
```

Expected: `PostgreSQL ready.`, `Application startup complete.`. Open http://127.0.0.1:8000/ (not port 3000). Keep this one terminal running. Check http://127.0.0.1:8000/api/health for `status: ok` and http://127.0.0.1:8000/docs for Swagger. `rag_indexed_listings: null` means health does not initialize the optional AI engine.

Subsequent runs: activate the environment and run the last uvicorn command; rebuild with `npm run build` if frontend files change, run `init_db` if the schema version changes. No need to install or seed every time.

## Optional AI search
Fill OPENROUTER_API_KEY and keep the AI dependencies installed. The legacy RAG engine indexes the JSON sample dataset (not automatically every new listing). For a sample dataset index: `python -m backend.ragolx ingest --data data/listings.json --prune`. External embedding/model availability and charges depend on your provider. Live AI index synchronization and external API calls are not verified in this audit.

## Diagnostics
- `connection timeout expired`: database TCP connection failed; use Session pooler rather than direct IPv6 if needed, check network and credentials.
- `canceling statement due to lock timeout`: another connection may be holding a schema/table lock; inspect active transactions in Supabase rather than deleting data.
- `Database schema not initialized`: run `python -m backend.app.init_db` against the same `.env`.
- 503 verification error: ensure Brevo credentials and verified sender are configured.
- Browser errors: verify `/api/health`, then inspect F12 > Network. The normal-mode setup uses the same origin, so no local CORS proxy is required.
- Password reset was only simulated in the submitted source; now honestly reports it is unavailable, rather than pretending to send recovery mail.
- WebSocket uses authenticated per-user change events in a single process; messages still persist via HTTP/PostgreSQL. Polling is retained for fallback and trade/read changes. Do not use multiple workers without a shared pub/sub layer.
