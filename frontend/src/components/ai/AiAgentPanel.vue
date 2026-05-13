<script setup lang="ts">
import { computed, ref, nextTick, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { X, Send, Loader2, CheckCircle, XCircle, Brain, AlertCircle, HelpCircle, ShieldCheck, Sparkles, MousePointerClick, UserMinus, UserCog } from 'lucide-vue-next'
import { useAiAgentStore } from '@/stores/aiAgent'
import { useUserStore } from '@/stores/user'
import { useExpenseStore } from '@/stores/expense'
import type { AiChatMessage } from '@/types'

const aiStore = useAiAgentStore()
const userStore = useUserStore()
const expenseStore = useExpenseStore()

const {
  messages,
  isLoading,
  isConfirming,
  pendingAction,
  error,
  isGuideOpen,
  isGuideRequired,
} = storeToRefs(aiStore)

const { user: currentUser, isAdmin, isSuperAdmin } = storeToRefs(userStore)
const { categories, currencies, } = storeToRefs(expenseStore)
const { familyMembers } = storeToRefs(userStore)
const agentName = computed(() => currentUser.value?.ai_agent_name || '糯米团子饲养员')

const inputText = ref('')
const messagesEl = ref<HTMLElement | null>(null)

const guideExamples = computed(() => {
  const base = [
    '帮我记一笔：今天午饭 18 美元，餐饮分类',
    '这个月奶茶花了多少？按分类汇总一下',
    '帮我创建一个待办：周六买猫粮，指派给我',
  ]
  if (isAdmin.value) base.push('移除家庭成员 XXX')
  if (isSuperAdmin.value) base.push('把 XXX 设为管理员')
  return base
})

async function scrollToBottom() {
  await nextTick()
  if (messagesEl.value) {
    messagesEl.value.scrollTop = messagesEl.value.scrollHeight
  }
}

watch(messages, scrollToBottom, { deep: true })
watch(pendingAction, async (action) => {
  if (action?.type === 'create_expense' || action?.type === 'create_expenses' || action?.type === 'update_expense' || action?.type === 'create_income' || action?.type === 'create_trip' || action?.type === 'create_trip_expense') {
    await Promise.all([
      categories.value.length ? Promise.resolve() : expenseStore.fetchCategories(),
      currencies.value.length ? Promise.resolve() : expenseStore.fetchCurrencies(),
      familyMembers.value.length ? Promise.resolve() : userStore.fetchFamilyMembers(),
    ])
  }
  await scrollToBottom()
}, { flush: 'post' })

const flatCategories = computed(() => {
  const result: { id: number; name: string; icon?: string; parentName?: string }[] = []
  const walk = (items: typeof categories.value, parentName?: string) => {
    items.forEach((cat) => {
      result.push({ id: cat.id, name: cat.name, icon: cat.icon, parentName })
      if (cat.children?.length) walk(cat.children, cat.name)
    })
  }
  walk(categories.value)
  return result
})

const memberOptions = computed(() => familyMembers.value.map((member) => ({
  id: member.user_id,
  label: member.nickname || member.username || member.user?.username || `用户 ${member.user_id}`,
})))

const currencyOptions = computed(() => {
  const loaded = currencies.value.map((currency) => ({
    code: currency.code,
    label: `${currency.symbol || currency.code} ${currency.code}${currency.name ? ` · ${currency.name}` : ''}`,
  }))
  const fallback = ['CNY', 'USD', 'EUR', 'JPY', 'HKD'].map((code) => ({ code, label: code }))
  const byCode = new Map([...fallback, ...loaded].map((item) => [item.code, item]))
  return Array.from(byCode.values())
})

async function handleSend() {
  const text = inputText.value.trim()
  if (!text || isLoading.value) return
  inputText.value = ''
  await aiStore.sendMessage(text)
}

function handleKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    handleSend()
  }
}

function formatAmount(amount: number, currencyCode: string): string {
  const symbols: Record<string, string> = { CNY: '¥', USD: '$', EUR: '€', JPY: '¥', HKD: 'HK$' }
  const symbol = symbols[currencyCode] ?? currencyCode
  return `${symbol}${amount.toFixed(2)}`
}

function actionTitle(type: string): string {
  const titles: Record<string, string> = {
    create_expense: '支出提案',
    create_expenses: '批量支出提案',
    create_todo: '待办提案',
    create_product: '商品上架提案',
    purchase_product: '商品购买提案',
    create_trip: '旅行提案',
    create_trip_budget: '旅行预算提案',
    update_expense: '编辑支出提案',
    delete_expense: '删除支出提案',
    settle_all_splits: '分摊结算提案',
    mark_split_paid: '分摊状态提案',
    create_income: '收入提案',
    update_income: '编辑收入提案',
    delete_income: '删除收入提案',
    update_todo: '编辑待办提案',
    delete_todo: '删除待办提案',
    complete_todo: '完成待办提案',
    create_shopping_list: '购物清单提案',
    add_shopping_item: '购物项提案',
    check_shopping_item: '勾选购物项提案',
    delete_shopping_item: '删除购物项提案',
    create_chore: '家务提案',
    update_chore: '编辑家务提案',
    delete_chore: '删除家务提案',
    complete_chore: '完成家务提案',
    update_product: '编辑商品提案',
    delete_product: '下架商品提案',
    use_purchase: '使用商品提案',
    update_trip: '编辑旅行提案',
    delete_trip: '删除旅行提案',
    create_trip_expense: '旅行支出提案',
    split_trip_expenses: '旅行分摊提案',
    generate_family_invite: '家庭邀请提案',
    join_family: '加入家庭提案',
    update_profile: '资料修改提案',
    claim_daily_login_reward: '每日签到提案',
    refresh_exchange_rates: '刷新汇率提案',
    remove_family_member: '⚠️ 移除家庭成员提案',
    update_member_role: '⚠️ 成员角色变更提案',
  }
  return titles[type] ?? '操作提案'
}

function actionPayloadRows(payload: Record<string, unknown>) {
  return Object.entries(payload)
    .filter(([, value]) => value !== null && value !== undefined && value !== '')
    .map(([key, value]) => ({ key, value }))
}

function inputTypeForKey(key: string, value: unknown): string {
  if (typeof value === 'number' || ['amount', 'points_price', 'stock', 'total_budget', 'budget_amount', 'product_id', 'trip_id', 'payer_user_id', 'assigned_to'].includes(key)) {
    return 'number'
  }
  if (key.includes('date')) return 'date'
  return 'text'
}

function fieldLabel(key: string): string {
  const labels: Record<string, string> = {
    amount: '金额',
    currency_code: '币种',
    category_name: '分类',
    description: '备注',
    expense_date: '日期',
    is_big_expense: '大额支出',
    split_only: '仅用作分摊结算',
    payer_user_id: '付款人ID',
    title: '标题',
    assigned_to: '分配给ID',
    due_date: '截止日期',
    name: '名称',
    points_price: '钻石价格',
    stock: '库存',
    image_url: '图片URL',
    product_id: '商品ID',
    product_name: '商品名',
    destination: '目的地',
    start_date: '开始日期',
    end_date: '结束日期',
    total_budget: '总预算',
    trip_id: '旅行ID',
    trip_name: '旅行名',
    category: '预算分类',
    budget_amount: '预算金额',
    username: '用户名',
    user_id: '用户ID',
    new_role: '新角色',
  }
  return labels[key] ?? key
}

function expenseItems() {
  const expenses = pendingAction.value?.payload?.expenses
  return Array.isArray(expenses) ? expenses as Record<string, any>[] : []
}

function multiActionSteps() {
  const steps = pendingAction.value?.payload?.steps
  return Array.isArray(steps) ? steps as Record<string, any>[] : []
}

function removeExpenseItem(index: number) {
  const expenses = pendingAction.value?.payload?.expenses
  if (!Array.isArray(expenses)) return
  expenses.splice(index, 1)
}

function addExpenseItem() {
  const expenses = pendingAction.value?.payload?.expenses
  if (!Array.isArray(expenses)) return
  expenses.push({
    amount: 0,
    currency_code: 'CNY',
    category_name: flatCategories.value[0]?.name ?? '',
    description: '',
    expense_date: new Date().toISOString().slice(0, 10),
    is_big_expense: false,
    split_only: false,
    splits: null,
    payer_user_id: null,
  })
}

function shouldShowSplitEditor(expense: Record<string, any>) {
  return Boolean(expense.split_only) || (Array.isArray(expense.splits) && expense.splits.length > 0)
}

function splitRows(expense: Record<string, any>) {
  if (!Array.isArray(expense.splits)) expense.splits = []
  return expense.splits as Record<string, any>[]
}

function addSplitRow(expense: Record<string, any>) {
  const rows = splitRows(expense)
  const used = new Set(rows.map((row) => Number(row.user_id)))
  const nextMember = memberOptions.value.find((member) => !used.has(Number(member.id))) || memberOptions.value[0]
  rows.push({ user_id: nextMember?.id ?? null, share_amount: 0, share_percentage: null })
}

function removeSplitRow(expense: Record<string, any>, index: number) {
  splitRows(expense).splice(index, 1)
}

function splitEvenly(expense: Record<string, any>) {
  const rows = splitRows(expense)
  if (!rows.length) {
    memberOptions.value.forEach((member) => rows.push({ user_id: member.id, share_amount: 0, share_percentage: null }))
  }
  if (!rows.length) return
  const amount = Number(expense.amount || 0)
  const share = Math.round((amount / rows.length) * 100) / 100
  rows.forEach((row) => {
    row.share_amount = share
    row.share_percentage = amount > 0 ? Math.round((share / amount) * 10000) / 100 : null
  })
}

function isUserMessage(msg: AiChatMessage) {
  return msg.role === 'user'
}
</script>

<template>
  <div class="ai-panel">
    <!-- Header -->
    <div class="ai-panel__header">
      <div class="ai-panel__header-left">
        <div class="ai-panel__avatar">🐾</div>
        <div>
          <div class="ai-panel__title">{{ agentName }}</div>
          <div class="ai-panel__subtitle">家庭管理小助手</div>
        </div>
      </div>
      <div class="ai-panel__header-actions">
        <button class="ai-panel__icon-btn" @click="aiStore.openGuide()" aria-label="AI Agent 使用说明">
          <HelpCircle :size="18" />
        </button>
        <button class="ai-panel__icon-btn" @click="aiStore.closePanel" aria-label="关闭">
          <X :size="18" />
        </button>
      </div>
    </div>

    <!-- Guide Modal -->
    <div v-if="isGuideOpen" class="ai-panel__guide-backdrop" role="dialog" aria-modal="true" aria-labelledby="ai-guide-title">
      <div class="ai-panel__guide-card">
        <div class="ai-panel__guide-header">
          <div>
            <div class="ai-panel__guide-kicker">{{ isGuideRequired ? '首次使用必读' : '使用说明' }}</div>
            <h3 id="ai-guide-title">怎么和 {{ agentName }} 配合</h3>
          </div>
          <button
            v-if="!isGuideRequired"
            class="ai-panel__guide-close"
            type="button"
            aria-label="关闭使用说明"
            @click="aiStore.closeGuide"
          >
            <X :size="18" />
          </button>
        </div>

        <div class="ai-panel__guide-body">
          <section class="ai-panel__guide-step">
            <div class="ai-panel__guide-icon"><Sparkles :size="18" /></div>
            <div>
              <h4>1. 直接说目标，不用找菜单</h4>
              <p>可以让它记录支出、整理统计、创建待办/家务/购物项，也可以问家庭账务和旅行预算。</p>
            </div>
          </section>

          <section class="ai-panel__guide-step">
            <div class="ai-panel__guide-icon"><MousePointerClick :size="18" /></div>
            <div>
              <h4>2. 会改数据的操作，先给你确认卡片</h4>
              <p>AI 只会生成可编辑提案。金额、分类、日期等都可以先检查和修改，再点“确认执行”。</p>
            </div>
          </section>

          <section class="ai-panel__guide-step">
            <div class="ai-panel__guide-icon"><ShieldCheck :size="18" /></div>
            <div>
              <h4>3. 权限随你的角色决定</h4>
              <p>管理员可通过 AI 提案移除普通成员；超级管理员还可提案设置/取消管理员。调整钻石/经验/优惠券等财务操作仍需进入管理员页面手动处理。</p>
            </div>
          </section>

          <div class="ai-panel__guide-examples">
            <div class="ai-panel__guide-examples-title">可以这样问：</div>
            <button
              v-for="example in guideExamples"
              :key="example"
              class="ai-panel__guide-example"
              type="button"
              @click="inputText = example"
            >{{ example }}</button>
          </div>
        </div>

        <div class="ai-panel__guide-footer">
          <button class="ai-panel__guide-primary" type="button" @click="aiStore.closeGuide">
            我知道了，开始使用
          </button>
          <p>以后可点右上角 “？” 随时查看。</p>
        </div>
      </div>
    </div>

    <!-- Messages -->
    <div class="ai-panel__messages" ref="messagesEl" role="log" aria-live="polite">
      <!-- Welcome -->
      <div v-if="messages.length === 0" class="ai-panel__welcome">
        <div class="ai-panel__welcome-emoji">🐾</div>
        <p>你好！我是{{ agentName }}～<br>可以帮你记录支出、管理待办，或者回答家庭账务问题。</p>
      </div>

      <!-- Chat bubbles -->
      <div
        v-for="(msg, idx) in messages"
        :key="idx"
        :class="['ai-panel__bubble-row', { 'ai-panel__bubble-row--user': isUserMessage(msg) }]"
      >
        <div v-if="!isUserMessage(msg)" class="ai-panel__bubble-avatar">🐾</div>

        <div
          :class="[
            'ai-panel__bubble',
            isUserMessage(msg) ? 'ai-panel__bubble--user' : 'ai-panel__bubble--assistant',
          ]"
        >{{ msg.content }}</div>

        <div v-if="isUserMessage(msg)" class="ai-panel__bubble-avatar ai-panel__bubble-avatar--user">
          {{ currentUser?.username?.slice(0, 1)?.toUpperCase() ?? '?' }}
        </div>
      </div>

      <!-- Typing indicator -->
      <div v-if="isLoading" class="ai-panel__bubble-row">
        <div class="ai-panel__bubble-avatar">🐾</div>
        <div class="ai-panel__typing">
          <span /><span /><span />
        </div>
      </div>

      <!-- Generic confirmation card -->
      <div v-if="pendingAction && !isLoading" class="ai-panel__confirm-card">
        <div class="ai-panel__confirm-card-header">
          <Brain :size="16" />
          <span>{{ actionTitle(pendingAction.type) }} — 请确认</span>
        </div>

        <div class="ai-panel__confirm-card-body">
          <div class="ai-panel__confirm-summary">{{ pendingAction.summary }}</div>

          <template v-if="pendingAction.type === 'create_expense'">
            <div class="ai-panel__confirm-row">
              <label class="ai-panel__confirm-label" for="ai-expense-amount">金额</label>
              <input
                id="ai-expense-amount"
                v-model.number="pendingAction.payload.amount"
                class="ai-panel__confirm-input ai-panel__confirm-input--amount"
                type="number"
                step="0.01"
              />
            </div>
            <div class="ai-panel__confirm-row">
              <label class="ai-panel__confirm-label" for="ai-expense-currency">币种</label>
              <select
                id="ai-expense-currency"
                v-model="pendingAction.payload.currency_code"
                class="ai-panel__confirm-input"
              >
                <option v-for="currency in currencyOptions" :key="currency.code" :value="currency.code">
                  {{ currency.label }}
                </option>
              </select>
            </div>
            <div class="ai-panel__confirm-row">
              <label class="ai-panel__confirm-label" for="ai-expense-category">分类</label>
              <select
                v-if="flatCategories.length"
                id="ai-expense-category"
                v-model="pendingAction.payload.category_name"
                class="ai-panel__confirm-input"
              >
                <option v-for="category in flatCategories" :key="category.id" :value="category.name">
                  {{ category.icon ? `${category.icon} ` : '' }}{{ category.parentName ? `${category.parentName} / ` : '' }}{{ category.name }}
                </option>
              </select>
              <input
                v-else
                id="ai-expense-category"
                v-model="pendingAction.payload.category_name"
                class="ai-panel__confirm-input"
                placeholder="输入分类名"
              />
            </div>
            <div class="ai-panel__confirm-row ai-panel__confirm-row--stacked">
              <label class="ai-panel__confirm-label" for="ai-expense-description">备注</label>
              <textarea
                id="ai-expense-description"
                v-model="pendingAction.payload.description"
                class="ai-panel__confirm-input"
                placeholder="可留空"
                rows="2"
              />
            </div>
            <div class="ai-panel__confirm-row">
              <label class="ai-panel__confirm-label" for="ai-expense-date">日期</label>
              <input id="ai-expense-date" v-model="pendingAction.payload.expense_date" class="ai-panel__confirm-input" type="date" />
            </div>
            <div class="ai-panel__confirm-row">
              <label class="ai-panel__confirm-label" for="ai-expense-payer">付款人</label>
              <input
                id="ai-expense-payer"
                v-model.number="pendingAction.payload.payer_user_id"
                class="ai-panel__confirm-input"
                type="number"
                placeholder="默认当前用户"
              />
            </div>
            <label class="ai-panel__confirm-check">
              <input v-model="pendingAction.payload.is_big_expense" type="checkbox" />
              <span>标记为大额支出</span>
            </label>
            <label class="ai-panel__confirm-check">
              <input v-model="pendingAction.payload.split_only" type="checkbox" />
              <span>仅用作分摊结算（不计入统计）</span>
            </label>
            <div v-if="shouldShowSplitEditor(pendingAction.payload)" class="ai-panel__split-editor">
              <div class="ai-panel__split-editor-header">
                <span>均摊/分摊成员</span>
                <div>
                  <button class="ai-panel__mini-btn" type="button" @click="addSplitRow(pendingAction.payload)">添加成员</button>
                  <button class="ai-panel__mini-btn" type="button" @click="splitEvenly(pendingAction.payload)">平均分摊</button>
                </div>
              </div>
              <div v-for="(split, splitIndex) in splitRows(pendingAction.payload)" :key="splitIndex" class="ai-panel__split-row">
                <select v-model.number="split.user_id" class="ai-panel__confirm-input">
                  <option :value="null">选择成员</option>
                  <option v-for="member in memberOptions" :key="member.id" :value="member.id">{{ member.label }}</option>
                </select>
                <input v-model.number="split.share_amount" class="ai-panel__confirm-input ai-panel__confirm-input--amount" type="number" step="0.01" placeholder="分摊金额" />
                <button class="ai-panel__mini-btn ai-panel__mini-btn--danger" type="button" @click="removeSplitRow(pendingAction.payload, splitIndex)">删除</button>
              </div>
              <div v-if="!splitRows(pendingAction.payload).length" class="ai-panel__split-empty">尚未添加分摊成员，可点“平均分摊”。</div>
            </div>
          </template>

          <template v-else-if="pendingAction.type === 'create_expenses'">
            <div class="ai-panel__batch-toolbar">
              <span>共 {{ expenseItems().length }} 笔，可逐笔修改</span>
              <button class="ai-panel__mini-btn" type="button" @click="addExpenseItem">添加一笔</button>
            </div>

            <div
              v-for="(expense, index) in expenseItems()"
              :key="index"
              class="ai-panel__expense-item"
            >
              <div class="ai-panel__expense-item-header">
                <strong>第 {{ index + 1 }} 笔</strong>
                <button
                  v-if="expenseItems().length > 1"
                  class="ai-panel__mini-btn ai-panel__mini-btn--danger"
                  type="button"
                  @click="removeExpenseItem(index)"
                >
                  删除
                </button>
              </div>
              <div class="ai-panel__confirm-row">
                <label class="ai-panel__confirm-label">金额</label>
                <input v-model.number="expense.amount" class="ai-panel__confirm-input ai-panel__confirm-input--amount" type="number" step="0.01" />
              </div>
              <div class="ai-panel__confirm-row">
                <label class="ai-panel__confirm-label">币种</label>
                <select v-model="expense.currency_code" class="ai-panel__confirm-input">
                  <option v-for="currency in currencyOptions" :key="currency.code" :value="currency.code">
                    {{ currency.label }}
                  </option>
                </select>
              </div>
              <div class="ai-panel__confirm-row">
                <label class="ai-panel__confirm-label">分类</label>
                <select v-if="flatCategories.length" v-model="expense.category_name" class="ai-panel__confirm-input">
                  <option v-for="category in flatCategories" :key="category.id" :value="category.name">
                    {{ category.icon ? `${category.icon} ` : '' }}{{ category.parentName ? `${category.parentName} / ` : '' }}{{ category.name }}
                  </option>
                </select>
                <input v-else v-model="expense.category_name" class="ai-panel__confirm-input" placeholder="输入分类名" />
              </div>
              <div class="ai-panel__confirm-row ai-panel__confirm-row--stacked">
                <label class="ai-panel__confirm-label">备注</label>
                <textarea v-model="expense.description" class="ai-panel__confirm-input" rows="2" placeholder="可留空" />
              </div>
              <div class="ai-panel__confirm-row">
                <label class="ai-panel__confirm-label">日期</label>
                <input v-model="expense.expense_date" class="ai-panel__confirm-input" type="date" />
              </div>
              <div class="ai-panel__confirm-row">
                <label class="ai-panel__confirm-label">付款人</label>
                <input v-model.number="expense.payer_user_id" class="ai-panel__confirm-input" type="number" placeholder="默认当前用户" />
              </div>
              <label class="ai-panel__confirm-check">
                <input v-model="expense.is_big_expense" type="checkbox" />
                <span>标记为大额支出</span>
              </label>
              <label class="ai-panel__confirm-check">
                <input v-model="expense.split_only" type="checkbox" />
                <span>仅用作分摊结算（不计入统计）</span>
              </label>
              <div v-if="shouldShowSplitEditor(expense)" class="ai-panel__split-editor">
                <div class="ai-panel__split-editor-header">
                  <span>均摊/分摊成员</span>
                  <div>
                    <button class="ai-panel__mini-btn" type="button" @click="addSplitRow(expense)">添加成员</button>
                    <button class="ai-panel__mini-btn" type="button" @click="splitEvenly(expense)">平均分摊</button>
                  </div>
                </div>
                <div v-for="(split, splitIndex) in splitRows(expense)" :key="splitIndex" class="ai-panel__split-row">
                  <select v-model.number="split.user_id" class="ai-panel__confirm-input">
                    <option :value="null">选择成员</option>
                    <option v-for="member in memberOptions" :key="member.id" :value="member.id">{{ member.label }}</option>
                  </select>
                  <input v-model.number="split.share_amount" class="ai-panel__confirm-input ai-panel__confirm-input--amount" type="number" step="0.01" placeholder="分摊金额" />
                  <button class="ai-panel__mini-btn ai-panel__mini-btn--danger" type="button" @click="removeSplitRow(expense, splitIndex)">删除</button>
                </div>
                <div v-if="!splitRows(expense).length" class="ai-panel__split-empty">尚未添加分摊成员，可点“平均分摊”。</div>
              </div>
            </div>
          </template>

          <template v-else-if="pendingAction.type === 'remove_family_member'">
            <div class="ai-panel__confirm-danger-banner">
              <UserMinus :size="16" />
              <span>此操作将把该成员移出家庭，不可撤销。</span>
            </div>
            <div class="ai-panel__confirm-row">
              <label class="ai-panel__confirm-label">成员</label>
              <select v-model="pendingAction.payload.user_id" class="ai-panel__confirm-input">
                <option :value="null">选择成员</option>
                <option
                  v-for="m in familyMembers.filter(m => m.user_id !== currentUser?.id)"
                  :key="m.user_id"
                  :value="m.user_id"
                >
                  {{ m.nickname || m.user?.username || m.username }}（{{ m.role === 'super_admin' ? '超管' : m.role === 'admin' ? '管理员' : '成员' }}）
                </option>
              </select>
            </div>
          </template>

          <template v-else-if="pendingAction.type === 'update_member_role'">
            <div class="ai-panel__confirm-danger-banner">
              <UserCog :size="16" />
              <span>将修改该成员在家庭中的角色权限。</span>
            </div>
            <div class="ai-panel__confirm-row">
              <label class="ai-panel__confirm-label">成员</label>
              <select v-model="pendingAction.payload.user_id" class="ai-panel__confirm-input">
                <option :value="null">选择成员</option>
                <option
                  v-for="m in familyMembers.filter(m => m.user_id !== currentUser?.id && m.role !== 'super_admin')"
                  :key="m.user_id"
                  :value="m.user_id"
                >
                  {{ m.nickname || m.user?.username || m.username }}（{{ m.role === 'admin' ? '当前管理员' : '当前成员' }}）
                </option>
              </select>
            </div>
            <div class="ai-panel__confirm-row">
              <label class="ai-panel__confirm-label">新角色</label>
              <select v-model="pendingAction.payload.new_role" class="ai-panel__confirm-input">
                <option value="admin">管理员</option>
                <option value="member">普通成员</option>
              </select>
            </div>
          </template>

          <template v-else-if="String(pendingAction.type) === 'multi_action'">
            <div class="ai-panel__batch-toolbar">
              <span>共 {{ multiActionSteps().length }} 个步骤</span>
            </div>
            <div v-for="(step, index) in multiActionSteps()" :key="index" class="ai-panel__action-step">
              <strong>第 {{ index + 1 }} 步：{{ actionTitle(step.type) }}</strong>
              <p>{{ step.summary }}</p>
            </div>
          </template>

          <template v-else>
            <div
              v-for="row in actionPayloadRows(pendingAction.payload)"
              :key="row.key"
              class="ai-panel__confirm-row"
            >
              <label class="ai-panel__confirm-label" :for="`ai-action-${row.key}`">{{ fieldLabel(row.key) }}</label>
              <input
                v-if="typeof row.value === 'boolean'"
                :id="`ai-action-${row.key}`"
                v-model="pendingAction.payload[row.key]"
                class="ai-panel__confirm-checkbox"
                type="checkbox"
              />
              <textarea
                v-else-if="row.key === 'description'"
                :id="`ai-action-${row.key}`"
                v-model="pendingAction.payload[row.key]"
                class="ai-panel__confirm-input"
                rows="2"
              />
              <input
                v-else
                :id="`ai-action-${row.key}`"
                v-model="pendingAction.payload[row.key]"
                class="ai-panel__confirm-input"
                :type="inputTypeForKey(row.key, row.value)"
              />
            </div>
          </template>
        </div>

        <div class="ai-panel__confirm-card-actions">
          <button
            class="ai-panel__btn ai-panel__btn--cancel"
            :disabled="isConfirming"
            @click="aiStore.cancelAction"
          >
            <XCircle :size="15" /> 取消
          </button>
          <button
            class="ai-panel__btn ai-panel__btn--confirm"
            :disabled="isConfirming"
            @click="aiStore.confirmAction"
          >
            <Loader2 v-if="isConfirming" :size="15" class="ai-panel__spin" />
            <CheckCircle v-else :size="15" />
            {{ isConfirming ? '执行中…' : '确认执行' }}
          </button>
        </div>
      </div>

      <!-- Inline error -->
      <div v-if="error" class="ai-panel__error">
        <AlertCircle :size="14" />
        <span>{{ error }}</span>
      </div>
    </div>

    <!-- Input -->
    <div class="ai-panel__input-area">
      <textarea
        v-model="inputText"
        class="ai-panel__input"
        placeholder="输入消息…（Enter 发送，Shift+Enter 换行）"
        rows="2"
        :disabled="isLoading"
        @keydown="handleKeydown"
      />
      <button
        class="ai-panel__send"
        :disabled="!inputText.trim() || isLoading"
        @click="handleSend"
        aria-label="发送"
      >
        <Loader2 v-if="isLoading" :size="18" class="ai-panel__spin" />
        <Send v-else :size="18" />
      </button>
    </div>
  </div>
</template>

<style lang="scss" scoped>
@use '@/assets/styles/variables' as *;
@use '@/assets/styles/mixins' as *;

.ai-panel {
  position: relative;
  display: flex;
  flex-direction: column;
  height: 100%;
  background: $cream-light;

  .dark-mode & {
    background: $dark-card;
  }

  @media (max-width: 768px) {
    background: rgba($cream-light, 0.96);
    backdrop-filter: blur(18px);
  }

  // ── Header ──────────────────────────────────────────────────────────────

  &__header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: $spacing-md $spacing-lg;
    background: $primary;
    color: $text-white;
    border-radius: $radius-xl $radius-xl 0 0;
    flex-shrink: 0;

    .dark-mode & {
      background: $primary-dark;
    }

    @media (max-width: 768px) {
      border-radius: 0;
      padding: $spacing-sm $spacing-md;
      min-height: 52px;
    }
  }

  &__header-left {
    display: flex;
    align-items: center;
    gap: $spacing-sm;
  }

  &__avatar {
    font-size: 24px;
    line-height: 1;
  }

  &__title {
    font-size: $font-size-body;
    font-weight: $font-weight-bold;
  }

  &__subtitle {
    font-size: $font-size-caption;
    opacity: 0.85;
  }

  &__header-actions {
    display: flex;
    align-items: center;
    gap: $spacing-xs;
  }

  &__icon-btn {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 28px;
    height: 28px;
    border: none;
    border-radius: $radius-circle;
    background: rgba(255, 255, 255, 0.2);
    color: $text-white;
    cursor: pointer;
    @include transition(background-color);

    &:hover { background: rgba(255, 255, 255, 0.35); }
  }

  // ── Guide ────────────────────────────────────────────────────────────────

  &__guide-backdrop {
    position: absolute;
    inset: 0;
    z-index: 30;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: $spacing-lg;
    background: rgba(42, 35, 31, 0.36);
    backdrop-filter: blur(8px);

    @media (max-width: 768px) {
      padding: $spacing-md;
      align-items: flex-end;
    }
  }

  &__guide-card {
    width: min(100%, 420px);
    max-height: 88%;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    border-radius: $radius-xl;
    background: white;
    color: $text-primary;
    box-shadow: $shadow-lg;

    .dark-mode & {
      background: $dark-card;
      color: $dark-text;
    }
  }

  &__guide-header {
    display: flex;
    justify-content: space-between;
    gap: $spacing-md;
    padding: $spacing-lg $spacing-lg $spacing-md;
    background: linear-gradient(135deg, rgba($primary, 0.18), rgba($info, 0.12));

    h3 {
      margin: 2px 0 0;
      font-size: $font-size-h3;
      color: $text-primary;

      .dark-mode & { color: $dark-text; }
    }
  }

  &__guide-kicker {
    font-size: $font-size-caption;
    font-weight: $font-weight-bold;
    color: $primary-dark;

    .dark-mode & { color: $primary-light; }
  }

  &__guide-close {
    width: 30px;
    height: 30px;
    display: flex;
    align-items: center;
    justify-content: center;
    border: none;
    border-radius: $radius-circle;
    background: rgba($primary, 0.14);
    color: $primary-dark;
    cursor: pointer;
  }

  &__guide-body {
    display: flex;
    flex-direction: column;
    gap: $spacing-md;
    padding: $spacing-lg;
    overflow-y: auto;
    @include custom-scrollbar;
  }

  &__guide-step {
    display: flex;
    gap: $spacing-md;

    h4 {
      margin: 0 0 4px;
      font-size: $font-size-body;
      color: $text-primary;

      .dark-mode & { color: $dark-text; }
    }

    p {
      margin: 0;
      font-size: $font-size-small;
      line-height: $line-height-body;
      color: $text-secondary;

      .dark-mode & { color: $dark-text-secondary; }
    }
  }

  &__guide-icon {
    width: 34px;
    height: 34px;
    border-radius: $radius-lg;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    background: $primary-lighter;
    color: $primary-dark;
  }

  &__guide-examples {
    padding: $spacing-md;
    border-radius: $radius-lg;
    background: rgba($cream, 0.65);

    .dark-mode & { background: rgba($dark-input, 0.75); }
  }

  &__guide-examples-title {
    margin-bottom: $spacing-sm;
    font-size: $font-size-caption;
    font-weight: $font-weight-bold;
    color: $text-secondary;

    .dark-mode & { color: $dark-text-secondary; }
  }

  &__guide-example {
    display: block;
    width: 100%;
    margin-top: $spacing-xs;
    padding: $spacing-sm $spacing-md;
    border: 1px solid rgba($primary, 0.22);
    border-radius: $radius-md;
    background: white;
    color: $text-primary;
    text-align: left;
    font-size: $font-size-small;
    cursor: pointer;

    &:hover { border-color: $primary; }

    .dark-mode & {
      background: $dark-input;
      color: $dark-text;
    }
  }

  &__guide-footer {
    padding: $spacing-md $spacing-lg $spacing-lg;
    border-top: 1px solid rgba($primary, 0.12);

    p {
      margin: $spacing-sm 0 0;
      text-align: center;
      font-size: $font-size-caption;
      color: $text-secondary;

      .dark-mode & { color: $dark-text-secondary; }
    }
  }

  &__guide-primary {
    width: 100%;
    padding: $spacing-sm $spacing-md;
    border: none;
    border-radius: $radius-md;
    background: $primary;
    color: $text-white;
    font-weight: $font-weight-bold;
    cursor: pointer;
    box-shadow: $shadow-sm;
  }

  // ── Messages ─────────────────────────────────────────────────────────────

  &__messages {
    flex: 1 1 auto;
    min-height: 0;
    overflow-y: auto;
    overscroll-behavior: contain;
    touch-action: pan-y;
    padding: $spacing-lg;
    display: flex;
    flex-direction: column;
    gap: $spacing-md;
    @include custom-scrollbar;
    -webkit-overflow-scrolling: touch;

    @media (max-width: 768px) {
      padding: $spacing-md;
    }
  }

  &__welcome {
    text-align: center;
    color: $text-secondary;
    font-size: $font-size-small;
    padding: $spacing-xl 0;

    .dark-mode & { color: $dark-text-secondary; }
  }

  &__welcome-emoji {
    font-size: 40px;
    margin-bottom: $spacing-sm;
  }

  &__bubble-row {
    display: flex;
    align-items: flex-end;
    gap: $spacing-sm;

    &--user {
      flex-direction: row-reverse;
    }
  }

  &__bubble-avatar {
    width: 30px;
    height: 30px;
    border-radius: $radius-circle;
    background: $primary-lighter;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 16px;
    flex-shrink: 0;
    font-weight: $font-weight-bold;
    color: $primary-dark;

    &--user {
      background: $primary;
      color: $text-white;
      font-size: $font-size-caption;
    }
  }

  &__bubble {
    max-width: 78%;
    padding: $spacing-sm $spacing-md;
    border-radius: $radius-lg;
    font-size: $font-size-small;
    line-height: $line-height-body;
    white-space: pre-wrap;
    word-break: break-word;

    &--assistant {
      background: white;
      color: $text-primary;
      border-bottom-left-radius: $radius-xs;
      box-shadow: $shadow-sm;

      .dark-mode & {
        background: $dark-input;
        color: $dark-text;
      }
    }

    &--user {
      background: $primary;
      color: $text-white;
      border-bottom-right-radius: $radius-xs;
    }
  }

  &__typing {
    display: flex;
    gap: 4px;
    align-items: center;
    padding: $spacing-sm $spacing-md;
    background: white;
    border-radius: $radius-lg;
    border-bottom-left-radius: $radius-xs;
    box-shadow: $shadow-sm;

    .dark-mode & { background: $dark-input; }

    span {
      width: 7px;
      height: 7px;
      background: $primary;
      border-radius: $radius-circle;
      animation: ai-typing 1.2s ease-in-out infinite;

      &:nth-child(2) { animation-delay: 0.2s; }
      &:nth-child(3) { animation-delay: 0.4s; }
    }
  }

  // ── Confirmation card ────────────────────────────────────────────────────

  &__confirm-card {
    background: white;
    height: min(66dvh, 720px);
    max-height: min(66dvh, 720px);
    display: flex;
    flex-direction: column;
    border-radius: $radius-lg;
    border: 1.5px solid $primary-light;
    overflow: hidden;
    box-shadow: $shadow-md;

    .dark-mode & {
      background: $dark-input;
      border-color: $primary-dark;
    }
  }

  &__confirm-card-header {
    display: flex;
    align-items: center;
    gap: $spacing-sm;
    padding: $spacing-sm $spacing-md;
    background: $primary-lighter;
    font-size: $font-size-small;
    font-weight: $font-weight-bold;
    color: $primary-dark;

    .dark-mode & {
      background: rgba($primary-dark, 0.2);
      color: $primary-light;
    }
  }

  &__confirm-card-body {
    padding: $spacing-md;
    display: flex;
    flex-direction: column;
    gap: $spacing-sm;
    overflow-y: auto;
    overscroll-behavior: contain;
    -webkit-overflow-scrolling: touch;
    @include custom-scrollbar;
  }

  &__confirm-summary {
    padding: $spacing-sm $spacing-md;
    background: rgba($primary, 0.08);
    border-radius: $radius-md;
    color: $text-primary;
    font-size: $font-size-small;
    font-weight: $font-weight-medium;

    .dark-mode & { color: $dark-text; }
  }

  &__confirm-row {
    display: flex;
    align-items: baseline;
    gap: $spacing-sm;

    &--stacked {
      align-items: stretch;
      flex-direction: column;
      gap: $spacing-xs;
    }
  }

  &__confirm-label {
    font-size: $font-size-caption;
    color: $text-secondary;
    min-width: 40px;
    flex-shrink: 0;

    .dark-mode & { color: $dark-text-secondary; }
  }

  &__confirm-input {
    width: 100%;
    min-width: 0;
    padding: 7px $spacing-sm;
    border: 1px solid $primary-light;
    border-radius: $radius-md;
    background: $cream-light;
    color: $text-primary;
    font-size: $font-size-small;
    font-family: inherit;

    &:focus {
      outline: none;
      border-color: $primary;
      box-shadow: 0 0 0 2px rgba($primary, 0.12);
    }

    .dark-mode & {
      background: $dark-input;
      border-color: rgba($primary-light, 0.35);
      color: $dark-text;
    }

    &--amount {
      font-weight: $font-weight-bold;
      color: $primary-dark;
    }
  }

  &__confirm-checkbox {
    width: 18px;
    height: 18px;
    accent-color: $primary;
  }

  &__confirm-check {
    display: flex;
    align-items: center;
    gap: $spacing-xs;
    font-size: $font-size-small;
    color: $text-primary;

    .dark-mode & { color: $dark-text; }
  }

  &__confirm-value {
    font-size: $font-size-small;
    color: $text-primary;
    font-weight: $font-weight-medium;

    .dark-mode & { color: $dark-text; }

    &--amount {
      font-size: $font-size-h3;
      font-weight: $font-weight-bold;
      color: $primary-dark;
    }
  }

  &__confirm-badge {
    display: inline-flex;
    align-items: center;
    padding: 2px $spacing-sm;
    border-radius: $radius-pill;
    font-size: $font-size-caption;
    font-weight: $font-weight-medium;

    &--big {
      background: rgba($warning, 0.15);
      color: $warning;
    }

    &--split {
      background: rgba($info, 0.15);
      color: $info;
    }
  }

  &__confirm-splits {
    display: flex;
    gap: $spacing-sm;
    align-items: flex-start;

    ul {
      list-style: none;
      padding: 0;
      margin: 0;
      font-size: $font-size-caption;
      color: $text-secondary;
    }
  }

  &__split-editor {
    display: flex;
    flex-direction: column;
    gap: $spacing-xs;
    padding: $spacing-sm;
    border-radius: $radius-sm;
    background: rgba($info, 0.08);
    border: 1px solid rgba($info, 0.18);
  }

  &__split-editor-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: $spacing-sm;
    font-size: $font-size-caption;
    font-weight: $font-weight-medium;
    color: $text-primary;

    > div {
      display: flex;
      gap: $spacing-xs;
      flex-wrap: wrap;
      justify-content: flex-end;
    }

    .dark-mode & { color: $dark-text; }
  }

  &__split-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) 120px auto;
    gap: $spacing-xs;
    align-items: center;

    @media (max-width: 480px) {
      grid-template-columns: 1fr;
    }
  }

  &__split-empty {
    font-size: $font-size-caption;
    color: $text-secondary;

    .dark-mode & { color: $dark-text-secondary; }
  }

  &__confirm-card-actions {
    display: flex;
    gap: $spacing-sm;
    padding: $spacing-sm $spacing-md $spacing-md;
    border-top: 1px solid rgba($primary, 0.12);
    background: inherit;
    flex-shrink: 0;
  }

  &__btn {
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    gap: $spacing-xs;
    padding: $spacing-sm $spacing-md;
    border: none;
    border-radius: $radius-sm;
    font-size: $font-size-small;
    font-weight: $font-weight-medium;
    cursor: pointer;
    @include transition(all);

    &:disabled { opacity: 0.6; cursor: not-allowed; }

    &--cancel {
      background: rgba($error, 0.1);
      color: $error;

      &:hover:not(:disabled) { background: rgba($error, 0.2); }
    }

    &--confirm {
      background: $primary;
      color: $text-white;

      &:hover:not(:disabled) { background: $primary-dark; }
    }
  }

  &__batch-toolbar {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: $spacing-sm;
    font-size: $font-size-caption;
    color: $text-secondary;

    .dark-mode & { color: $dark-text-secondary; }
  }

  &__action-step {
    padding: $spacing-sm;
    border-radius: $radius-sm;
    background: rgba($primary, 0.06);
    border: 1px solid rgba($primary, 0.12);
    font-size: $font-size-small;
    color: $text-primary;

    p {
      margin: $spacing-xs 0 0;
      color: $text-secondary;
      font-size: $font-size-caption;
    }

    .dark-mode & {
      color: $dark-text;
      background: rgba($primary-light, 0.08);
      border-color: rgba($primary-light, 0.16);

      p { color: $dark-text-secondary; }
    }
  }

  &__expense-item {
    display: flex;
    flex-direction: column;
    gap: $spacing-sm;
    padding: $spacing-sm;
    border: 1px solid rgba($primary, 0.16);
    border-radius: $radius-md;
    background: rgba($primary, 0.04);

    .dark-mode & {
      background: rgba($primary-dark, 0.12);
      border-color: rgba($primary-light, 0.2);
    }
  }

  &__expense-item-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: $spacing-sm;
    font-size: $font-size-small;
    color: $text-primary;

    .dark-mode & { color: $dark-text; }
  }

  &__mini-btn {
    border: none;
    border-radius: $radius-sm;
    padding: 4px $spacing-sm;
    background: rgba($primary, 0.12);
    color: $primary-dark;
    font-size: $font-size-caption;
    cursor: pointer;

    &:hover { background: rgba($primary, 0.2); }

    &--danger {
      background: rgba($error, 0.1);
      color: $error;

      &:hover { background: rgba($error, 0.18); }
    }
  }

  // ── Admin danger banner ───────────────────────────────────────────────────

  &__confirm-danger-banner {
    display: flex;
    align-items: center;
    gap: $spacing-sm;
    padding: $spacing-sm $spacing-md;
    background: rgba($error, 0.08);
    border: 1px solid rgba($error, 0.2);
    border-radius: $radius-md;
    color: $error;
    font-size: $font-size-small;
    font-weight: $font-weight-medium;

    .dark-mode & {
      background: rgba($error, 0.12);
      border-color: rgba($error, 0.3);
    }
  }

  // ── Error ────────────────────────────────────────────────────────────────

  &__error {
    display: flex;
    align-items: center;
    gap: $spacing-xs;
    padding: $spacing-sm $spacing-md;
    background: rgba($error, 0.08);
    border-radius: $radius-sm;
    color: $error;
    font-size: $font-size-caption;
  }

  // ── Input ────────────────────────────────────────────────────────────────

  &__input-area {
    display: flex;
    align-items: flex-end;
    gap: $spacing-sm;
    padding: $spacing-md;
    padding-bottom: calc(#{$spacing-md} + env(safe-area-inset-bottom));
    border-top: 1px solid $primary-lighter;
    background: rgba($cream-light, 0.96);
    backdrop-filter: blur(16px);
    flex-shrink: 0;

    .dark-mode & {
      border-top-color: $dark-input;
      background: rgba($dark-card, 0.96);
    }

    @media (max-width: 768px) {
      padding: $spacing-sm $spacing-md;
      padding-bottom: calc(#{$spacing-sm} + env(safe-area-inset-bottom));
    }
  }

  &__input {
    flex: 1;
    resize: none;
    border: 1.5px solid $primary-lighter;
    border-radius: $radius-lg;
    padding: $spacing-sm;
    font-size: 16px;
    font-family: inherit;
    color: $text-primary;
    background: white;
    outline: none;
    @include transition(border-color);

    .dark-mode & {
      background: $dark-input;
      color: $dark-text;
      border-color: $dark-input;
    }

    &:focus { border-color: $primary; }
    &::placeholder { color: $text-light; }
  }

  &__send {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 40px;
    height: 40px;
    border: none;
    border-radius: $radius-lg;
    background: $primary;
    color: $text-white;
    cursor: pointer;
    flex-shrink: 0;
    @include transition(background-color);

    &:hover:not(:disabled) { background: $primary-dark; }
    &:disabled { opacity: 0.5; cursor: not-allowed; }
  }

  &__spin {
    animation: ai-spin 1s linear infinite;
  }
}

@keyframes ai-typing {
  0%, 80%, 100% { transform: scale(0.6); opacity: 0.5; }
  40% { transform: scale(1); opacity: 1; }
}

@keyframes ai-spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
