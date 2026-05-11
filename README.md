# 🏠 Family Hub - Family Healing Hub

<p align="center">
  <img src="frontend/public/favicon.svg" alt="Family Hub Logo" width="120" height="120">
</p>

<p align="center">
  <strong>A self-hosted collaborative life-management app for 2-5 person households</strong>
</p>

<p align="center">
  Shopping Lists · Family Finance · Bill Import · Chore Rewards · Diamond Shop · Trip Budgets · AI Agent · Purple Dream Theme
</p>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License"></a>
  <img src="https://img.shields.io/badge/frontend-Vue%203%20%2B%20Vite-42b883" alt="Frontend">
  <img src="https://img.shields.io/badge/backend-FastAPI-009688" alt="Backend">
  <img src="https://img.shields.io/badge/database-PostgreSQL-336791" alt="Database">
  <img src="https://img.shields.io/badge/deploy-Docker%20Compose-2496ED" alt="Docker Compose">
  <img src="https://img.shields.io/badge/version-v2.5.0-purple" alt="Version">
</p>

> Family Hub is a lightweight, self-hosted household collaboration app. It brings shopping, finance, chores, rewards, trip budgets, and an AI assistant into one shared family space. It is designed for long-running deployment on a home Mac mini, NAS, mini PC, or cloud server.

中文说明：[README.md](./README.md)

---

## Current Version: v2.5.0

This release focuses on two major updates:

1. **Redesigned Purple Dream theme series**
   - Adds and polishes the `purple-dream` visual theme.
   - Improves theme state, user preference persistence, and visual consistency across pages.
   - Gives the household workspace a softer, dreamier, healing-oriented look.

2. **Auto-accounting stage 1: Bill Import Center**
   - Supports CSV / XLSX / OFX / QFX statement uploads.
   - Supports WeChat Pay, Alipay, Apple Card, Chase, Amex, Citi, and generic bank statements.
   - Uploaded files are parsed into review rows first; no real expense is created automatically.
   - Supports review-before-posting, category suggestions, payer suggestions, duplicate hints, and error-row handling.
   - Real expenses are created only after the user selects rows and confirms the import.
   - Stores batch, source, raw row, external transaction ID, and fingerprint fields as groundwork for future Plaid and email-attachment imports.

---

## Features

| Module | Description | Status |
|---|---|---|
| 🛒 Shopping Lists | Multiple lists, item categories, store grouping, household collaboration | ✅ Available |
| 💰 Family Finance | Three-level categories, multi-currency expenses, splits, analytics, bill import | ✅ v2.5.0 |
| 📥 Bill Import Center | CSV/XLSX/OFX/QFX parsing, duplicate hints, review-before-posting | ✅ v2.5.0 |
| 🧹 Chores | Chore boards, recurring chores, completion rewards | ✅ Available |
| 🎁 Diamond Shop | Reward redemption, product management, purchase records | ✅ Available |
| ✈️ Trip Budgets | Trip budgets, travel expenses, summaries | ✅ Available |
| 🤖 AI Agent | Custom name, natural-language household actions, confirmation-based sensitive writes | ✅ Available |
| 🎨 Themes | Classic theme and Purple Dream theme series | ✅ v2.5.0 |

---

## Auto-accounting Stage 1

The current auto-accounting flow is intentionally safety-first:

```text
Statement file → Parse → Duplicate/category/member hints → Review → Confirm → Create expenses
```

Supported file types:

- `.csv`
- `.xlsx`
- `.ofx`
- `.qfx`

Supported sources:

- Auto-detect
- WeChat Pay
- Alipay
- Apple Card
- Chase
- Amex
- Citi
- Generic bank

This stage does not connect directly to bank accounts and does not create expenses before user confirmation. Potential duplicate rows are blocked from direct posting by default to avoid accidental duplicate expenses.

---

## Tech Stack

- **Frontend**: Vue 3 + Vite + Pinia + TypeScript
- **Backend**: FastAPI + SQLAlchemy + Socket.IO
- **Database**: PostgreSQL 15
- **Deployment**: Docker Compose + Nginx
- **AI**: OpenRouter, configurable model and fallback models

---

## Quick Start

### One-command deployment recommended

```bash
cd ~/family-hub
./deploy.sh
```

The deployment script will:

1. Check Docker / Node.js dependencies
2. Detect the server LAN IP
3. Generate or complete `.env`
4. Build the frontend
5. Start PostgreSQL, backend, and frontend containers
6. Run database migrations
7. Print the LAN access URL

### Update deployment

```bash
cd ~/family-hub
./deploy.sh --update
```

The update flow will:

- Back up the database if services are already running
- Pull the latest code
- Rebuild the frontend
- Restart services
- Run migrations

Update from a specific branch:

```bash
./deploy.sh --update --branch feature/family-hub-purple-auto-accounting-v2-20260510
```

---

## Manual Deployment

### 1. Prepare environment variables

```bash
cp .env.example .env
```

At minimum, configure:

```env
DB_PASSWORD=replace-with-a-strong-password
JWT_SECRET_KEY=replace-with-a-long-random-secret
CORS_ORIGINS=["http://localhost","http://your-lan-ip"]
```

For AI Agent support:

```env
OPENROUTER_API_KEY=your-openrouter-key
AI_AGENT_MODEL=minimax/minimax-m2.5:free
```

### 2. Build the frontend

```bash
cd frontend
npm install
npm run build
cd ..
```

### 3. Start services

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

### 4. Run migrations

```bash
docker compose -f docker-compose.prod.yml exec backend alembic upgrade head
```

### 5. Health checks

```bash
curl http://localhost:8000/health
curl http://localhost/
```

---

## Local Development

### Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:socket_app --reload
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Common checks:

```bash
cd frontend
npm run build:check
```

```bash
cd backend
pytest
```

---

## Data and Security Notes

- Always replace the database password and JWT secret in `.env`.
- Do not commit real `.env` files, database backups, or uploaded files to a public repository.
- Prefer exposing the service only over a trusted LAN, VPN, Tailscale, or a trusted reverse proxy.
- Sensitive AI Agent writes must go through the confirmation flow and should not bypass authorization checks.
- Bill import stores raw row data for review and traceability, so deploy only in a trusted environment.

---

## Project Structure

```text
family-hub/
├── backend/                 # FastAPI backend
│   ├── app/
│   │   ├── models/          # SQLAlchemy models
│   │   ├── routers/         # API routes
│   │   ├── schemas/         # Pydantic schemas
│   │   └── utils/           # Utilities and seed data
│   └── migrations/          # Alembic migrations
├── frontend/                # Vue 3 frontend
│   ├── src/
│   │   ├── pages/           # Pages
│   │   ├── stores/          # Pinia stores
│   │   ├── utils/           # API and helpers
│   │   └── types/           # TypeScript types
│   └── public/
├── docker-compose.prod.yml  # Production compose file
├── deploy.sh                # Deployment script
├── README.md                # Chinese documentation
└── README_EN.md             # English documentation
```

---

## Changelog

### v2.5.0

- Redesigned the Purple Dream theme series.
- Completed auto-accounting stage 1: Bill Import Center.
- Added import batch and import row models.
- Added CSV / XLSX / OFX / QFX statement parsing.
- Added import review, duplicate hints, error-row hints, and category/member suggestions.
- Improved import and export page UX.
- Added this English README: `README_EN.md`.

### v2.4.0

- Improved avatars, finance exports, and AI permission confirmation.

### v2.3.0 and earlier

- Iterated on household collaboration, finance, chores, shop, trip budgets, and AI Agent core modules.

---

## License

MIT
