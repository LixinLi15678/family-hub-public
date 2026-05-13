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
  <img src="https://img.shields.io/badge/version-v3.0.0-purple" alt="Version">
</p>

> Family Hub 是一个轻量、自托管、适合家庭成员共同使用的生活协作应用。它把购物、记账、家务、奖励、旅行预算和 AI 助手放在同一个家庭空间里，适合部署在家里的 Mac mini、NAS、迷你主机或云服务器上长期使用。

English documentation: [README_EN.md](./README_EN.md)

---

## 当前版本：v3.0.0

Family Hub 3.0 聚焦自动记账、账户同步、邮件自动待办和家庭 AI 运营能力，是一次从“手动家庭记账”到“可审核自动化财务中枢”的大版本升级：

1. **账单导入中心 3.0**
   - 支持微信、支付宝、Apple Card、Chase、Amex、Citi、通用银行 CSV / XLSX / OFX / QFX 导入。
   - 所有导入记录先进待确认账单，确认后才会正式入账；疑似重复项默认禁止直接入账。
   - 预览行支持修改分类、说明、日期、金额、付款人，并新增“均摊人”多选，确认后会生成对应分摊明细。
   - 支持手动忽略当前记录；已忽略记录不会被“全部入账”选中。
   - 导入详情改为本页弹窗，列表只保留批次入口，减少拥挤并改善表格阅读体验。

2. **银行账户同步**
   - 支持 Plaid Link 连接银行/信用卡账户，交易同步后仍进入待确认账单，不会自动正式入账。
   - 新账户可设置起始日期，后续同步成功后自动保留 1 天重叠窗口，降低延迟入账导致漏记的风险。
   - 同步账户支持重命名；账户同步说明明确提示 Apple Card、微信、支付宝支出请使用账单导入功能。

3. **智能审核与规则沉淀**
   - 导入中心提供高置信度筛选、智能审核摘要、商户分类建议和家庭商户规则沉淀。
   - “全部入账”只勾选无错误、无重复、未忽略的安全项。

4. **邮件自动待办与 AI 管理增强**
   - 新增 Gmail / QQ / 163 邮箱 IMAP 授权码配置页，支持测试连接、立即同步、启停和删除。
   - 邮件内容先由 AI 判断是否应创建待办，同步过程只读邮箱且不会标记已读。
   - AI Agent、管理后台、配置、部署与相关测试同步增强。

## v2.11.0

本版本新增“邮件自动待办”能力，并保留 Plaid 真实账户连接文案修正：

1. **邮件自动创建待办**
   - 新增 Gmail / QQ / 163 邮箱 IMAP 授权码配置页，入口位于“设置 → 邮件自动待办”。
   - 同步时不标记邮件已读；同一封邮件会去重，避免重复创建待办。
   - 邮件内容先交给大模型判断是否应创建待办，创建的待办无截止日期，标题后标注来源（如 `（gmail）`）。

2. **自动同步调度**
   - 每天 8:30 自动同步一次；9:00–23:00 每小时同步一次；0:00–8:29 不运行。
   - 前端支持测试连接、立即同步、启停和删除邮箱配置。

3. **Plaid 真实账户文案**
   - 账户同步卡会根据 Plaid 环境显示“真实账户”或“Sandbox 测试账户”。
   - Production 环境按钮改为“连接真实银行账户”，不再提示 `user_good / pass_good`。
   - Plaid 同步仍保持“先进待确认账单，确认后才正式入账”的安全规则。

## v2.10.7

本版本清理 Plaid 连接文案，让生产环境明确显示为真实银行账户连接，并隐藏 Sandbox 测试提示。

## v2.10.6

本版本把账户同步从 Demo 推进到 Plaid Sandbox，可通过 Plaid Link 连接测试银行并继续复用待确认账单流程：

1. **Plaid Sandbox 连接**
   - 新增 Plaid Link Token 与 public token exchange 后端接口。
   - Plaid 返回的银行/信用卡账户会创建为同步账户，access token 仅存后端，不会返回给前端。
   - 前端账户同步卡新增“连接 Plaid Sandbox”入口，测试登录可使用 Plaid 默认 `user_good / pass_good`。

2. **Plaid 交易同步**
   - `transactions/sync` 拉取 Plaid 新增交易，只导入正向支出交易，收入/退款不会混入支出。
   - Plaid 交易仍然只进入待确认账单；高置信智能审核和商户规则继续生效。
   - 同步 cursor 会保存在连接上，用于后续增量同步。

## v2.10.5

本版本继续推进 AI 自动记账的待确认智能化，加入高置信批量确认与商户规则学习增强：

1. **AI 自动记账智能审核**
   - 待确认账单新增智能审核摘要，自动统计可一键确认的高置信记录、疑似重复与错误记录。
   - 支持“一键确认高置信度”，只会入账无重复、无错误、分类完整且置信度 ≥ 85% 的记录。
   - 智能审核会按商户聚合展示将要沉淀的分类/付款人规则，确认前更容易检查。

2. **商户规则学习增强**
   - 确认入账后继续自动学习商户 → 分类/付款人规则。
   - 后续账单命中已确认商户规则时，会提升为高置信建议并进入一键确认范围。
   - 增加回归测试覆盖“确认一次后，下次同商户可被智能审核识别”。

## v2.10.4

本版本继续推进自动记账与 AI Agent 记账体验，并修复均摊语义、提案卡尺寸、模型输出稳定性与组合操作确认卡：

1. **AI Agent 均摊语义与提案卡热修复**
   - “均摊 / AA / 平分”现在默认是正常支出加分摊明细，不再误认为“仅用作分摊结算”。
   - 只有明确说“不计入统计 / 仅分摊结算 / 只做结算”时，才会勾选仅分摊结算。
   - AI 提案卡高度从约半屏调整到 2/3 屏，更适合检查多笔支出。

2. **AI Agent 模型输出稳定性热修复**
   - 避免推理型模型把英文内部分析直接展示给用户，提示词明确禁止泄露推理过程。
   - OpenRouter 调用增加单模型尝试超时，慢模型不会耗尽整个请求预算。
   - 若模型误输出多个 `<action>` 块，后端会合并成一个可编辑批量确认卡。

3. **AI Agent 组合支出确认卡热修复**
   - 当模型把多笔支出输出为 `multi_action` 时，后端会自动归一化为可编辑的批量支出卡片。
   - 前端不再把组合操作的 `steps` 数组显示为 `[object Object]`，普通组合操作会显示清晰的步骤摘要。
   - 提示词补充“多笔同一分摊对象”规则，降低模型漏给每笔均摊信息的概率。

4. **AI 均摊消费识别**
   - AI Agent 现在可识别“均摊 / AA / 平分 / 我和某人一人一半”等自然语言记账。
   - 均摊支出会生成可编辑确认卡片，支持选择分摊成员、修改每人金额、快速平均分摊。
   - 后端会对缺失金额的均摊成员自动按总额等分，并继续保持确认后才写入。

5. **待确认账单合入记账页**
   - 记账页新增“待确认账单”标签，上传、预览与确认入账不再需要离开记账主页面。
   - 高置信度记录只会默认勾选，仍需人工确认后才会创建正式支出。
   - 疑似重复记录默认禁止入账，必要时可显式勾选“强制入账”。

3. **账户同步试运行**
   - 新增 Demo 银行/卡同步账户与“立即同步”入口，不需要真实 Plaid key 也能验证同步流程。
   - 同步交易会进入同一套待确认账单，不会自动创建支出。
   - 同步交易指纹按 provider/account 作用域计算，避免不同账户交易 ID 碰撞。

3. **家庭商户规则与 AI 分类建议**
   - 用户确认入账后，会按家庭沉淀商户 → 分类/付款人的规则。
   - 后续同类商户优先使用家庭规则，规则可在 API 层查询、编辑或关闭。
   - 自动记账使用独立的 `ACCOUNTING_OPENROUTER_API_KEY`，与 AI Agent 的 `OPENROUTER_API_KEY` 分离。
   - OpenRouter 分类只提供建议，不会绕过人工确认。

---

## 功能概览

| 模块 | 说明 | 状态 |
|---|---|---|
| 🛒 购物清单 | 多清单、商品分类、商店维度、家庭协作 | ✅ 可用 |
| 💰 家庭记账 | 三级分类、多币种、费用分摊、统计分析、待确认账单 | ✅ v2.10.0 |
| 📥 自动记账导入/同步 | CSV/XLSX/OFX/QFX 解析、Demo 银行同步、Provider 接入壳、AI/规则分类建议、重复阻断、确认入账 | ✅ v2.10.0 |
| 🧹 家务管理 | 家务看板、重复任务、完成奖励 | ✅ 可用 |
| 🎁 钻石商城 | 奖励兑换、商品管理、购买记录 | ✅ 可用 |
| ✈️ 旅行预算 | 旅行预算、支出记录、统计汇总 | ✅ 可用 |
| ✅ 待办事项 | 家庭待办、成员指派、邮件 AI 自动生成待办 | ✅ v2.11.0 |
| 🤖 AI Agent | 自定义名称、自然语言家庭操作、敏感写入二次确认 | ✅ 可用 |
| 🎨 主题系统 | 经典主题与紫色梦幻系列主题 | ✅ v2.10.0 |

---

## 自动记账阶段 2 说明

自动记账采用“安全优先”的人工确认流程：

```text
账单文件/同步交易 → 解析/同步 → 家庭规则/AI/关键词建议 → 待确认 → 人工确认 → 正式入账 → 学习商户规则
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

当前阶段先提供 Demo 银行/卡同步试运行，真实 Plaid/Finicity 等聚合服务待凭证配置后接入。无论文件导入还是同步交易，都不会在用户确认前自动创建支出。高置信度建议只会默认勾选；疑似重复项默认禁止入账，必须显式强制入账才会写入。自动记账专用 OpenRouter key 使用 `ACCOUNTING_OPENROUTER_API_KEY`，不要与 AI Agent 的 `OPENROUTER_API_KEY` 混用。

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
- 先构建镜像，构建成功后再替换运行中的服务，避免构建卡住时中断线上服务
- 执行数据库迁移

如果部署机器无法访问 Docker Hub 元数据、构建卡在 `python:3.11-slim`，可使用本地运行时镜像快速重建后端：

```bash
BACKEND_DOCKERFILE=Dockerfile.local ./deploy.sh --update
```

指定分支更新：

```bash
./deploy.sh --update --branch feature/family-hub-purple-auto-accounting-v2-20260510
```

---

## 手动部署

### 1. 准备私有运行配置

公开仓库只保留脱敏的 example env 文件用于说明配置方式。请在部署机器本地从 example 复制生成真实 `.env`，填入私有值，并确保真实 `.env` 永远不要提交到 Git。最少需要配置以下项目：

- `DB_PASSWORD`：PostgreSQL 强密码。
- `JWT_SECRET_KEY`：随机长密钥。
- `CORS_ORIGINS`：允许访问前端/API 的域名或局域网地址。

可选配置：

- `OPENROUTER_API_KEY` / `AI_AGENT_MODEL`：AI Agent 使用。
- `ACCOUNTING_OPENROUTER_API_KEY` / `ACCOUNTING_AI_MODEL`：自动记账分类使用，建议与 AI Agent key 分开。
- 邮件自动待办相关同步频率和扫描数量配置：仅影响 IMAP 邮件转待办。
- 银行聚合服务凭证：只允许放在部署机器私有 `.env` 或平台 Secret 中。Plaid Client ID、Production secret、access token 等都不能写入 README、代码、提交历史或公开仓库。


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

- 请务必在部署机器私有 `.env` 中设置数据库密码与 JWT 密钥。
- 不要把任何 env 类型文件、数据库备份、上传文件目录提交到公开仓库。
- Plaid Client ID、Production secret、access token 等银行聚合服务凭证只应存在于私有部署环境或 Secret 管理器中，不能写入公开仓库、README 示例值或 issue/PR 评论。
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

### v2.10.0

- AI 记账任务 1+2：新增 Plaid / Finicity / Teller Provider 接入壳与配置状态接口，真实银行凭证缺失时显式阻断，不回退到 Demo 数据。
- 修复家庭成员同步账户归属：连接唯一性改为 `family + owner_user + provider + external_account_id`，避免多个用户显示/复用同一个账户。
- 管理员 AI 记账面板重构：新增概览指标、Provider 准备状态、成员搜索、状态筛选、账户归属/配置来源/指纹展示与删除确认。
- 管理员可继续代配置、启停、删除成员同步账户；删除为软删除，保留历史同步日志与已导入支出。

### v2.9.0

- 新增用户自助/管理员代配置模型：普通用户只管理自己的同步账户，管理员后台可查看并帮助每个成员配置/启停/删除 AI 记账同步账户。
- 新增同步日志前端可视化：展示最近同步状态、拉取/新增/重复/错误数量与历史记录。
- 完成同步架构打底：Provider 抽象、同步日志、账户停用/软删除、重复同步 no-op。
- 重复同步不会再生成冗余批次/行；没有新交易时返回空批次并记录日志。
- 新增最近导入/同步批次删除功能，可清理重复或测试导入；已有正式入账记录的批次会被保护，需先删除对应支出。
- 完成自动记账阶段 2 同步试运行 MVP：Demo 银行/卡账户、立即同步、同步交易进入待确认账单。
- 新增同步账户模型、迁移与 API，后续可接 Plaid/Finicity 等真实聚合服务。
- 同步交易指纹按 provider/account 作用域计算，降低跨账户 external_id 碰撞风险。
- 保留并完善自动记账阶段 1.5：待确认账单、家庭商户规则与 AI 分类建议。
- 记账页新增“待确认账单”标签，导入预览与确认入账合入主流程。
- 高置信度记录默认勾选但不自动入账；疑似重复项默认禁止，支持显式强制入账。
- 新增家庭商户规则表，可学习、编辑或关闭商户分类/付款人规则。
- 新增自动记账专用 OpenRouter 配置：`ACCOUNTING_OPENROUTER_API_KEY` / `ACCOUNTING_AI_MODEL`。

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
