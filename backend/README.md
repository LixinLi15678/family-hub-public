# Family Hub Backend / 后端服务

家庭管理应用后端服务，基于 FastAPI、PostgreSQL 与 Socket.IO。

Backend service for the Family Hub household app, built with FastAPI, PostgreSQL, and Socket.IO.

## 技术栈 / Tech Stack

- **框架 / Framework**: FastAPI >= 0.100
- **ORM**: SQLAlchemy >= 2.0
- **数据库 / Database**: PostgreSQL >= 15
- **实时通信 / Realtime**: python-socketio >= 5.0
- **异步服务器 / ASGI server**: Uvicorn >= 0.23
- **任务调度 / Scheduler**: APScheduler >= 3.10
- **认证 / Auth**: PyJWT >= 2.8
- **AI Agent**: OpenRouter-compatible API, backend-only API key storage

## v2.2.0 重点 / v2.2.0 Highlights

- 用户可保存自己的 AI Agent 名字，后端会把名称注入 Agent system prompt。 / Users can save a custom AI Agent name; the backend injects it into the Agent system prompt.
- AI Agent 不具备管理员操作权限，不可移除成员、任免管理员或修改成员资产。 / The AI Agent has no admin-operation permissions and cannot remove members, change admin roles, or modify member assets.
- 家庭角色为 `super_admin`、`admin`、`member`。 / Family roles are `super_admin`, `admin`, and `member`.
- 家庭创建者默认是 `super_admin`，且 `super_admin` 不可被更改或移除。 / The family creator is the default `super_admin`, and that role cannot be changed or removed.
- 只有 `super_admin` 可以添加或移除管理员；普通管理员可使用其他管理员工具。 / Only the `super_admin` can grant or revoke admin roles; regular admins may use other admin tools.
- 成员移除由前端执行双重确认，后端仍负责权限校验。 / Member removal uses frontend double confirmation while the backend still enforces authorization.

## 项目结构 / Project Structure

```text
backend/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI 应用入口 / FastAPI app entry
│   ├── config.py            # 配置管理 / configuration
│   ├── database.py          # 数据库连接 / database connection
│   ├── scheduler.py         # 定时任务 / scheduled jobs
│   ├── models/              # SQLAlchemy 模型 / SQLAlchemy models
│   ├── schemas/             # Pydantic 模式 / Pydantic schemas
│   ├── routers/             # API 路由 / API routers
│   ├── services/            # 业务逻辑 / business logic
│   ├── socket/              # Socket.IO 处理 / Socket.IO handlers
│   └── utils/               # 工具函数 / utilities
├── migrations/              # Alembic 迁移 / Alembic migrations
├── tests/                   # 测试 / tests
├── requirements.txt
├── Dockerfile
└── docker-compose.yml
```

## 快速开始 / Quick Start

### 使用 Docker Compose（推荐）/ Docker Compose (recommended)

```bash
# 启动所有服务 (数据库 + 后端)
# Start all services (database + backend)
docker-compose up -d

# 查看日志
# View logs
docker-compose logs -f backend

# 停止服务
# Stop services
docker-compose down
```

### 本地开发 / Local Development

1. 创建虚拟环境： / Create a virtual environment:

```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# 或 venv\Scripts\activate  # Windows
```

2. 安装依赖： / Install dependencies:

```bash
pip install -r requirements.txt
```

3. 配置环境变量： / Configure environment variables:

```bash
cp env.example .env
# 编辑 .env 文件配置数据库等参数
# Edit .env for database and other settings
```

常用 AI Agent 配置键：

Common AI Agent config keys:

```env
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
```

4. 启动 PostgreSQL 数据库。 / Start PostgreSQL.

5. 运行数据库迁移： / Run database migrations:

```bash
alembic upgrade head
```

6. 启动开发服务器： / Start the development server:

```bash
uvicorn app.main:socket_app --reload --host 0.0.0.0 --port 8000
```

## API 文档 / API Docs

启动服务后访问：

After startup, visit:

- Swagger UI: http://localhost:8000/api/docs
- ReDoc: http://localhost:8000/api/redoc

## API 端点总览 / API Endpoint Overview

### 认证 `/api/v1/auth` / Auth

- POST `/register` - 用户注册 / Register
- POST `/login` - 用户登录 / Login
- POST `/refresh` - 刷新 Token / Refresh token
- POST `/logout` - 登出 / Logout

### 家庭管理 `/api/v1/families` / Families

- POST `/` - 创建家庭 / Create family
- GET `/me` - 获取当前家庭 / Get current family
- POST `/join` - 加入家庭 / Join family
- GET `/members` - 获取成员列表 / List members
- PUT `/invite-code` - 更新邀请码 / Update invite code

### 管理员工具 `/api/v1/admin` / Admin Tools

- 管理员工具仅供有权限的用户使用。 / Admin tools are only for authorized users.
- `super_admin` 不可被移除或降级。 / `super_admin` cannot be removed or demoted.
- 只有 `super_admin` 可以管理 `admin` 角色。 / Only `super_admin` can manage the `admin` role.
- AI Agent 不允许调用管理员操作。 / The AI Agent is not allowed to call admin operations.

### 购物清单 `/api/v1/shopping` / Shopping

- GET/POST `/stores` - 商店管理 / Store management
- GET/POST `/lists` - 清单管理 / List management
- GET/POST/PATCH/DELETE `/items` - 商品管理 / Item management

### 记账 `/api/v1/expenses` / Expenses

- GET/POST `/categories` - 分类管理 / Category management
- GET/POST/PUT/DELETE `/` - 支出记录 / Expense records
- POST `/{id}/splits` - 费用分摊 / Expense splits
- GET `/stats/monthly` - 月度统计 / Monthly stats

### 收入 `/api/v1/incomes` / Incomes

- GET/POST/PUT/DELETE `/` - 收入记录 / Income records
- GET `/stats/monthly` - 月度统计 / Monthly stats

### 汇率 `/api/v1/currencies` / Currencies

- GET `/` - 获取货币列表 / List currencies
- GET `/exchange-rates` - 获取汇率 / Get exchange rates
- POST `/exchange-rates/refresh` - 刷新汇率 / Refresh exchange rates

### 家务 `/api/v1/chores` / Chores

- GET/POST/PUT/DELETE `/` - 家务任务 / Chore tasks
- POST `/{id}/complete` - 完成任务 / Complete task
- GET `/history` - 完成历史 / Completion history

### 钻石商城 `/api/v1/products` / Diamond Shop

- GET/POST/PUT/DELETE `/` - 商品管理 / Product management
- POST `/{id}/purchase` - 购买商品 / Purchase product

### 旅行预算 `/api/v1/trips` / Trips

- GET/POST/PUT/DELETE `/` - 旅行计划 / Trip plans
- POST `/{id}/budgets` - 预算分配 / Budget allocation
- POST `/{id}/expenses` - 旅行支出 / Trip expenses
- GET `/{id}/stats` - 预算统计 / Budget stats

### 用户 `/api/v1/users` / Users

- GET/PATCH `/me` - 个人信息；包含用户可配置项，如 AI Agent 名字 / Profile, including user settings such as AI Agent name
- GET `/me/points` - 钻石余额 / Diamond balance
- GET `/me/transactions` - 钻石流水 / Diamond transactions
- GET `/me/purchases` - 已购商品 / Purchases

## Socket.IO 事件 / Socket.IO Events

### 购物清单 / Shopping

- `shopping:item_added` - 商品添加 / Item added
- `shopping:item_updated` - 商品更新 / Item updated
- `shopping:item_checked` - 商品勾选 / Item checked
- `shopping:item_deleted` - 商品删除 / Item deleted

### 记账 / Expenses

- `expense:created` - 支出创建 / Expense created
- `expense:updated` - 支出更新 / Expense updated
- `expense:deleted` - 支出删除 / Expense deleted

### 家务 / Chores

- `chore:created` - 任务创建 / Chore created
- `chore:completed` - 任务完成 / Chore completed
- `chore:updated` - 任务更新 / Chore updated

### 钻石 / Diamonds

- `points:updated` - 钻石更新 / Points updated
- `product:purchased` - 商品购买 / Product purchased

## 定时任务 / Scheduled Jobs

| 任务 / Job | 频率 / Frequency | 描述 / Description |
|---|---|---|
| 汇率更新 / Exchange-rate update | 每 6 小时 / Every 6 hours | 从 API 获取最新汇率 / Fetch latest exchange rates |
| 钻石过期 / Diamond expiration | 每日凌晨 / Daily at midnight | 清理 90 天未使用钻石 / Clear diamonds unused for 90 days |
| 重复家务 / Recurring chores | 每日凌晨 / Daily at midnight | 生成周期性家务任务 / Generate recurring chores |
| 数据备份 / Data backup | 每日凌晨 / Daily at midnight | 备份数据库 / Back up database |

## 测试 / Tests

```bash
# 运行所有测试
# Run all tests
pytest

# 运行带覆盖率报告的测试
# Run tests with coverage
pytest --cov=app tests/
```

## 部署 / Deployment

### Self-hosted deployment / 自托管部署

1. 安装 Docker 和 Docker Compose。 / Install Docker and Docker Compose.
2. 克隆项目到服务器。 / Clone the project to the server.
3. 配置 `.env` 文件。 / Configure `.env`.
4. 运行 `docker-compose up -d`。 / Run `docker-compose up -d`.

### 生产环境注意事项 / Production Notes

- 更改 `JWT_SECRET_KEY` 为强随机字符串。 / Change `JWT_SECRET_KEY` to a strong random string.
- 配置 PostgreSQL 数据库密码。 / Configure the PostgreSQL password.
- 设置正确的 `CORS_ORIGINS`。 / Set correct `CORS_ORIGINS`.
- 配置 HTTPS。 / Configure HTTPS.
- 设置日志记录。 / Configure logging.
- `OPENROUTER_API_KEY` 只放在后端环境变量中。 / Keep `OPENROUTER_API_KEY` only in backend environment variables.

## License / 许可证

MIT
