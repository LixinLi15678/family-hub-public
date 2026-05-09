# 🏠 Family Hub

<p align="center">
  <img src="frontend/public/favicon.svg" alt="Family Hub Logo" width="120" height="120">
</p>

<p align="center">
  <strong>A self-hosted collaborative life-management app for small households.</strong>
</p>

<p align="center">
  Shopping Lists · Family Finance · Chore Rewards · Diamond Shop · Trip Budgets · AI Agent
</p>

<p align="center">
  <a href="./README-zh.md">中文 README</a> ·
  <a href="./LICENSE">MIT License</a>
</p>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License"></a>
  <img src="https://img.shields.io/badge/frontend-Vue%203%20%2B%20Vite-42b883" alt="Frontend">
  <img src="https://img.shields.io/badge/backend-FastAPI-009688" alt="Backend">
  <img src="https://img.shields.io/badge/database-PostgreSQL-336791" alt="Database">
  <img src="https://img.shields.io/badge/deploy-Docker%20Compose-2496ED" alt="Docker Compose">
  <img src="https://img.shields.io/badge/version-v2.2.0-purple" alt="Version">
</p>

Family Hub is a lightweight, self-hosted full-stack app for 2-5 person households. It helps family members coordinate daily life through shared shopping lists, household finance, chore rewards, a diamond shop, trip budgets, and an AI Agent.

## Highlights

- **Shopping lists**: multiple lists, item details, store/category organization, shared collaboration.
- **Family finance**: expense and income tracking, multi-currency support, split expenses, monthly statistics.
- **Chores**: task boards, recurring chores, diamond rewards, completion history.
- **Diamond shop**: reward products, purchases, inventory, diamond transaction history.
- **Trip budgets**: trip planning, category budgets, travel expenses, split settlement.
- **AI Agent**: OpenRouter-backed natural-language assistant with editable confirmation cards for write actions.
- **Language switch**: interface language can be switched in Settings.
- **Admin boundaries**: `super_admin`, `admin`, and `member` roles; AI Agent has no admin-operation permissions.

## Current Version

**v2.2.0 — bilingual UI and stronger admin controls**

Key changes:

- Settings page language switch.
- Per-user custom AI Agent name.
- AI Agent no longer has admin-operation permissions.
- Family roles: `super_admin`, `admin`, `member`.
- Family creator becomes immutable `super_admin`.
- Only `super_admin` can grant or revoke admin roles.
- Member removal requires double confirmation in the frontend.

## Tech Stack

- **Frontend**: Vue 3, Vite, Pinia, TypeScript, SCSS
- **Backend**: FastAPI, SQLAlchemy, Socket.IO
- **Database**: PostgreSQL 15
- **Deployment**: Docker Compose, Nginx
- **AI**: OpenRouter API through the backend

## Quick Start

```bash
git clone https://github.com/LixinLi15678/family-hub-public.git family-hub
cd family-hub
./deploy.sh
```

The deployment script checks dependencies, creates/fills `.env`, builds the frontend, starts containers, runs migrations, and prints the LAN access URL.

### Update an existing deployment

```bash
cd ~/family-hub
./deploy.sh --update
```

### Useful deploy options

| Option | Description |
|---|---|
| `--update`, `-u` | Backup, pull latest code, rebuild, restart, and run migrations. |
| `--test`, `-t` | Update mode plus backend tests after deployment. |
| `--branch <name>`, `-b <name>` | Branch to pull; default is `main`. |

## Requirements

- Docker Desktop on macOS, or Docker + Docker Compose on Linux
- Node.js / npm
- Git

Check locally:

```bash
docker --version
docker-compose --version
npm --version
git --version
```

## Manual Development

Backend:

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

Frontend:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

## Environment Notes

- Never commit real `.env` files.
- Start from `backend/env.example` and `frontend/.env.example`.
- OpenRouter keys are used only by the backend and must not be exposed to the frontend.
- This public repository is a sanitized release mirror from a private upstream.

## Project Structure

```text
family-hub/
├── backend/              # FastAPI backend
│   ├── app/              # API routers, models, schemas, services
│   ├── migrations/       # Alembic migrations
│   └── tests/            # Backend tests
├── frontend/             # Vue frontend
│   └── src/              # Components, pages, stores, utilities
├── deploy.sh             # Deployment / update helper
├── docker-compose.yml    # Local compose stack
├── docker-compose.prod.yml
└── nginx.conf
```

## Security Notes

- Use strong `SECRET_KEY` and database passwords.
- Keep OpenRouter/API keys on the backend only.
- Do not expose the service directly to the public internet without TLS, authentication, and network controls.
- Back up PostgreSQL data before major upgrades.

## License

MIT License. See [LICENSE](./LICENSE).
