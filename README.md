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
  <img src="https://img.shields.io/badge/version-v3.0.0-purple" alt="Version">
</p>

> Family Hub is a lightweight, self-hosted household collaboration app. It brings shopping, finance, chores, rewards, trip budgets, and an AI assistant into one shared family space. It is designed for long-running deployment on a home Mac mini, NAS, mini PC, or cloud server.

English documentation: [README.md](./README.md)

---

## Current Version: v3.0.0

Family Hub 3.0 focuses on automated accounting, bank sync, email-to-todo automation, and household AI operations. It is a major upgrade from manual family finance tracking to a review-first automation hub:

1. **Bill Import Center 3.0**
   - Supports WeChat Pay, Alipay, Apple Card, Chase, Amex, Citi, and generic bank CSV / XLSX / OFX / QFX imports.
   - Every imported row enters pending review first; nothing becomes a real expense until confirmed. Suspected duplicates are blocked by default.
   - Review rows can override category, description, date, amount, payer, and now split participants; confirmed rows create matching split records.
   - Rows can be manually ignored for the current batch; ignored rows are excluded from “Import all”.
   - Import details now open in an in-page modal window, keeping the batch list compact and making the review table easier to read.

2. **Bank Account Sync**
   - Supports Plaid Link for bank/credit-card accounts. Synced transactions still enter pending review instead of being auto-posted.
   - New accounts can set a start date. After each successful sync, the next start date keeps a one-day overlap to reduce missed delayed transactions.
   - Synced accounts can be renamed. The account-sync panel clarifies that Apple Card, WeChat, and Alipay expenses should use bill import.

3. **Smart Review and Household Rules**
   - The import center provides high-confidence filtering, smart review summaries, merchant/category suggestions, and household merchant-rule learning.
   - “Import all” only selects safe rows: no errors, no duplicates, and not ignored.

4. **Email-to-Todo and AI Ops Enhancements**
   - Adds Gmail / QQ / 163 IMAP app-password settings with connection tests, manual sync, enable/disable, and deletion.
   - Email sync is read-only and does not mark mail as read; AI decides whether a message should become a todo.
   - AI Agent, admin tooling, configuration, deployment, and related tests were also strengthened.

## v2.11.0

This release adds email-to-todo automation while keeping the Plaid real-account wording cleanup:

1. **AI email-to-todo automation**
   - Adds a Gmail / QQ / 163 IMAP app-password settings page under Settings → Email Todo Automation.
   - Sync opens mailboxes read-only and does not mark email as read; processed messages are deduplicated.
   - Email content is reviewed by the configured LLM before creating a todo. Created todos have no due date and include the source suffix, such as `（gmail）`.

2. **Automatic sync schedule**
   - Runs once at 08:30, then hourly from 09:00 through 23:00; no automatic sync runs from 00:00 through 08:29.
   - The frontend supports connection tests, manual sync, enable/disable, and deletion for mailbox configs.

3. **Plaid real-account wording**
   - The account-sync card now labels Plaid as either real accounts or Sandbox test accounts based on the configured environment.
   - Production uses “Connect real bank account” wording and removes Sandbox-only `user_good / pass_good` hints.
   - Plaid sync still keeps the review-first safety rule: transactions enter pending review before becoming real expenses.

## v2.10.7

This release cleans up Plaid connection copy so production clearly reads as real-bank linking instead of Sandbox testing.

## v2.10.6

This release moves account sync beyond the Demo provider by adding Plaid Sandbox linking while keeping the review-first accounting workflow:

1. **Plaid Sandbox linking**
   - Adds backend Plaid Link Token and public-token exchange endpoints.
   - Plaid bank/credit accounts become sync connections; access tokens stay backend-only and are never returned to the frontend.
   - The import center now includes a “Connect Plaid Sandbox” entry; Plaid’s default `user_good / pass_good` credentials can be used during Link testing.

2. **Plaid transaction sync**
   - `transactions/sync` imports new Plaid expense transactions only; income/refunds are excluded from expense import.
   - Plaid transactions still enter pending review first, so smart review and merchant-rule learning continue to apply.
   - The Plaid sync cursor is stored on each connection for incremental follow-up syncs.

## v2.10.5

This release continues the auto-accounting review workflow with smart high-confidence confirmation and stronger merchant-rule learning:

1. **Smart auto-accounting review**
   - Pending import batches now show a smart review summary for high-confidence rows, duplicates, and error rows.
   - Adds a one-click high-confidence confirm action that only posts rows with no duplicate warning, no parse error, complete category data, and confidence ≥ 85%.
   - The smart review groups candidate rows by merchant so the learned category/payer rules are visible before confirmation.

2. **Merchant rule learning 2.0**
   - Confirmed rows continue to learn family-level merchant → category/payer rules.
   - Later rows that match learned merchant rules become high-confidence suggestions and can enter the one-click confirmation flow.
   - Adds regression coverage for learning a merchant rule and then using it in smart review.

## v2.10.4

This release continues the auto-accounting and AI Agent accounting work, with focused split semantics, proposal-card sizing, model-output, and confirmation-card hotfixes:

1. **AI Agent split semantics and proposal-card hotfix**
   - “Split evenly / AA / half each” now defaults to a normal expense with split details, not a split-only settlement record.
   - The split-only flag is reserved for explicit “do not count in stats / settlement-only” requests.
   - The AI proposal card now uses about two-thirds of the viewport height for easier multi-expense review.

2. **AI Agent model output stability hotfix**
   - The prompt now explicitly forbids leaking English internal reasoning to the user.
   - OpenRouter calls now cap each model attempt separately so a slow model cannot consume the whole request budget.
   - If a model emits multiple `<action>` blocks, the backend merges them into one editable batch confirmation card.

3. **AI Agent multi-expense confirmation hotfix**
   - Expense-only `multi_action` responses are normalized into the richer editable batch-expense confirmation card.
   - The frontend no longer renders nested `steps` arrays as `[object Object]`; generic multi-step actions show a readable step summary instead.
   - The AI prompt now explicitly applies the same split participants to every expense in a multi-expense split request.

4. **AI split expense recognition**
   - The AI Agent can now recognize natural phrases such as “split evenly”, “AA”, “split with someone”, or “half each”.
   - Split expenses create an editable confirmation card with participant selection, per-person amounts, and a quick equal-split action.
   - The backend can infer equal shares when a split participant list is provided without explicit amounts, while still requiring user confirmation before writing.

5. **Auto-accounting stage 1: Bill Import Center**
   - Supports CSV / XLSX / OFX / QFX statement uploads.
   - Supports WeChat Pay, Alipay, Apple Card, Chase, Amex, Citi, and generic bank statements.
   - Uploaded files are parsed into review rows first; no real expense is created automatically.
   - Supports review-before-posting, category suggestions, payer suggestions, duplicate hints, and error-row handling.
   - Real expenses are created only after the user selects rows and confirms the import.
   - Stores batch, source, raw row, external transaction ID, and fingerprint fields as groundwork for future Plaid and email-attachment imports.

---

## Auto-accounting Stage 2

Stage 2 adds a Demo bank/card sync MVP. Synced transactions are converted into the same pending-review import batches used by file imports, so no expense is created until the user confirms it. Real Plaid/Finicity credentials can be wired in later without changing the review-first workflow.

## Features

| Module | Description | Status |
|---|---|---|
| 🛒 Shopping Lists | Multiple lists, item categories, store grouping, household collaboration | ✅ Available |
| 💰 Family Finance | Three-level categories, multi-currency expenses, splits, analytics, pending bill review | ✅ v2.9.0 |
| 📥 Automatic Accounting Import | CSV/XLSX/OFX/QFX parsing, AI/rule suggestions, duplicate blocking, review-before-posting | ✅ v2.9.0 |
| 🧹 Chores | Chore boards, recurring chores, completion rewards | ✅ Available |
| 🎁 Diamond Shop | Reward redemption, product management, purchase records | ✅ Available |
| ✈️ Trip Budgets | Trip budgets, travel expenses, summaries | ✅ Available |
| ✅ Todos | Household todos, member assignment, AI email-to-todo automation | ✅ v2.11.0 |
| 🤖 AI Agent | Custom name, natural-language household actions, confirmation-based sensitive writes | ✅ Available |
| 🎨 Themes | Classic theme and Purple Dream theme series | ✅ v2.9.0 |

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
- Build images before replacing running services, so a stuck build does not take production down
- Run migrations

If the deployment host cannot reach Docker Hub metadata and the backend build hangs on `python:3.11-slim`, use the local runtime-image rebuild path:

```bash
BACKEND_DOCKERFILE=Dockerfile.local ./deploy.sh --update
```

Update from a specific branch:

```bash
./deploy.sh --update --branch feature/family-hub-purple-auto-accounting-v2-20260510
```

---

## Manual Deployment

### 1. Prepare private runtime configuration

The public repository only ships sanitized example env files so users can see how to configure the app. Copy an example locally on the deployment machine, create the real `.env`, fill in private values, and never commit the real `.env` to Git. At minimum, configure:

- `DB_PASSWORD`: strong PostgreSQL password.
- `JWT_SECRET_KEY`: long random secret.
- `CORS_ORIGINS`: allowed frontend/API origins, including LAN hosts if needed.

Optional configuration:

- `OPENROUTER_API_KEY` / `AI_AGENT_MODEL`: AI Agent support.
- `ACCOUNTING_OPENROUTER_API_KEY` / `ACCOUNTING_AI_MODEL`: automated accounting classification; keep it separate from the AI Agent key when possible.
- Email-to-todo sync limits and scan settings: controls IMAP-to-todo automation.
- Bank aggregator credentials: keep them only in a private deployment `.env` or platform secret store. Plaid Client ID, Production secret, access tokens, and similar credentials must never be written into README examples, source code, git history, or the public repository.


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

- Always set the database password and JWT secret in the deployment machine's private `.env`.
- Do not commit any env-style files, database backups, or uploaded files to a public repository.
- Plaid Client ID, Production secret, access tokens, and other bank-aggregator credentials must live only in private deployment config or a secret manager; never include them in public README examples, source code, issues, or PR comments.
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

### v2.10.0

- Accounting AI tasks 1+2: added Plaid / Finicity / Teller provider shells and configuration status APIs; missing real-bank credentials now fail explicitly instead of falling back to demo data.
- Fixed household sync account ownership: connection uniqueness is now `family + owner_user + provider + external_account_id`, preventing multiple users from displaying or reusing the same account.
- Reworked the admin AI accounting panel with overview metrics, provider readiness, member search, status filters, account ownership, configuration source, fingerprint display, and delete confirmation.
- Admins can still configure, enable/disable, and delete member sync accounts on behalf of users; deletion is soft and preserves sync logs and imported expenses.

### v2.9.0

- Added user-owned sync configuration and admin-assisted setup: regular users manage their own accounts; admins can view, configure, enable/disable, and delete member sync accounts.
- Added frontend sync log visibility with latest status, fetched/new/duplicate/error counts, and recent history.
- Added sync architecture groundwork: provider abstraction, sync logs, account disable/soft-delete, and no-op repeated syncs.
- Repeated syncs no longer create redundant batches/rows; no-new-transaction runs return a null batch and create a log.
- Added deletion for recent unconfirmed import/sync batches, with protection for batches that already created real expenses.
- Added rollback for imported batches: only expenses linked to the batch are removed; manual expenses are preserved.
- Added Demo bank/card sync MVP for auto-accounting stage 2.
- Added sync connection model, migration, and API.
- Synced transactions now flow into pending review and reuse duplicate blocking, merchant rules, and AI/category suggestions.
- Scoped synced transaction fingerprints by provider/account to avoid external ID collisions.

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
