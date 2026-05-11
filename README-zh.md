# 🏠 Family Hub - 家庭治愈管家

<p align="center">
  <img src="frontend/public/favicon.svg" alt="Family Hub Logo" width="120" height="120">
</p>

<p align="center">
  <strong>面向 2-5 人家庭的自托管协作式生活管理应用</strong>
</p>

<p align="center">
  购物清单 · 家庭记账 · 自动记账导入 · 家务奖励 · 钻石商城 · 旅行预算 · AI Agent · 紫色梦幻主题
</p>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue.svg" alt="License"></a>
  <img src="https://img.shields.io/badge/frontend-Vue%203%20%2B%20Vite-42b883" alt="Frontend">
  <img src="https://img.shields.io/badge/backend-FastAPI-009688" alt="Backend">
  <img src="https://img.shields.io/badge/database-PostgreSQL-336791" alt="Database">
  <img src="https://img.shields.io/badge/deploy-Docker%20Compose-2496ED" alt="Docker Compose">
  <img src="https://img.shields.io/badge/version-v2.5.0-purple" alt="Version">
</p>

> Family Hub 是一个轻量、自托管、适合家庭成员共同使用的生活协作应用。它把购物、记账、家务、奖励、旅行预算和 AI 助手放在同一个家庭空间里，适合部署在家里的 Mac mini、NAS、迷你主机或云服务器上长期使用。

English documentation: [README_EN.md](./README_EN.md)

---

## 当前版本：v2.5.0

本版本完成两条主线：

1. **重新设计紫色梦幻系列主题**
   - 新增/完善 `purple-dream` 主题体验。
   - 优化主题状态、用户偏好保存与页面视觉一致性。
   - 让家庭空间更偏柔和、梦幻、治愈的视觉风格。

2. **完成自动记账第一部分：账单导入中心**
   - 支持上传 CSV / XLSX / OFX / QFX 账单文件。
   - 支持微信支付、支付宝、Apple Card、Chase、Amex、Citi 与通用银行账单来源。
   - 上传后先解析为待确认记录，不会自动写入正式支出。
   - 支持入账前预览、分类建议、付款人建议、重复项提示、错误行提示。
   - 用户勾选并确认后，才会创建正式支出记录。
   - 为后续 Plaid 银行聚合与邮箱附件自动导入预留了批次、来源、原始行、外部交易号和指纹字段。

---

## 功能概览

| 模块 | 说明 | 状态 |
|---|---|---|
| 🛒 购物清单 | 多清单、商品分类、商店维度、家庭协作 | ✅ 可用 |
| 💰 家庭记账 | 三级分类、多币种、费用分摊、统计分析、账单导入 | ✅ v2.5.0 |
| 📥 账单导入中心 | CSV/XLSX/OFX/QFX 文件解析、去重提示、预览确认入账 | ✅ v2.5.0 |
| 🧹 家务管理 | 家务看板、重复任务、完成奖励 | ✅ 可用 |
| 🎁 钻石商城 | 奖励兑换、商品管理、购买记录 | ✅ 可用 |
| ✈️ 旅行预算 | 旅行预算、支出记录、统计汇总 | ✅ 可用 |
| 🤖 AI Agent | 自定义名称、自然语言家庭操作、敏感写入二次确认 | ✅ 可用 |
| 🎨 主题系统 | 经典主题与紫色梦幻系列主题 | ✅ v2.5.0 |

---

## 自动记账第一阶段说明

自动记账目前采用“安全优先”的导入流程：

```text
账单文件 → 解析 → 去重/分类/成员建议 → 预览确认 → 正式入账
```

支持文件类型：

- `.csv`
- `.xlsx`
- `.ofx`
- `.qfx`

支持来源：

- 自动识别
- 微信支付
- 支付宝
- Apple Card
- Chase
- Amex
- Citi
- 其他银行

当前阶段不会直接连接银行账户，也不会在用户确认前自动创建支出。疑似重复项默认不允许直接入账，以避免误重复。

---

## 技术栈

- **前端**：Vue 3 + Vite + Pinia + TypeScript
- **后端**：FastAPI + SQLAlchemy + Socket.IO
- **数据库**：PostgreSQL 15
- **部署**：Docker Compose + Nginx
- **AI**：OpenRouter 接入，可配置模型与回退模型

---

## 快速开始

### 方式一：一键部署（推荐）

```bash
cd ~/family-hub
./deploy.sh
```

部署脚本会自动：

1. 检查 Docker / Node.js 等依赖
2. 获取服务器局域网 IP
3. 生成或补全 `.env`
4. 构建前端
5. 启动 PostgreSQL、后端、前端容器
6. 执行数据库迁移
7. 输出局域网访问地址

### 更新部署

```bash
cd ~/family-hub
./deploy.sh --update
```

更新流程会执行：

- 备份数据库（若服务已运行）
- 拉取最新代码
- 重建前端
- 重启服务
- 执行数据库迁移

指定分支更新：

```bash
./deploy.sh --update --branch feature/family-hub-purple-auto-accounting-v2-20260510
```

---

## 手动部署

### 1. 准备环境变量

```bash
cp .env.example .env
```

至少需要配置：

```env
DB_PASSWORD=请换成强密码
JWT_SECRET_KEY=请换成随机长密钥
CORS_ORIGINS=["http://localhost","http://你的局域网IP"]
```

如需 AI Agent：

```env
OPENROUTER_API_KEY=你的 OpenRouter Key
AI_AGENT_MODEL=minimax/minimax-m2.5:free
```

### 2. 构建前端

```bash
cd frontend
npm install
npm run build
cd ..
```

### 3. 启动服务

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

### 4. 执行迁移

```bash
docker compose -f docker-compose.prod.yml exec backend alembic upgrade head
```

### 5. 健康检查

```bash
curl http://localhost:8000/health
curl http://localhost/
```

---

## 本地开发

### 后端

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:socket_app --reload
```

### 前端

```bash
cd frontend
npm install
npm run dev
```

常用检查：

```bash
cd frontend
npm run build:check
```

```bash
cd backend
pytest
```

---

## 数据与安全建议

- 请务必修改 `.env` 中的数据库密码与 JWT 密钥。
- 不要把真实 `.env`、数据库备份、上传文件目录提交到公开仓库。
- 建议只在家庭局域网、VPN、Tailscale 或可信反代后暴露服务。
- AI Agent 的敏感写入必须经过确认接口，不应绕过权限与确认流程。
- 账单导入会保存原始行数据用于预览和追踪，请只在可信环境部署。

---

## 项目结构

```text
family-hub/
├── backend/                 # FastAPI 后端
│   ├── app/
│   │   ├── models/          # SQLAlchemy 模型
│   │   ├── routers/         # API 路由
│   │   ├── schemas/         # Pydantic Schema
│   │   └── utils/           # 工具与种子数据
│   └── migrations/          # Alembic 数据库迁移
├── frontend/                # Vue 3 前端
│   ├── src/
│   │   ├── pages/           # 页面
│   │   ├── stores/          # Pinia 状态
│   │   ├── utils/           # API 与工具
│   │   └── types/           # TypeScript 类型
│   └── public/
├── docker-compose.prod.yml  # 生产部署编排
├── deploy.sh                # 部署脚本
├── README.md                # 中文说明
└── README_EN.md             # English documentation
```

---

## 版本记录

### v2.5.0

- 重新设计紫色梦幻系列主题。
- 完成自动记账第一阶段：账单导入中心。
- 新增导入批次与导入行模型。
- 新增 CSV / XLSX / OFX / QFX 账单解析。
- 新增导入预览、重复提示、错误行提示、分类/成员建议。
- 优化导入与导出相关页面体验。
- 新增英文 README：`README_EN.md`。

### v2.4.0

- 增强头像、财务导出与 AI 权限确认能力。

### v2.3.0 及更早

- 家庭协作、记账、家务、商城、旅行预算、AI Agent 等核心模块迭代。

---

## License

MIT
