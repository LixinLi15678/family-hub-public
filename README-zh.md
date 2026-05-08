# 🏠 Family Hub - 家庭治愈管家

<p align="center">
  <img src="frontend/public/favicon.svg" alt="Family Hub Logo" width="120" height="120">
</p>

<p align="center">
  <strong>适合小家庭自托管使用的协作式生活管理应用。</strong>
</p>

<p align="center">
  购物清单 · 家庭记账 · 家务奖励 · 钻石商城 · 旅行预算 · AI Agent
</p>

<p align="center">
  <a href="./README.md">English README</a> ·
  <a href="./LICENSE">MIT License</a>
</p>

Family Hub 是一个轻量、自托管的全栈家庭协作应用，适合 2-5 人家庭长期使用。它把购物清单、家庭记账、家务奖励、钻石商城、旅行预算和 AI Agent 放在同一个系统里，方便家庭成员共同管理日常事务。

## 功能亮点

- **购物清单**：支持多清单、商品详情、商店/分类管理和多人协作。
- **家庭记账**：支持支出/收入、多币种、费用分摊和月度统计。
- **家务管理**：支持任务看板、重复任务、钻石奖励和完成历史。
- **钻石商城**：支持奖励商品、购买记录、库存和钻石流水。
- **旅行预算**：支持旅行计划、分类预算、旅行支出和均摊结算。
- **AI Agent**：通过后端调用 OpenRouter，写操作会先生成可编辑确认卡片，用户确认后再执行。
- **语言切换**：可在设置页切换界面语言。
- **管理员边界**：支持 `super_admin`、`admin`、`member` 三种角色；AI Agent 没有管理员操作权限。

## 当前版本

**v2.2.0 — 双语界面与管理员权限强化**

主要变化：

- 设置页新增界面语言切换。
- 每个用户可以自定义自己的 AI Agent 名字。
- AI Agent 不再拥有管理员操作权限。
- 家庭角色分为 `super_admin`、`admin`、`member`。
- 家庭创建者默认成为不可变更的 `super_admin`。
- 只有 `super_admin` 可以添加或移除管理员。
- 移除家庭成员时，前端需要二次确认。

## 技术栈

- **前端**：Vue 3、Vite、Pinia、TypeScript、SCSS
- **后端**：FastAPI、SQLAlchemy、Socket.IO
- **数据库**：PostgreSQL 15
- **部署**：Docker Compose、Nginx
- **AI**：后端通过 OpenRouter API 调用模型

## 快速开始

```bash
git clone https://github.com/LixinLi15678/family-hub-public.git family-hub
cd family-hub
./deploy.sh
```

部署脚本会检查依赖、创建或补全 `.env`、构建前端、启动容器、执行数据库迁移，并输出局域网访问地址。

### 更新已有部署

```bash
cd ~/family-hub
./deploy.sh --update
```

### deploy.sh 常用参数

| 参数 | 说明 |
|---|---|
| `--update`, `-u` | 备份、拉取最新代码、重建、重启并执行迁移。 |
| `--test`, `-t` | 更新模式，并在部署后运行后端测试。 |
| `--branch <name>`, `-b <name>` | 指定拉取分支，默认 `main`。 |

## 运行要求

- macOS 上的 Docker Desktop，或 Linux 上可用的 Docker + Docker Compose
- Node.js / npm
- Git

检查命令：

```bash
docker --version
docker-compose --version
npm --version
git --version
```

## 本地开发

后端：

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp env.example .env
alembic upgrade head
uvicorn app.main:app --reload
```

前端：

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

## 环境配置说明

- 不要提交真实 `.env` 文件。
- 配置从 `backend/env.example` 和 `frontend/.env.example` 开始。
- OpenRouter/API Key 只应保存在后端，不应暴露给前端。
- 这个 public 仓库是从 private upstream 导出的安全发布镜像。

## 项目结构

```text
family-hub/
├── backend/              # FastAPI 后端
│   ├── app/              # API routers、models、schemas、services
│   ├── migrations/       # Alembic 数据库迁移
│   └── tests/            # 后端测试
├── frontend/             # Vue 前端
│   └── src/              # 组件、页面、stores、工具函数
├── deploy.sh             # 部署 / 更新脚本
├── docker-compose.yml    # 本地 compose 配置
├── docker-compose.prod.yml
└── nginx.conf
```

## 安全建议

- 使用强 `SECRET_KEY` 和数据库密码。
- OpenRouter/API Key 只放在后端。
- 不要在没有 TLS、鉴权和网络控制的情况下直接暴露到公网。
- 大版本升级前先备份 PostgreSQL 数据。

## License

MIT License，见 [LICENSE](./LICENSE)。
