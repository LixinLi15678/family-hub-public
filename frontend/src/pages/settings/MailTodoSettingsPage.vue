<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Mail, RefreshCw, Trash2, CheckCircle2, AlertTriangle } from 'lucide-vue-next'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
import BaseCard from '@/components/common/BaseCard.vue'
import BaseButton from '@/components/common/BaseButton.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { mailTodoApi } from '@/utils/api'
import { useUserStore } from '@/stores/user'
import { useUIStore } from '@/stores/ui'
import type { FamilyMember, MailTodoAccount, MailTodoProvider } from '@/types'

const userStore = useUserStore()
const uiStore = useUIStore()

const providers = ref<MailTodoProvider[]>([])
const accounts = ref<MailTodoAccount[]>([])
const isLoading = ref(false)
const isSaving = ref(false)
const busyAccountId = ref<number | null>(null)
const form = ref<{
  provider: 'gmail' | 'qq' | '163'
  email: string
  password: string
  assigned_to: number
  unread_only: boolean
  is_enabled: boolean
}>({
  provider: 'gmail',
  email: '',
  password: '',
  assigned_to: userStore.user?.id || 0,
  unread_only: true,
  is_enabled: true,
})

const members = computed<FamilyMember[]>(() => userStore.familyMembers || [])
const selectedProvider = computed(() => providers.value.find(item => item.provider === form.value.provider))

function responseData<T>(response: any): T {
  return (response?.data?.data ?? response?.data) as T
}


function parseServerDateTime(value: string): Date {
  const hasTimezone = /[zZ]|[+-]\d{2}:?\d{2}$/.test(value)
  return new Date(hasTimezone ? value : `${value}Z`)
}

function formatServerDateTime(value?: string | null): string {
  if (!value) return '尚未同步'
  return parseServerDateTime(value).toLocaleString()
}

function memberName(id?: number) {
  if (!id) return '未设置'
  const member = members.value.find(item => item.user_id === id)
  return member?.username || member?.user?.username || `成员 ${id}`
}

async function loadData() {
  isLoading.value = true
  try {
    const [providerResp, accountResp] = await Promise.all([
      mailTodoApi.listProviders(),
      mailTodoApi.listAccounts(),
      userStore.fetchFamilyMembers().catch(() => undefined),
    ])
    providers.value = responseData<MailTodoProvider[]>(providerResp)
    accounts.value = responseData<MailTodoAccount[]>(accountResp)
    if (!form.value.assigned_to && userStore.user?.id) form.value.assigned_to = userStore.user.id
  } finally {
    isLoading.value = false
  }
}

async function saveAccount() {
  if (!form.value.email || !form.value.password || !form.value.assigned_to) {
    uiStore.showError('请填写邮箱、授权码并选择指派人')
    return
  }
  isSaving.value = true
  try {
    const response = await mailTodoApi.createAccount(form.value)
    const account = responseData<MailTodoAccount>(response)
    accounts.value = [account, ...accounts.value.filter(item => item.id !== account.id)]
    form.value.email = ''
    form.value.password = ''
    uiStore.showSuccess('邮箱自动待办配置已保存')
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '保存失败')
  } finally {
    isSaving.value = false
  }
}

async function toggleAccount(account: MailTodoAccount) {
  busyAccountId.value = account.id
  try {
    const response = await mailTodoApi.updateAccount(account.id, { is_enabled: !account.is_enabled })
    const updated = responseData<MailTodoAccount>(response)
    accounts.value = accounts.value.map(item => item.id === updated.id ? updated : item)
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '更新失败')
  } finally {
    busyAccountId.value = null
  }
}

async function testAccount(account: MailTodoAccount) {
  busyAccountId.value = account.id
  try {
    await mailTodoApi.testAccount(account.id)
    uiStore.showSuccess('邮箱连接成功')
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '连接测试失败')
  } finally {
    busyAccountId.value = null
  }
}

async function syncAccount(account: MailTodoAccount) {
  busyAccountId.value = account.id
  try {
    const response = await mailTodoApi.syncAccount(account.id)
    const result = responseData<{ checked_count: number; created_count: number; skipped_count: number; error_count: number }>(response)
    uiStore.showSuccess(`检查 ${result.checked_count} 封，创建 ${result.created_count} 个待办`)
    await loadData()
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '同步失败')
    await loadData()
  } finally {
    busyAccountId.value = null
  }
}

async function deleteAccount(account: MailTodoAccount) {
  if (!window.confirm(`确认删除 ${account.email} 的邮件自动待办配置吗？已创建的待办不会删除。`)) return
  busyAccountId.value = account.id
  try {
    await mailTodoApi.deleteAccount(account.id)
    accounts.value = accounts.value.filter(item => item.id !== account.id)
    uiStore.showSuccess('邮箱配置已删除')
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '删除失败')
  } finally {
    busyAccountId.value = null
  }
}

onMounted(loadData)
</script>

<template>
  <DefaultLayout>
    <div class="mail-settings-page">
      <div class="page-header">
        <div>
          <span class="eyebrow">AI 邮件待办</span>
          <h1>邮件自动待办设置</h1>
          <p>连接 Gmail / QQ / 163 邮箱。系统会用 AI 判断邮件是否需要处理，创建无截止日期的待办，并在标题后标注来源。</p>
        </div>
      </div>

      <BaseCard class="form-card">
        <div class="card-title">
          <Mail :size="22" />
          <div>
            <h2>添加邮箱</h2>
            <p>请填写邮箱客户端授权码 / App Password，不要填写网页登录密码。</p>
          </div>
        </div>
        <div class="form-grid">
          <label>
            <span>邮箱来源</span>
            <select v-model="form.provider">
              <option v-for="provider in providers" :key="provider.provider" :value="provider.provider">
                {{ provider.label }}
              </option>
            </select>
            <small>{{ selectedProvider?.credential_hint }}</small>
          </label>
          <label>
            <span>邮箱地址</span>
            <input v-model="form.email" type="email" placeholder="name@example.com" />
          </label>
          <label>
            <span>授权码</span>
            <input v-model="form.password" type="password" placeholder="邮箱 IMAP 授权码" />
          </label>
          <label>
            <span>待办指派给</span>
            <select v-model.number="form.assigned_to">
              <option v-for="member in members" :key="member.user_id" :value="member.user_id">
                {{ member.username || member.user?.username || `成员 ${member.user_id}` }}
              </option>
            </select>
          </label>
        </div>
        <div class="form-options">
          <label><input v-model="form.unread_only" type="checkbox" /> 只处理未读邮件</label>
          <label><input v-model="form.is_enabled" type="checkbox" /> 保存后启用</label>
        </div>
        <BaseButton :disabled="isSaving" @click="saveAccount">
          <LoadingSpinner v-if="isSaving" size="sm" />
          <span v-else>保存邮箱配置</span>
        </BaseButton>
      </BaseCard>

      <BaseCard>
        <div class="section-title">
          <div>
            <h2>已配置邮箱</h2>
            <p>自动同步规则：每天 8:30 同步一次；8:30 到 24:00 每小时同步；夜间不自动同步。</p>
          </div>
          <button class="icon-btn" @click="loadData"><RefreshCw :size="16" /></button>
        </div>
        <LoadingSpinner v-if="isLoading" />
        <EmptyState v-else-if="accounts.length === 0" title="还没有邮箱配置" description="添加一个邮箱后，AI 会开始帮你筛选需要处理的邮件。" />
        <div v-else class="account-list">
          <div v-for="account in accounts" :key="account.id" class="account-item">
            <div class="account-main">
              <div class="account-title">
                <strong>{{ account.email }}</strong>
                <span :class="account.is_enabled ? 'pill pill--success' : 'pill'">{{ account.is_enabled ? '启用中' : '已停用' }}</span>
                <span v-if="account.last_error" class="pill pill--danger"><AlertTriangle :size="12" /> 有错误</span>
                <span v-else class="pill pill--success"><CheckCircle2 :size="12" /> 正常</span>
              </div>
              <span>{{ account.provider }} · 指派给 {{ memberName(account.assigned_to) }} · {{ account.unread_only ? '只处理未读' : '处理近 7 天邮件' }}</span>
              <small>上次同步：{{ formatServerDateTime(account.last_sync_at) }}</small>
              <p v-if="account.last_error" class="error-text">{{ account.last_error }}</p>
            </div>
            <div class="account-actions">
              <button class="ghost-btn" :disabled="busyAccountId === account.id" @click="testAccount(account)">测试连接</button>
              <button class="ghost-btn" :disabled="busyAccountId === account.id" @click="syncAccount(account)">立即同步</button>
              <button class="ghost-btn" :disabled="busyAccountId === account.id" @click="toggleAccount(account)">{{ account.is_enabled ? '停用' : '启用' }}</button>
              <button class="ghost-btn ghost-btn--danger" :disabled="busyAccountId === account.id" @click="deleteAccount(account)"><Trash2 :size="14" /> 删除</button>
            </div>
          </div>
        </div>
      </BaseCard>
    </div>
  </DefaultLayout>
</template>

<style scoped lang="scss">
.mail-settings-page { max-width: 1180px; margin: 0 auto; display: grid; gap: 18px; }
.page-header { display: flex; justify-content: space-between; gap: 16px; }
.eyebrow { color: var(--color-primary); font-weight: 700; font-size: 13px; }
h1 { margin: 6px 0; font-size: 30px; }
p, small { color: var(--color-text-secondary); }
.form-card { overflow: hidden; }
.card-title, .section-title { display: flex; gap: 12px; align-items: center; justify-content: space-between; margin-bottom: 14px; }
.card-title { justify-content: flex-start; }
.card-title h2, .section-title h2 { margin: 0 0 4px; }
.card-title p, .section-title p { margin: 0; }
.form-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px; }
label { display: grid; gap: 7px; color: var(--color-text-secondary); font-size: 13px; }
input, select { border: 1px solid var(--color-border); border-radius: 12px; padding: 10px 12px; background: var(--color-bg-primary); color: var(--color-text-primary); }
.form-options { display: flex; gap: 16px; flex-wrap: wrap; margin: 14px 0; }
.form-options label { display: flex; align-items: center; gap: 7px; }
.account-list { display: grid; gap: 12px; }
.account-item { display: flex; justify-content: space-between; gap: 14px; padding: 14px; border: 1px solid var(--color-border); border-radius: 18px; background: var(--color-bg-primary); }
.account-main { display: grid; gap: 5px; min-width: 0; }
.account-title { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.account-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
.pill { display: inline-flex; align-items: center; gap: 4px; padding: 4px 8px; border-radius: 999px; background: rgba(148, 163, 184, 0.16); color: var(--color-text-secondary); font-size: 12px; }
.pill--success { background: rgba(34, 197, 94, 0.14); color: #16a34a; }
.pill--danger { background: rgba(239, 68, 68, 0.14); color: #dc2626; }
.error-text { margin: 0; color: #dc2626; font-size: 13px; }
.ghost-btn, .icon-btn { border: none; background: rgba(148, 163, 184, 0.10); color: var(--color-primary); cursor: pointer; display: inline-flex; align-items: center; gap: 6px; border-radius: 999px; padding: 8px 10px; }
.ghost-btn--danger { color: #dc2626; background: rgba(239, 68, 68, 0.10); }
.icon-btn { width: 34px; height: 34px; justify-content: center; padding: 0; }
@media (max-width: 780px) { .form-grid { grid-template-columns: 1fr; } .account-item { flex-direction: column; } .account-actions { justify-content: stretch; } .account-actions > * { flex: 1; justify-content: center; } }
</style>
