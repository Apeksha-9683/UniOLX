<div align="center">

# 🛒 UniOLX

### Skip scrolling. Just ask.

**The AI-powered, college-only marketplace where students buy and sell second-hand stuff, safely, on their own campus.**

![Status](https://img.shields.io/badge/status-in%20development-FF7A1A?style=for-the-badge)
![Frontend](https://img.shields.io/badge/frontend-React%20%2B%20TypeScript-FFC72C?style=for-the-badge&labelColor=1F1A17)
![Backend](https://img.shields.io/badge/backend-FastAPI%20%2B%20PostgreSQL-E5383B?style=for-the-badge)


[Live Demo](#) · [Screenshots](#-screenshots) · [How It Works](#-how-the-pin-trade-works) · [Roadmap](#-roadmap)

<!-- Replace with a screenshot or short GIF of your Home page -->
<img src="docs/images/hero.png" alt="UniOLX home page" width="90%" />

</div>

---

## 💡 The problem

Every semester, seniors graduate and leave behind cycles, laptops, textbooks and hostel furniture, while juniors pay full price for the same things. General marketplaces like OLX are full of strangers, spam and scams, and there's no way to know who you're meeting.

## ✨ The idea

**UniOLX** is a marketplace that only works inside your college. Sign up with your college email, tell the AI what you need in plain English, chat with a verified student from your own campus, meet on campus, and close the deal with a one-time PIN.

> *"Find a second-hand laptop under ₹25,000 with 16 GB RAM for coding."*
> That's the whole search. No filters, no scrolling.

---

## 🚀 Features

| | Feature | What it does |
|---|---|---|
| 🎓 | **College-only access** | Search for your college, sign up with its email, and verify with a 6-digit OTP. Students only ever see listings from their own campus |
| 🤖 | **Campus Buddy (AI search)** | Describe what you want in your own words. The assistant extracts budget, specs and purpose, then ranks matches with clear reasons like "16 GB RAM ✓, ₹22,000 ✓" |
| 💬 | **In-app chat** | Buyer–seller messaging tied to each listing. The open chat refreshes every 3 seconds, with unread badges, read ticks and trade cards (started / completed / cancelled) shown inside the conversation |
| 🔐 | **PIN-based trade confirmation** | Payment happens in person. The buyer gets a 6-digit PIN (valid 15 minutes) and shares it only after getting the item. The seller types it in, and only then does the listing update |
| 🔔 | **Notifications** | A bell with an unread count for new messages (one per chat), trade started, completed and cancelled. Each notification opens the right chat or trade |
| 🏷️ | **Smart listings** | Photos, condition, specs, quantity and campus pickup spots, with Available / Reserved / Sold states |
| 🧾 | **Orders and profile** | Track pending and completed trades, manage your listings and wishlist |

---

## 🔐 How the PIN trade works

No online payments, no middleman. The PIN proves the exchange really happened.

```mermaid
sequenceDiagram
    participant B as Buyer
    participant S as Server
    participant L as Seller
    B->>S: Tap "Confirm Trading"
    S-->>B: Create PENDING trade + show one-time PIN (buyer only)
    S-->>L: Notify: buyer wants to trade
    Note over B,L: Meet on campus, exchange item and payment
    B->>L: Share PIN after receiving the item
    L->>S: Enter PIN
    alt PIN valid
        S-->>L: Trade COMPLETED
        S->>S: Mark listing Sold or reduce quantity
    else PIN invalid / expired
        S-->>L: Rejected, listing unchanged
    end
```

**Safeguards:** PINs are 6 digits and made on the server from `PIN_SECRET` plus a random value kept with the trade, so the PIN itself is never stored. Only the buyer can see it (and only while it can still be used). A PIN expires after 15 minutes, 5 wrong tries lock the trade, and the buyer can generate a fresh PIN to unlock it. It works only for the right seller and cannot be reused. Row locking stops two buyers from reserving the same item, and the quantity bought is taken off the listing (it shows Sold only when none are left).

---

## 🧠 How Campus Buddy works

```mermaid
flowchart LR
    A["Student types:<br/>laptop under 25k, 16GB RAM, for coding"] --> B[LLM parses the query]
    B --> C["Structured filters<br/>category, max price, RAM, use case"]
    C --> D[SQL filter<br/>college-scoped, available only]
    D --> E[Semantic ranking<br/>embeddings + pgvector]
    E --> F["Ranked results<br/>with match % and reasons"]
```

If the AI is unavailable, search falls back to plain keyword filtering, so it never breaks.

> **Current status:** the frontend ships with a rule-based mock of this pipeline so the full experience can be tested. The real LLM + embeddings backend is on the roadmap below.

---

## 📸 Screenshots

<!-- Add your screenshots to docs/images/ and update the file names -->

| College search | Home | AI search |
|---|---|---|
| <img src="docs/images/college-search.png" width="260" /> | <img src="docs/images/home.png" width="260" /> | <img src="docs/images/ai-search.png" width="260" /> |

| Product page | Chat | PIN trade |
|---|---|---|
| <img src="docs/images/product.png" width="260" /> | <img src="docs/images/chat.png" width="260" /> | <img src="docs/images/trade-pin.png" width="260" /> |

---

## 🧱 Tech stack

| Layer | Technology |
|---|---|
| Frontend | React, TypeScript, Tailwind CSS, React Router |
| Backend | FastAPI (Python) |
| Database | PostgreSQL with pgvector |
| Auth | JWT, college-email OTP verification |
| Chat updates | Polling (open chat every 3 s, chat list every 10 s, bell every 15 s) |
| AI | LLM query parsing + embeddings for ranking |
| Email | Resend or Brevo (HTTP API) |
| Hosting | Vercel (frontend), Render or Railway (backend) |

### Architecture

```mermaid
flowchart TB
    U[Student browser] --> F[React frontend]
    F -->|REST + polling| API[FastAPI backend]
    API --> DB[(PostgreSQL + pgvector)]
    API --> AI[LLM and embeddings]
    API --> M[Email service]
    API --> IMG[Image storage]
```

---

## 🛠️ Getting started

### Prerequisites

- Node.js 18+
- Python 3.11+ (for the backend, once added)
- Git

### Run the frontend

```bash
# 1. Clone the repository
git clone https://github.com/Apeksha-9683/UniOLX.git
cd UniOLX

# 2. Install dependencies (bun matches the lockfile; plain npm needs --legacy-peer-deps)
bun install        # or: npm install --legacy-peer-deps

# 3. Start the dev server
npm run dev
```

Open the local URL shown in your terminal.

> The frontend currently runs on **mock data** (see `src/data` and `src/api`), so no backend or keys are needed to try it. In dev mode, the OTP is shown on screen instead of being emailed.

### Run the backend

The backend is a FastAPI service backed exclusively by PostgreSQL through
`DATABASE_URL`. It persists users, listings, trades, and messages and exposes the real Python RAG pipeline through
`POST /api/rag/search`.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
cp .env.example .env
# Set DATABASE_URL, OPENROUTER_API_KEY, and UNIOLX_JWT_SECRET in .env.
python -m backend.app.seed
uvicorn backend.app.main:app --reload --port 8000
```

For local PostgreSQL:

```bash
createdb uniolx
export DATABASE_URL=postgresql://$(whoami)@localhost:5432/uniolx
```

For Supabase or Render, use the provider's pooled PostgreSQL connection string
as `DATABASE_URL`. Keep the password in the hosting provider's secret
configuration; never commit it to Git.

Run the frontend against it with:

```bash
VITE_API_BASE_URL=http://localhost:8000 npm run dev
```

Without `VITE_API_BASE_URL` the website runs in demo mode on mock data, including a pretend auto-replying seller.

### Run the tests

No database is needed. `DATABASE_URL` only has to be set to any value:

```bash
DATABASE_URL=postgresql://u:p@localhost:5432/x pytest
npx tsc --noEmit    # type check the website
npm run build       # production build
```

`tests/test_chat_trade.py` covers chat, the PIN trade flow, notifications and trade cards.

The first RAG search requires an indexed Chroma collection. Seed the PostgreSQL
catalog, then run `POST /api/rag/ingest` as `admin@uniolx.local` (the seed
password is `admin-password-change-me`, and must be changed outside local
development). The endpoint is intentionally authenticated because ingestion
uses the configured OpenRouter key and mutates the vector index.

### Environment variables

Never commit real keys. Copy `.env.example` to `.env` and fill in:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | Required. PostgreSQL or Supabase connection string |
| `UNIOLX_JWT_SECRET` | Required in production. Signs login tokens |
| `PIN_SECRET` | Required in production. Makes and checks trade PINs (falls back to the JWT secret if empty). Changing it makes existing PINs stop working |
| `CORS_ORIGINS` | Website address(es) allowed to call the API, separated by commas |
| `EMAIL_API_KEY`, `EMAIL_SENDER` | OTP email provider (Brevo) |
| `OPENROUTER_API_KEY` | AI search and embedding provider key (backend only) |
| `VITE_API_BASE_URL` | Website build setting: the address of the FastAPI backend. Leave empty for demo mode |
| `DEV_MODE` | `true` shows OTPs in the console, never in production |

---

## 📁 Project structure

```
UniOLX/
├── src/
│   ├── api/            # all data access (mock now, real API later)
│   ├── data/           # mock colleges, listings, users
│   ├── components/     # shared UI: Button, ProductCard, Modal, ...
│   ├── layouts/        # AuthLayout, AppLayout
│   ├── pages/          # Login, Home, Search, Listing, Chat, Orders, ...
│   └── ...
├── docs/               # design briefs, schema, chat and PIN system specs
├── backend/
│   ├── app/             # FastAPI API, auth, database, and service layer
│   └── ragolx/          # RAG, embeddings, retrieval, reranking, and CLI
└── README.md
```

The `src/api` layer is the key design choice: pages never touch data directly, so swapping the mock for the real backend means replacing functions, not rewriting screens.

---

## 🛡️ Security and privacy

- College-email OTP verification, with public email providers rejected
- Every query scoped by college on the server, so no cross-campus data leaks
- Hashed passwords and PINs, rate-limited OTPs, and attempt limits
- Protected routes on the frontend **and** authorization checks on every backend route
- Transactional locking to prevent double-selling
- API keys kept on the server only, never in frontend code

---

## 🗺️ Roadmap

- [x] Design system and bright campus-themed UI
- [x] College search, sign up and OTP verification flow (mock)
- [x] Listings, product pages and sell flow (mock)
- [x] Buyer–seller chat UI
- [x] PIN-based trade flow UI
- [x] Chat on the real server (unread counts, read ticks, polling)
- [x] Server-side PIN trades with expiry, attempt limit, regenerate and transaction locking
- [x] Notifications and trade cards connected to chat and trades
- [x] Automated tests for chat and PIN trades
- [x] Orders, notifications and profile pages
- [x] FastAPI backend and PostgreSQL database
- [ ] Real college directory import and domain verification
- [ ] Real email OTP delivery
- [ ] Instant chat over WebSockets (chat currently refreshes every few seconds)
- [ ] Auto-release of reserved items that are never completed
- [ ] AI search with LLM parsing and semantic ranking
- [ ] Image uploads and moderation tools
- [ ] Mobile app / PWA
- [ ] Deployment and launch at the first campus

---

## 🤝 Contributing

We work as a team, so please follow this simple workflow:

1. **Never push directly to `main`.** It always holds a working version.
2. Pick or create an issue, and tell the team which one you are taking.
3. Create a branch from `main`: `git checkout -b feature/short-name` (or `fix/short-name`).
4. Make small commits with clear messages, for example `Add OTP resend cooldown`.
5. Pull the latest `main` before opening a pull request, and resolve conflicts on your branch.
6. Open a pull request that says what changed and how to test it, with a screenshot for UI changes.
7. At least **one teammate reviews** it before it is merged.

**Ground rules**

- Never commit `.env` files or API keys.
- Keep all data access inside `src/api` so the frontend can switch from mock data to the real backend easily.
- Every backend route must check login and college scoping, and must have a test.
- If you use an AI tool to generate code, read and run it before committing.

Ideas and pull requests from outside the team are welcome too.

---

## 👥 The team

UniOLX is a group project, built together by:

| | Name | Role | Focus | GitHub |
|---|---|---|---|---|
| 👤 | **Ankush Shenoy** | Backend | Product, chatbot, chat system | [@ankush-cloud3](https://github.com/ankush-cloud3) |
| 👤 | **Amruta SH** | Frontend | UI, pages, design system | [@Amruta-s-h](https://github.com/Amruta-s-h) |
| 👤 | **Apeksha Ashok Gaonkar** | Backend | Auth, database, trades and PIN system | [@Apeksha-9683](https://github.com/Apeksha-9683) |
| 👤 | **Adithya ND** | AI | Search, embeddings, ranking | [@AdithyaND12](https://github.com/AdithyaND12) |


We build with AI-assisted tools (AI Studio for the frontend and AI coding agents for the backend), and every change is reviewed by a teammate before it is merged.


[![Contributors](https://img.shields.io/github/contributors/Apeksha-9683/UniOLX?style=for-the-badge&color=FF7A1A)](https://github.com/Apeksha-9683/UniOLX/graphs/contributors)

---

## 📄 License

Released under the [MIT License](LICENSE).

<div align="center">

**If you like this idea, give it a ⭐ and help bring campus trading into the AI age!**

</div>
