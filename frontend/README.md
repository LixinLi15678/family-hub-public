# Family Hub 前端 / Frontend

> 🏠 治愈系家庭管理 Web 应用前端项目
>
> 🏠 Frontend for the cozy Family Hub household-management web app.

## 技术栈 / Tech Stack

- **框架 / Framework**: Vue 3.4+ (Composition API)
- **构建工具 / Build tool**: Vite 5+
- **状态管理 / State management**: Pinia
- **路由 / Routing**: Vue Router 4
- **样式 / Styling**: SCSS + CSS Variables
- **图标 / Icons**: Lucide Icons
- **HTTP 客户端 / HTTP client**: Axios
- **实时通信 / Realtime**: Socket.io-client
- **多语言 / i18n**: local frontend locale utilities

## v2.2.0 前端重点 / v2.2.0 Frontend Highlights

- 设置页支持界面语言切换。 / Settings supports switching the UI language.
- 设置页支持每个用户自定义 AI Agent 名字。 / Each user can customize their AI Agent name in Settings.
- AI Agent 悬浮入口、聊天面板标题与欢迎语会实时使用当前用户配置的名字。 / The AI Agent floating entry, chat panel title, and welcome copy use the current user's configured name in real time.
- AI Agent 没有管理员操作入口；涉及成员移除、管理员任免、成员资产等事项，只引导用户手动进入管理员页面。 / The AI Agent has no admin-operation entry points; for member removal, admin role changes, member assets, and similar tasks, it only guides users to the admin page.
- 家庭角色显示为 `super_admin`、`admin`、`member`。 / Family roles are displayed as `super_admin`, `admin`, and `member`.
- `super_admin` 不可被移除或降级。 / `super_admin` cannot be removed or demoted.
- 移除成员需要双重确认后才提交。 / Member removal requires double confirmation before submission.
- 只有 `super_admin` 可以添加或移除管理员。 / Only `super_admin` can grant or revoke admin roles.

## 设计风格 / Design Style

采用 **Kawaii 治愈系** 设计风格：

Uses a **kawaii cozy** design style:

- 🍑 主色调：蜜桃粉 (`#FFB5BA`) / Primary color: peach pink (`#FFB5BA`)
- 🥛 背景色：奶油米色 (`#FFF5E6`) / Background: cream (`#FFF5E6`)
- 🌿 成功色：薄荷绿 (`#B8E5D8`) / Success color: mint (`#B8E5D8`)
- 💜 辅助色：薰衣草紫 (`#E8DFF5`) / Accent color: lavender (`#E8DFF5`)
- 🧸 圆角设计，营造柔和感 / Rounded corners for a soft feeling
- ✨ 细腻的过渡动画 / Gentle transition animations

## 快速开始 / Quick Start

```bash
# 安装依赖
# Install dependencies
npm install

# 启动开发服务器
# Start the development server
npm run dev

# 构建生产版本
# Build for production
npm run build

# 预览生产构建
# Preview production build
npm run preview
```

## 项目结构 / Project Structure

```text
src/
├── assets/
│   └── styles/              # SCSS 样式文件 / SCSS styles
│       ├── variables.scss   # 设计系统变量 / design variables
│       ├── mixins.scss      # SCSS 混合 / SCSS mixins
│       └── global.scss      # 全局样式 / global styles
├── components/
│   ├── ai/                  # AI Agent 组件 / AI Agent components
│   ├── common/              # 通用组件 / common components
│   └── layout/              # 布局组件 / layout components
├── layouts/
│   ├── DefaultLayout.vue    # 主布局 / main layout
│   └── AuthLayout.vue       # 认证页面布局 / auth layout
├── locales/                 # 多语言文案 / locale messages
├── pages/                   # 页面组件 / page components
│   ├── auth/                # 登录/注册 / login and register
│   ├── shopping/            # 购物清单 / shopping lists
│   ├── expenses/            # 记账 / expenses and income
│   ├── chores/              # 家务 / chores
│   ├── shop/                # 钻石商城 / diamond shop
│   ├── trips/               # 旅行预算 / trip budgets
│   ├── settings/            # 设置与管理员工具 / settings and admin tools
│   ├── DashboardPage.vue
│   └── SettingsPage.vue
├── router/                  # 路由配置 / routing
├── stores/                  # Pinia 状态管理 / Pinia stores
├── types/                   # TypeScript 类型定义 / TypeScript types
├── utils/                   # 工具函数 / utilities
│   ├── api.ts               # API 配置 / API config
│   ├── formatters.ts        # 格式化函数 / formatters
│   └── i18n.ts              # 多语言工具 / i18n utility
├── App.vue
└── main.ts
```

## 功能模块 / Feature Modules

### ✅ 已完成 / Completed

- [x] 设计系统（颜色、字体、间距、动画） / Design system: colors, typography, spacing, animations
- [x] 通用组件库（Button、Card、Modal、Input、Avatar 等） / Common component library: Button, Card, Modal, Input, Avatar, etc.
- [x] 响应式布局（桌面端侧边栏 + 移动端底部导航） / Responsive layout: desktop sidebar and mobile bottom navigation
- [x] 深色模式支持 / Dark mode support
- [x] 认证页面（登录/注册） / Auth pages: login and register
- [x] 仪表盘首页 / Dashboard
- [x] 购物清单模块 / Shopping list module
- [x] 记账模块（支出、收入、统计） / Finance module: expenses, income, stats
- [x] 家务管理模块 / Chores module
- [x] 钻石商城模块 / Diamond shop module
- [x] 旅行预算模块 / Trip budget module
- [x] 设置页面 / Settings page
- [x] 设置页语言切换 / Settings language switch
- [x] AI Agent 自定义名称 / Custom AI Agent name
- [x] 管理员工具：`super_admin`、`admin`、`member` 角色展示与权限边界 / Admin tools: `super_admin`, `admin`, `member` role display and permission boundaries

## 环境变量 / Environment Variables

创建 `.env` 文件：

Create a `.env` file:

```env
VITE_API_URL=http://localhost:8000/api
```

生产构建通常使用：

Production builds commonly use:

```env
VITE_API_URL=http://<server-ip>/api/v1
```

> 前端不要保存 `OPENROUTER_API_KEY` 或其他后端密钥。
>
> Do not store `OPENROUTER_API_KEY` or other backend secrets in the frontend.

## 开发规范 / Development Conventions

### 组件命名 / Component Naming

- 页面组件：`XxxPage.vue` / Page components: `XxxPage.vue`
- 通用组件：`BaseXxx.vue` 或首字母大写 / Common components: `BaseXxx.vue` or PascalCase
- 布局组件：`XxxLayout.vue` / Layout components: `XxxLayout.vue`

### 样式规范 / Styling

- 使用 SCSS 变量（定义在 `variables.scss`） / Use SCSS variables from `variables.scss`
- 使用 BEM 命名法 / Use BEM naming
- 响应式优先（移动端优先） / Responsive first, mobile first

### 状态管理 / State Management

- 使用 Pinia Composition API 风格 / Use Pinia Composition API style
- 按功能模块划分 store / Split stores by feature module

### 多语言 / i18n

- 新增界面文案时，同步维护中文与英文文案。 / When adding UI text, maintain both Chinese and English messages.
- 设置页语言切换应影响可见界面文案。 / The Settings language switch should affect visible UI copy.
- 技术键名、API 路径、配置名不要翻译。 / Do not translate technical keys, API paths, or config names.

## 与后端对接 / Backend Integration

前端通过 RESTful API 与后端通信：

The frontend communicates with the backend through RESTful APIs:

- 开发环境通过 Vite proxy 代理 API 请求。 / Development uses Vite proxy for API requests.
- 生产环境需要配置正确的 `VITE_API_URL`。 / Production requires a correct `VITE_API_URL`.
- AI Agent 写操作由前端展示可编辑确认卡片，用户确认后才调用后端执行。 / AI Agent write operations show editable confirmation cards; backend execution happens only after user confirmation.
- 管理员操作必须走管理员页面和对应权限校验，不通过 AI Agent。 / Admin operations must go through admin pages and authorization checks, not through the AI Agent.

## 浏览器支持 / Browser Support

- Chrome（推荐）/ Chrome (recommended)
- Firefox
- Safari
- Edge

## License / 许可证

MIT
