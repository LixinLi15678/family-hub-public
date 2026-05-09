# 🏠 Family Hub - 家庭治愈管家 / Family Healing Hub

<p align="center">
  <img src="frontend/public/favicon.svg" alt="Family Hub Logo" width="120" height="120">
</p>

<p align="center">
  <strong>面向 2-5 人家庭的协作式生活管理应用</strong><br>
  <strong>A collaborative life-management app for 2-5 person households</strong>
</p>

<p align="center">
  购物清单 · 家庭记账 · 家务奖励 · 钻石商城 · 旅行预算 · AI Agent<br>
  Shopping Lists · Family Finance · Chore Rewards · Diamond Shop · Trip Budgets · AI Agent
</p>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License"></a>
  <img src="https://img.shields.io/badge/frontend-Vue%203%20%2B%20Vite-42b883" alt="Frontend">
  <img src="https://img.shields.io/badge/backend-FastAPI-009688" alt="Backend">
  <img src="https://img.shields.io/badge/database-PostgreSQL-336791" alt="Database">
  <img src="https://img.shields.io/badge/deploy-Docker%20Compose-2496ED" alt="Docker Compose">
  <img src="https://img.shields.io/badge/version-v2.2.0-purple" alt="Version">
  <img src="https://img.shields.io/github/v/release/LixinLi15678/family-hub-public?display_name=tag" alt="Release">
</p>

> 轻量、自托管、适合家庭成员共同使用的协作式生活管理应用。支持购物清单、家庭记账、家务奖励、钻石商城、旅行预算、AI Agent 等模块，适合在局域网或自建服务器中长期使用。
>
> A lightweight, self-hosted collaborative app for family members. It includes shopping lists, family finance, chore rewards, a diamond shop, trip budgets, and an AI Agent for long-term use on a LAN or self-hosted server.

## 快速导航 / Quick Navigation

- [📌 当前版本 / Current Version](#当前版本--current-version)
- [✨ 项目简介 / Overview](#项目简介--overview)
- [🧩 功能概览 / Features](#功能概览--features)
- [🚀 快速开始 / Quick Start](#快速开始--quick-start)
- [🛠 手动部署说明 / Manual Deployment](#手动部署说明--manual-deployment)
- [🔐 安全建议 / Security Notes](#安全建议--security-notes)
- [🗂 项目结构 / Project Structure](#项目结构--project-structure)
- [💻 本地开发 / Local Development](#本地开发--local-development)
- [⭐ Star History](#star-history)

---

## 当前版本 / Current Version

**v2.2.0 — 管理员权限强化与多语言设置**

**v2.2.0 — stronger admin boundaries and language settings**

本版本强化权限边界、家庭成员管理与用户个性化设置：

This release strengthens permission boundaries, member management, and per-user personalization:

- **语言切换 / Language switch**：用户可在设置页切换界面语言。 / Users can switch the interface language in Settings.
- **AI Agent 自定义名称 / Custom AI Agent name**：每个用户都可以在设置页修改自己的 AI Agent 名字；悬浮入口、聊天面板标题、欢迎语与后端 system prompt 都会使用当前配置。 / Each user can customize their AI Agent name in Settings; the floating entry, chat panel title, welcome copy, and backend system prompt use the current value.
- **AI Agent 无管理员权限 / AI Agent has no admin permissions**：AI Agent 不再拥有任何管理员功能操作权限；涉及成员资产、成员移除、管理员任免等请求，只能引导用户手动进入管理员页面。 / The AI Agent has no admin-operation permissions. For member assets, member removal, admin appointment/removal, and similar requests, it only guides users to the admin page.
- **角色模型 / Role model**：家庭成员分为 `super_admin`、`admin`、`member`。家庭创建者默认是 `super_admin`。 / Family members use `super_admin`, `admin`, and `member` roles. The family creator is the default `super_admin`.
- **超级管理员不可变 / Immutable super admin**：`super_admin` 身份不可被更改或移除。 / The `super_admin` role cannot be changed or removed.
- **成员移除双重确认 / Double confirmation for member removal**：移除家庭成员时，前端会执行两次确认后才提交。 / Removing a family member requires two frontend confirmations before submission.
- **管理员任免限制 / Admin role management restriction**：只有 `super_admin` 可以添加或移除管理员；普通管理员仍可使用其他管理员工具。 / Only the `super_admin` can grant or revoke admin roles; regular admins can still use other admin tools.
- **AI 能力 / AI capabilities**：通过 OpenRouter 后端调用模型，API Key 不暴露给前端；支持自然语言聊天、家庭账务问答、单笔/多笔记账、关键词支出汇总、分类/月度统计、购物清单、家务、待办、收入/支出、钻石商城、旅行、家庭/用户、汇率与导出链接等非管理员模块。 / Models are called through OpenRouter on the backend, so API keys are not exposed to the frontend. The agent supports natural-language chat, finance Q&A, single/batch expense entry, keyword spending summaries, category/monthly statistics, shopping lists, chores, todos, income/expenses, diamond shop, trips, family/user info, exchange rates, and export links for non-admin modules.
- **安全确认 / Safe confirmation flow**：写操作采用确认优先流程；AI 只生成可编辑提案，用户确认后才调用后端执行。 / Write operations use a confirmation-first flow: the AI creates editable proposals, and backend execution happens only after user confirmation.
- **上下文控制 / Context controls**：AI Agent 请求超时与上下文窗口可配置，默认限制历史消息、记忆与列表数量，减少模型超时风险。 / AI Agent request timeouts and context windows are configurable; defaults limit message history, memory, and list sizes to reduce timeout risk.

---

## 项目简介 / Overview

Family Hub 是一个围绕家庭日常协作设计的全栈应用，适合自托管部署，供 2-5 位家庭成员共同使用。

Family Hub is a full-stack app designed for daily household collaboration. It is self-hosting friendly and intended for 2-5 family members.

当前项目包含以下核心模块：

Core modules include:

- **购物清单 / Shopping Lists**：支持多清单、分类管理、多人协作。 / Multiple lists, category/store organization, and collaboration.
- **家庭记账 / Family Finance**：支持三级分类、多币种、费用分摊与统计。 / Three-level categories, multi-currency records, expense splitting, and statistics.
- **家务管理 / Chores**：支持任务看板、重复任务、钻石奖励。 / Task boards, recurring chores, and diamond rewards.
- **钻石商城 / Diamond Shop**：支持奖励兑换、商品上架、购买记录。 / Reward redemption, product listings, and purchase records.
- **旅行预算 / Trip Budgets**：支持预算规划、支出跟踪与汇总。 / Budget planning, expense tracking, and summaries.
- **AI Agent**：支持自定义名称、自然语言操作与确认式写入，不具备管理员操作权限。 / Supports custom names, natural-language operations, and confirmation-based writes; it has no admin-operation permissions.

技术架构：

Architecture:

- **前端 / Frontend**：Vue 3 + Vite + Pinia + TypeScript
- **后端 / Backend**：FastAPI + SQLAlchemy + Socket.IO
- **数据库 / Database**：PostgreSQL 15
- **部署 / Deployment**：Docker Compose + Nginx

---

## 功能概览 / Features

| 模块 / Module | 说明 / Description | 当前状态 / Status |
|---|---|---|
| 🛒 购物清单 / Shopping Lists | 多清单管理、按商店分类、实时协作 / Multiple lists, store grouping, real-time collaboration | ✅ 可用 / Available |
| 💰 家庭记账 / Family Finance | 三级分类、多币种、费用分摊、统计分析 / Three-level categories, multi-currency, splits, analytics | ✅ 可用 / Available |
| 🧹 家务管理 / Chores | 任务看板、重复任务、奖励机制 / Task boards, recurring chores, rewards | ✅ 可用 / Available |
| 🎁 钻石商城 / Diamond Shop | 商品兑换、记录管理、奖励消费 / Product redemption, records, reward spending | ✅ 可用 / Available |
| ✈️ 旅行预算 / Trip Budgets | 预算规划、支出追踪、汇总统计 / Budget planning, expense tracking, summaries | ✅ 可用 / Available |
| 🤖 AI Agent | OpenRouter 驱动；支持自定义名称、自然语言家庭操作、确认式写入；明确禁止管理员操作 / OpenRouter-powered; supports custom names, natural-language household operations, confirmation-based writes; admin operations are explicitly forbidden | ✅ v2.2.0 |
| 🌐 多语言 / i18n | 设置页语言切换 / Language switch in Settings | ✅ v2.2.0 |

### 钻石与等级说明 / Diamonds and Levels

- **钻石余额**：主要通过完成家务或奖励行为获取，在商城中消耗。 / Diamond balances are mainly earned from chores or reward actions and spent in the shop.
- **等级体系**：基于累计消费计算。 / Levels are calculated from cumulative spending.
  - 商城消费会计入累计消费。 / Shop spending counts toward cumulative spending.
  - 记账支出会按汇率换算成人民币后，以 `1 RMB = 10 钻石` 计入累计消费。 / Expense records are converted to RMB by exchange rate, then counted as `1 RMB = 10 diamonds`.
  - 若启用了费用分摊，则累计消费归属到分摊成员，而非付款人。 / If splitting is enabled, cumulative spending is attributed to split members rather than the payer.
- **展示位置**：设置页、首页成员卡片、右上角用户菜单中会显示等级与进度。 / Levels and progress appear in Settings, dashboard member cards, and the top-right user menu.

---

## 快速开始 / Quick Start

如果你准备在一台长期运行的自托管设备上部署，推荐先阅读本文档，再根据自己的环境选择脚本部署或手动部署。

If you are deploying on an always-on self-hosted device, read this document first, then choose scripted or manual deployment for your environment.

### 方式一：一键部署（推荐）/ Option 1: One-command deployment (recommended)

```bash
cd ~/family-hub
./deploy.sh
```

脚本会自动完成：

The script automatically:

1. 检查 Docker / Node.js 依赖 / Checks Docker and Node.js dependencies
2. 获取服务器局域网 IP / Detects the server LAN IP
3. 生成或补全 `.env` / Generates or completes `.env`
4. 构建前端 / Builds the frontend
5. 启动数据库、后端、前端容器 / Starts database, backend, and frontend containers
6. 执行数据库迁移 / Runs database migrations
7. 输出局域网访问地址 / Prints the LAN access URL

### 更新部署 / Update deployment

```bash
cd ~/family-hub
./deploy.sh --update
```

更新流程会自动执行：

The update flow automatically:

- 备份数据库（若服务已运行，保留最近 10 份） / Backs up the database if services are running and keeps the latest 10 backups
- 拉取最新代码 / Pulls latest code
- 重建前端 / Rebuilds the frontend
- 重启服务 / Restarts services
- 执行数据库迁移 / Runs migrations

### deploy.sh 参数说明 / deploy.sh options

| 参数 / Option | 说明 / Description |
|---|---|
| `--update` / `-u` | 更新模式：备份 → git pull → 重建 → 迁移 / Update mode: backup → git pull → rebuild → migrate |
| `--test` / `-t` | 更新模式 + 部署完成后运行后端测试 / Update mode plus backend tests after deployment |
| `--branch <name>` / `-b <name>` | 指定 git pull 的分支（默认 `main`） / Git branch to pull; default is `main` |

---

## 运行环境要求 / Requirements

部署前请确保机器上已安装：

Before deployment, make sure the machine has:

- **Docker Desktop**（macOS）或可用的 Docker + Docker Compose 环境 / Docker Desktop on macOS or a working Docker + Docker Compose environment
- **Node.js / npm**
- **Git**（通常系统已预装） / Git, usually preinstalled

可先执行以下命令检查：

Check with:

```bash
docker --version
docker-compose --version
npm --version
git --version
```

---

## 部署架构 / Deployment Architecture

```text
                    ┌─────────────────────────────────────┐
                    │            外部访问（可选）          │
                    │    通过 Tailscale / 内网穿透接入      │
                    └──────────────┬──────────────────────┘
                                   │
┌──────────────────────────────────┼──────────────────────────────────┐
│                             家庭局域网                               │
│                                  │                                  │
│    ┌─────────┐  ┌─────────┐  ┌──┴───────┐  ┌─────────┐             │
│    │  Phone  │  │  Tablet │  │  Server  │  │ Desktop │             │
│    │ Browser │  │ Browser │  │ Self-host│  │ Browser │             │
│    └────┬────┘  └────┬────┘  └──────────┘  └────┬────┘             │
│         │            │            │              │                  │
│         └────────────┴─────┬──────┴──────────────┘                  │
│                            │                                        │
│                    http://<server-ip>                             │
└─────────────────────────────────────────────────────────────────────┘
```

容器职责如下：

Container roles:

- **db**：PostgreSQL 15
- **backend**：FastAPI + Socket.IO API 服务 / FastAPI + Socket.IO API service
- **frontend**：Nginx 托管前端构建产物 / Nginx serving the frontend build output

---

## 手动部署说明 / Manual Deployment

如果你不想使用一键脚本，也可以手动完成部署。

If you do not want to use the deployment script, deploy manually as follows.

### 1）克隆项目 / Clone the project

```bash
cd ~
git clone <your-repository-url> family-hub
cd family-hub
```

### 2）配置环境变量 / Configure environment variables

项目根目录下创建 `.env`：

Create `.env` in the project root:

```bash
cat > .env << 'EOF'
DB_PASSWORD=your-db-password
JWT_SECRET_KEY=your-random-secret-key

# AI Agent (OpenRouter) — v2.0+
OPENROUTER_API_KEY=your-openrouter-api-key
OPENROUTER_BASE_URL=https://openrouter.ai/api/v1
AI_AGENT_MODEL=minimax/minimax-m2.5:free
AI_AGENT_FALLBACK_MODELS='["tencent/hy3-preview:free","nvidia/nemotron-3-super-120b-a12b:free"]'
AI_AGENT_REQUEST_TIMEOUT_SECONDS=50
OPENROUTER_MODEL_TIMEOUT_SECONDS=55
OPENROUTER_CONNECT_TIMEOUT_SECONDS=10
AI_AGENT_CONTEXT_MESSAGE_LIMIT=12
AI_AGENT_MEMORY_LIMIT=8
AI_AGENT_CONTEXT_ITEM_LIMIT=30
EOF
```

建议使用随机密钥：

Use a random secret:

```bash
openssl rand -hex 32
```

> 注意：如果数据库卷已经存在，后续修改 `DB_PASSWORD` 时要确保和数据库当前密码保持一致，否则后端将无法连接数据库。
>
> Note: if the database volume already exists, later changes to `DB_PASSWORD` must match the current database password or the backend cannot connect.
>
> AI Agent 的 `OPENROUTER_API_KEY` 只应配置在后端 `.env` 中，不能写入前端环境变量或浏览器代码。
>
> The AI Agent `OPENROUTER_API_KEY` must only be configured in the backend `.env`; never put it in frontend environment variables or browser code.
>
> AI Agent 的行为说明维护在 `backend/app/prompts/family_hub_agent.md`。调整职责、能力、确认规则或示例问法时，优先修改这份说明。
>
> AI Agent instructions live in `backend/app/prompts/family_hub_agent.md`. Prefer updating that file when changing responsibilities, abilities, confirmation rules, or examples.
>
> 所有会修改数据库的 AI 动作都需要二次确认；查询类操作可以直接执行。
>
> All AI actions that modify the database require confirmation; read-only queries may run directly.

### 3）构建前端 / Build the frontend

部署脚本会自动写入 `frontend/.env.production`，其格式如下：

The deployment script writes `frontend/.env.production` automatically in this format:

```bash
VITE_API_URL=http://<server-ip>/api/v1
```

手动构建示例：

Manual build example:

```bash
cd frontend
# 将 IP 替换为服务器的实际局域网 IP
# Replace the IP with the actual LAN IP of the server
echo "VITE_API_URL=http://<server-ip>/api/v1" > .env.production
npm ci
npm run build
cd ..
```

### 4）启动服务 / Start services

```bash
docker-compose -f docker-compose.prod.yml up -d --build
```

### 5）执行数据库迁移 / Run database migrations

```bash
docker-compose -f docker-compose.prod.yml exec -T backend \
  env DATABASE_URL="postgresql+asyncpg://postgres:${DB_PASSWORD}@db:5432/family_hub" \
  alembic upgrade head
```

### 6）验证服务 / Verify services

```bash
curl http://localhost:8000/health
```

预期返回类似：

Expected response:

```json
{"status":"healthy","service":"Family Hub"}
```

---

## 默认访问方式 / Default Access

部署成功后，局域网内设备可通过以下地址访问：

After deployment, LAN devices can access:

- **应用主页 / App**：`http://<server-ip>`
- **API 文档 / API docs**：`http://<server-ip>:8000/api/docs`

获取当前服务器 IP：

Get the current server IP:

```bash
ipconfig getifaddr en0
```

Linux 常见方式：

Common Linux method:

```bash
hostname -I | awk '{print $1}'
```

macOS 可尝试：

On macOS, try:

```bash
ipconfig getifaddr en0
```

---

## 局域网部署建议 / LAN Deployment Tips

建议为服务器设置固定 IP，避免设备重启或路由器重新分配地址后前端 API 地址失效。

Set a fixed IP for the server to avoid frontend API URL failures after reboot or DHCP reassignment.

可选方式：

Options:

1. **在路由器中做 DHCP 绑定**（推荐） / Configure DHCP reservation on the router (recommended)
2. **在 macOS 中设置静态 IP** / Set a static IP in macOS

如果 IP 发生变化，需要重新构建前端，使 `VITE_API_URL` 与新的地址保持一致。

If the IP changes, rebuild the frontend so `VITE_API_URL` matches the new address.

---

## 外网访问（可选）/ External Access (optional)

如果希望在外网访问，可以使用 **Tailscale**、反向代理或其他安全隧道方案。

For external access, use **Tailscale**, a reverse proxy, or another secure tunneling solution.

推荐 Tailscale 的原因：

Why Tailscale is recommended:

- 配置简单 / Easy setup
- 相对安全 / Safer than direct public exposure
- 适合家庭设备互联 / Good for household device networking
- 无需直接暴露家庭公网端口 / No need to expose home public ports directly

基本步骤：

Basic steps:

1. 在服务器上安装 Tailscale / Install Tailscale on the server
2. 在手机、平板、电脑上安装 Tailscale / Install Tailscale on phones, tablets, and computers
3. 使用同一个账号登录 / Sign in with the same account
4. 通过分配到的 `100.x.x.x` 地址访问服务 / Access the service through the assigned `100.x.x.x` address

例如：

Example:

```text
http://100.x.x.x
```

启用 MagicDNS 后，也可用设备名访问。

With MagicDNS enabled, you can also use the device name.

---

## 安全建议 / Security Notes

- **不要暴露 PostgreSQL 5432 端口到公网** / Do not expose PostgreSQL port 5432 to the public internet.
- 为 `DB_PASSWORD` 和 `JWT_SECRET_KEY` 使用强随机值 / Use strong random values for `DB_PASSWORD` and `JWT_SECRET_KEY`.
- 若对公网开放访问，请在反向代理或入口层配置 **HTTPS** / If exposing externally, configure **HTTPS** at the reverse proxy or ingress layer.
- `.env`、数据库备份、上传目录、日志文件不要提交到公共仓库 / Do not commit `.env`, database backups, upload directories, or log files to public repositories.
- `OPENROUTER_API_KEY` 只应保存在后端环境中 / Keep `OPENROUTER_API_KEY` only in backend environment configuration.
- 在首次公开前，轮换任何可能曾进入 git 历史的真实密钥 / Before publishing, rotate any real secrets that may have entered git history.

---

## 数据与持久化 / Data and Persistence

当前生产部署中使用了两个 Docker Volume：

Production deployment uses two Docker volumes:

- `postgres_data`：保存 PostgreSQL 数据 / Stores PostgreSQL data
- `uploads_data`：保存上传文件（如商品图片等） / Stores uploaded files such as product images

这意味着容器重建后数据不会因容器删除而直接丢失；只要不主动删除 volume，数据库与上传文件可保留。

This means rebuilding containers does not delete data directly. Databases and uploads remain as long as the volumes are not removed.

> 注意：执行 `docker-compose down -v` 会同时删除卷数据，请谨慎使用。
>
> Warning: `docker-compose down -v` deletes volume data too. Use it carefully.

---

## 常用运维命令 / Common Operations

### 查看服务状态 / Check service status

```bash
docker-compose -f docker-compose.prod.yml ps
```

### 查看日志 / View logs

```bash
# 查看全部日志
# View all logs
docker-compose -f docker-compose.prod.yml logs -f

# 查看后端日志
# View backend logs
docker-compose -f docker-compose.prod.yml logs -f backend

# 查看数据库日志
# View database logs
docker-compose -f docker-compose.prod.yml logs -f db
```

### 重启服务 / Restart services

```bash
docker-compose -f docker-compose.prod.yml restart
```

### 停止服务 / Stop services

```bash
docker-compose -f docker-compose.prod.yml down
```

### 重新构建并启动 / Rebuild and start

```bash
docker-compose -f docker-compose.prod.yml up -d --build
```

---

## 数据库备份与恢复 / Database Backup and Restore

### 手动备份 / Manual backup

```bash
docker-compose -f docker-compose.prod.yml exec -T db \
  pg_dump -U postgres family_hub > backup_$(date +%Y%m%d_%H%M%S).sql
```

### 恢复备份 / Restore backup

```bash
cat backup_20241203_120000.sql | docker-compose -f docker-compose.prod.yml exec -T db \
  psql -U postgres family_hub
```

### 使用部署脚本自动备份 / Automatic backups from deploy script

执行以下命令时，脚本会在服务已运行且数据库可用的前提下，将备份写入项目目录下的 `backups/` 文件夹，并默认只保留最近 **10** 份备份。

When the command below runs, the script writes backups to `backups/` if services and the database are available, keeping the latest **10** backups by default.

```bash
./deploy.sh --update
```

---

## 历史记账数据回填（等级累计消费）/ Historical Expense Backfill for Levels

如果你是从旧版本升级到带“等级/累计消费”逻辑的新版本，并希望历史记账数据也纳入累计消费，可在迁移后执行回填脚本。

If upgrading from an older version to one with level/cumulative-spending logic, run the backfill after migrations to include historical expenses.

### dry-run

```bash
docker-compose -f docker-compose.prod.yml exec -T backend \
  python scripts/backfill_expense_diamond_spends.py --dry-run
```

### 全量重建回填 / Full reset backfill

```bash
docker-compose -f docker-compose.prod.yml exec -T backend \
  python scripts/backfill_expense_diamond_spends.py --reset-all
```

---

## 开机自启动建议 / Startup Recommendations

### 方式一：使用 Docker Desktop 自动启动（推荐）/ Option 1: Docker Desktop auto-start (recommended)

1. 打开 Docker Desktop / Open Docker Desktop
2. 进入 Settings > General / Go to Settings > General
3. 启用 **Start Docker Desktop when you log in** / Enable **Start Docker Desktop when you log in**
4. 项目中的容器设置了 `restart: always`，Docker 恢复后服务会随之启动 / Containers use `restart: always`, so services start when Docker is available

### 方式二：自定义启动脚本（备选）/ Option 2: custom startup script (alternative)

```bash
cat > ~/start-family-hub.sh << 'EOF'
#!/bin/bash
cd ~/family-hub
docker-compose -f docker-compose.prod.yml up -d
EOF

chmod +x ~/start-family-hub.sh
```

然后将其加入系统登录项。

Then add it to system login items.

---

## 常见问题排查 / Troubleshooting

### 1. 局域网其他设备无法访问主页 / Other LAN devices cannot access the app

优先检查：

Check first:

```bash
docker-compose -f docker-compose.prod.yml ps
ipconfig getifaddr en0
curl http://localhost:8000/health
```

还需要确认：

Also confirm:

- 服务器与访问设备处于同一局域网 / Server and client are on the same LAN
- macOS 防火墙未拦截对应端口 / macOS firewall is not blocking the port
- 当前访问 IP 与前端构建时使用的 IP 一致 / Access IP matches the IP used when building the frontend

### 2. 页面能打开，但接口请求失败 / Page opens but API requests fail

通常是前端中的 `VITE_API_URL` 配置与实际 IP 不一致。

Usually `VITE_API_URL` in the frontend does not match the real IP.

检查：

Check:

```bash
cd frontend
cat .env.production
```

如需修复：

To fix:

```bash
npm run build
cd ..
docker-compose -f docker-compose.prod.yml restart frontend
```

如果希望最省事，直接重新执行：

For the simplest path, rerun:

```bash
./deploy.sh
```

### 3. 数据库连接失败 / Database connection failed

检查数据库容器：

Check the database container:

```bash
docker-compose -f docker-compose.prod.yml ps db
docker-compose -f docker-compose.prod.yml logs db
```

还应确认：

Also confirm:

- `.env` 中的 `DB_PASSWORD` 是否存在 / `DB_PASSWORD` exists in `.env`
- `DB_PASSWORD` 是否与已有数据库卷中的密码一致 / `DB_PASSWORD` matches the password in the existing database volume
- 后端容器是否已成功启动 / Backend container started successfully

### 4. 更新时迁移失败 / Migration failed during update

可先查看日志：

View logs first:

```bash
docker-compose -f docker-compose.prod.yml logs -f backend
```

也可手动执行迁移：

Or run migration manually:

```bash
docker-compose -f docker-compose.prod.yml exec -T backend \
  env DATABASE_URL="postgresql+asyncpg://postgres:${DB_PASSWORD}@db:5432/family_hub" \
  alembic upgrade head
```

### 5. 如何完全重置 / Full reset

⚠️ **以下操作会删除数据库和上传文件，请务必先备份。**

⚠️ **The following commands delete the database and uploaded files. Back up first.**

```bash
docker-compose -f docker-compose.prod.yml down -v
docker-compose -f docker-compose.prod.yml up -d --build
```

然后重新执行数据库迁移。

Then rerun database migrations.

---

## 项目结构 / Project Structure

```text
family-hub/
├── backend/                    # FastAPI 后端 / FastAPI backend
│   ├── app/                    # 应用代码 / app code
│   ├── migrations/             # Alembic 迁移文件 / Alembic migrations
│   ├── tests/                  # 测试代码 / tests
│   ├── alembic.ini
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/                   # Vue 3 前端 / Vue 3 frontend
│   ├── public/
│   ├── src/
│   ├── dist/                   # 构建产物 / build output
│   └── package.json
├── backups/                    # 更新脚本自动生成的数据库备份（如存在） / deploy-script backups if any
├── docker-compose.yml          # 开发环境配置 / development compose config
├── docker-compose.prod.yml     # 生产环境配置 / production compose config
├── nginx.conf                  # Nginx 配置 / Nginx config
├── deploy.sh                   # 一键部署 / 更新脚本 / deploy/update script
├── IMPROVEMENT-TASKS.md        # 开发任务清单 / development task list
└── README.md                   # 项目说明 / project documentation
```

---

## 技术栈 / Tech Stack

| 层级 / Layer | 技术 / Technologies |
|---|---|
| 前端 / Frontend | Vue 3、Vite、Pinia、Vue Router、TypeScript、Axios、Socket.IO Client、Chart.js |
| 后端 / Backend | FastAPI、SQLAlchemy、Alembic、python-socketio、APScheduler |
| 数据库 / Database | PostgreSQL 15 |
| 部署 / Deployment | Docker Compose、Nginx |

---

## 适合谁使用 / Who This Is For

这个项目更适合以下场景：

This project fits scenarios such as:

- 家庭内部共用的生活管理系统 / A shared household life-management system
- 使用一台常开设备做家庭服务器 / Using an always-on device as a home server
- 希望通过浏览器在手机、平板、电脑上统一访问 / Accessing the same app from phones, tablets, and computers through browsers
- 希望后续逐步扩展到外网访问或更完整的家庭数字中枢 / Gradually extending to external access or a fuller family digital hub

---

## 本地开发 / Local Development

```bash
# 启动后端 + 数据库（开发环境）
# Start backend + database for development
docker-compose up -d

# 启动前端开发服务器
# Start the frontend dev server
cd frontend
npm install
npm run dev
```

---

<p align="center">Made with ❤️ for families</p>

---

## Star History

<a href="https://www.star-history.com/?repos=LixinLi15678%2Ffamily-hub-public&type=date&legend=top-left">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/image?repos=LixinLi15678/family-hub-public&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/image?repos=LixinLi15678/family-hub-public&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/image?repos=LixinLi15678/family-hub-public&type=date&legend=top-left" />
 </picture>
</a>
