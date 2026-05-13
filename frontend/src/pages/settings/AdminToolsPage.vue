<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { storeToRefs } from 'pinia'
import {
  ShieldCheck,
  Coins,
  Sparkles,
  Ticket,
  Plus,
  Minus,
  Trash2,
  RefreshCw,
  Wand2,
  Clock3,
  UserMinus,
  UserCog,
  Landmark,
} from 'lucide-vue-next'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
import BaseCard from '@/components/common/BaseCard.vue'
import BaseButton from '@/components/common/BaseButton.vue'
import Avatar from '@/components/common/Avatar.vue'
import LevelBadge from '@/components/common/LevelBadge.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import { useUserStore } from '@/stores/user'
import { useUIStore } from '@/stores/ui'
import { adminApi } from '@/utils/api'
import { getLevelInfo } from '@/utils/level'
import type { AdminMemberCenter, AdminMember, AdminCoupon } from '@/types'

const router = useRouter()
const userStore = useUserStore()
const uiStore = useUIStore()

const { isAdmin } = storeToRefs(userStore)

const isLoading = ref(false)
const isSaving = ref(false)
const memberCenter = ref<AdminMemberCenter | null>(null)
const previewToLevel = ref(25)
const previewFromLevel = ref(24)
const previewChainCount = ref(3)

const balanceInputs = reactive<Record<number, string>>({})
const expInputs = reactive<Record<number, string>>({})
const reasonInputs = reactive<Record<number, string>>({})
const couponNameInputs = reactive<Record<number, string>>({})
const couponQtyInputs = reactive<Record<number, number>>({})
const couponDescInputs = reactive<Record<number, string>>({})
const accountingSync = ref<any | null>(null)
const memberSearch = ref('')
const syncStatusFilter = ref<'all' | 'active' | 'disabled' | 'failed' | 'none'>('all')

const members = computed(() => memberCenter.value?.members || [])
const levelEffectTiers = computed(() => memberCenter.value?.level_effect_tiers || [])
const operationLogs = computed(() => memberCenter.value?.recent_operations || [])
const canManageAdmins = computed(() => !!memberCenter.value?.can_manage_admins)
const providerStatuses = computed(() => accountingSync.value?.providers || [])
const accountingMembers = computed(() => accountingSync.value?.members || [])
const configuredProviderCount = computed(() => providerStatuses.value.filter((provider: any) => provider.configured).length)
const accountingSummary = computed(() => {
  const connections = accountingMembers.value.flatMap((member: any) => member.connections || [])
  return {
    members: accountingMembers.value.length,
    connections: connections.length,
    active: connections.filter((item: any) => item.status === 'active').length,
    disabled: connections.filter((item: any) => item.status === 'disabled').length,
    failed: connections.filter((item: any) => item.latest_log?.status === 'failed' || item.last_error).length,
  }
})
const filteredMembers = computed(() => {
  const query = memberSearch.value.trim().toLowerCase()
  return members.value.filter((member) => {
    const syncs = syncConnectionsFor(member.user_id)
    const matchesQuery = !query || `${member.username} ${member.email}`.toLowerCase().includes(query)
    const matchesStatus = syncStatusFilter.value === 'all'
      || (syncStatusFilter.value === 'none' && syncs.length === 0)
      || syncs.some((connection: any) => syncStatusFilter.value === 'failed' ? connection.last_error || connection.latest_log?.status === 'failed' : connection.status === syncStatusFilter.value)
    return matchesQuery && matchesStatus
  })
})

function initMemberForms() {
  members.value.forEach((member) => {
    balanceInputs[member.user_id] = String(member.points_balance ?? 0)
    expInputs[member.user_id] = String(member.points_spent_total ?? 0)
    reasonInputs[member.user_id] = ''
    couponNameInputs[member.user_id] = ''
    couponQtyInputs[member.user_id] = Math.max(1, Number(couponQtyInputs[member.user_id] || 1))
    couponDescInputs[member.user_id] = ''
  })
}

async function loadAccountingSync() {
  const response = await adminApi.getAccountingSync()
  accountingSync.value = response.data.data || response.data
}

async function loadMemberCenter() {
  isLoading.value = true
  try {
    const [memberResponse] = await Promise.all([
      adminApi.getMemberCenter(),
      loadAccountingSync().catch(() => undefined),
    ])
    memberCenter.value = memberResponse.data.data || memberResponse.data
    initMemberForms()
  } catch (err: any) {
    uiStore.showError(err?.detail || '加载管理员数据失败')
  } finally {
    isLoading.value = false
  }
}

function syncMember(userId: number): any {
  return (accountingSync.value?.members || []).find((item: any) => item.user_id === userId)
}

function syncConnectionsFor(userId: number): any[] {
  return syncMember(userId)?.connections || []
}

function shortId(value?: string): string {
  if (!value) return '无指纹'
  return value.length > 8 ? value.slice(0, 8) : value
}

function setupSourceLabel(connection: any): string {
  return connection.setup_source === 'admin' ? '管理员代配置' : '用户自助配置'
}

function providerLabel(key: string): string {
  return providerStatuses.value.find((item: any) => item.provider === key)?.display_name || key
}

function providerConfigured(key: string): boolean {
  return !!providerStatuses.value.find((item: any) => item.provider === key)?.configured
}

function syncSummary(userId: number): string {
  const connections = syncConnectionsFor(userId)
  if (!connections.length) return '未配置同步账户'
  const active = connections.filter((item: any) => item.status === 'active').length
  return `${connections.length} 个账户 · ${active} 个启用`
}

async function updateAdminSyncConnection(connection: any, status: 'active' | 'disabled' | 'deleted') {
  if (status === 'deleted' && !window.confirm(`确认删除同步账户“${connection.account_name}”吗？历史导入、支出和日志会保留。`)) return
  isSaving.value = true
  try {
    if (status === 'deleted') {
      await adminApi.deleteSyncConnection(connection.id)
    } else {
      await adminApi.updateSyncConnection(connection.id, { status })
    }
    uiStore.showSuccess(status === 'deleted' ? '同步账户已删除' : '同步账户已更新')
    await loadAccountingSync()
  } catch (err: any) {
    uiStore.showError(err?.detail || '更新同步账户失败')
  } finally {
    isSaving.value = false
  }
}

function roleLabel(member: AdminMember): string {
  if (member.is_super_admin || member.role === 'super_admin') return '超级管理员'
  if (member.role === 'admin') return '管理员'
  return '成员'
}

async function updateMemberRole(member: AdminMember, role: 'admin' | 'member') {
  const action = role === 'admin' ? '设为管理员' : '移除管理员权限'
  if (!window.confirm(`确认要将 ${member.username} ${action}吗？`)) return

  isSaving.value = true
  try {
    await adminApi.updateMemberRole(member.user_id, role)
    uiStore.showSuccess(`${member.username} 权限已更新`)
    await loadMemberCenter()
    await userStore.fetchFamilyMembers()
  } catch (err: any) {
    uiStore.showError(err?.detail || '更新成员权限失败')
  } finally {
    isSaving.value = false
  }
}

async function removeMember(member: AdminMember) {
  const first = window.confirm(`第一次确认：确定要将 ${member.username} 移出家庭吗？该操作不会删除账号，但会让 TA 失去当前家庭访问权限。`)
  if (!first) return
  const second = window.confirm(`第二次确认：请再次确认移除 ${member.username}。`)
  if (!second) return

  isSaving.value = true
  try {
    await adminApi.removeMember(member.user_id)
    uiStore.showSuccess(`${member.username} 已移出家庭`)
    await loadMemberCenter()
    await userStore.fetchFamilyMembers()
  } catch (err: any) {
    uiStore.showError(err?.detail || '移除成员失败')
  } finally {
    isSaving.value = false
  }
}

function getMemberLevel(member: AdminMember): number {
  return getLevelInfo(member.points_spent_total || 0).level
}

async function saveBalance(member: AdminMember) {
  const target = Math.max(0, Math.floor(Number(balanceInputs[member.user_id] || 0)))
  if (!Number.isFinite(target)) {
    uiStore.showError('请输入有效钻石数量')
    return
  }
  isSaving.value = true
  try {
    await adminApi.setMemberBalance(member.user_id, {
      target_balance: target,
      reason: reasonInputs[member.user_id] || undefined,
    })
    uiStore.showSuccess(`${member.username} 的钻石已更新`)
    await loadMemberCenter()
  } catch (err: any) {
    uiStore.showError(err?.detail || '更新钻石失败')
  } finally {
    isSaving.value = false
  }
}

async function saveExperience(member: AdminMember) {
  const target = Math.max(0, Math.floor(Number(expInputs[member.user_id] || 0)))
  if (!Number.isFinite(target)) {
    uiStore.showError('请输入有效经验值')
    return
  }
  isSaving.value = true
  try {
    await adminApi.setMemberExperience(member.user_id, {
      target_spent_total: target,
      reason: reasonInputs[member.user_id] || undefined,
    })
    uiStore.showSuccess(`${member.username} 的等级经验已更新`)
    await loadMemberCenter()
  } catch (err: any) {
    uiStore.showError(err?.detail || '更新经验失败')
  } finally {
    isSaving.value = false
  }
}

async function addCoupon(member: AdminMember) {
  const name = String(couponNameInputs[member.user_id] || '').trim()
  const quantity = Math.max(1, Math.floor(Number(couponQtyInputs[member.user_id] || 1)))
  if (!name) {
    uiStore.showError('请填写券名称')
    return
  }
  isSaving.value = true
  try {
    await adminApi.addMemberCoupon(member.user_id, {
      name,
      quantity,
      description: couponDescInputs[member.user_id] || undefined,
    })
    couponNameInputs[member.user_id] = ''
    couponQtyInputs[member.user_id] = 1
    couponDescInputs[member.user_id] = ''
    uiStore.showSuccess(`${member.username} 券已添加`)
    await loadMemberCenter()
  } catch (err: any) {
    uiStore.showError(err?.detail || '添加券失败')
  } finally {
    isSaving.value = false
  }
}

async function removeCoupon(member: AdminMember, coupon: AdminCoupon, removeAll: boolean = false) {
  isSaving.value = true
  try {
    await adminApi.deleteMemberCoupon(member.user_id, coupon.id, removeAll ? coupon.quantity : 1)
    uiStore.showSuccess(removeAll ? '券已删除' : '券数量 -1')
    await loadMemberCenter()
  } catch (err: any) {
    uiStore.showError(err?.detail || '删除券失败')
  } finally {
    isSaving.value = false
  }
}

function previewLevelEffect() {
  const toLevel = Math.max(1, Math.floor(Number(previewToLevel.value || 1)))
  const fromLevel = Math.max(0, Math.floor(Number(previewFromLevel.value || toLevel - 1)))
  userStore.enqueueLevelUpPreview(toLevel, { fromLevel, spent: 0 })
  uiStore.showInfo(`已触发 Lv.${fromLevel} -> Lv.${toLevel} 特效预览`)
}

function previewLevelChain() {
  const chain = Math.max(1, Math.floor(Number(previewChainCount.value || 1)))
  const startFrom = Math.max(0, Math.floor(Number(previewFromLevel.value || 1)))
  const safeTo = Math.max(1, Math.floor(Number(previewToLevel.value || startFrom + 1)))
  const step = Math.max(1, Math.floor((safeTo - startFrom) / chain) || 1)
  for (let i = 0; i < chain; i += 1) {
    const from = startFrom + i * step
    const to = Math.min(75, from + step)
    userStore.enqueueLevelUpPreview(to, { fromLevel: from, spent: 0 })
  }
  uiStore.showInfo('已触发连升特效预览队列')
}

onMounted(async () => {
  if (!isAdmin.value) return
  await loadMemberCenter()
})
</script>

<template>
  <DefaultLayout title="管理员功能" show-back>
    <div class="admin-tools">
      <BaseCard v-if="!isAdmin" variant="outlined" padding="lg" class="admin-tools__forbidden">
        <div class="admin-tools__forbidden-content">
          <ShieldCheck :size="22" />
          <span>仅家庭管理员可访问此页面</span>
        </div>
        <BaseButton variant="outline" @click="router.push('/settings')">返回设置</BaseButton>
      </BaseCard>

      <template v-else>
        <BaseCard variant="elevated" padding="lg" class="admin-tools__headline">
          <div class="admin-tools__headline-top">
            <div class="admin-tools__headline-title">
              <ShieldCheck :size="20" />
              <span>家庭管理控制台</span>
            </div>
            <BaseButton variant="ghost" :disabled="isLoading" @click="loadMemberCenter">
              <RefreshCw :size="16" />
              刷新
            </BaseButton>
          </div>
          <p class="admin-tools__headline-text">
            可以手动编辑成员钻石与等级经验、管理成员券库存、任免管理员并移除家庭成员。AI Agent 不具备管理员操作权限。
          </p>
        </BaseCard>

        <div class="admin-tools__overview-grid">
          <BaseCard variant="elevated" padding="md" class="admin-tools__metric-card">
            <span>成员数</span>
            <strong>{{ accountingSummary.members }}</strong>
            <small>家庭成员配置覆盖</small>
          </BaseCard>
          <BaseCard variant="elevated" padding="md" class="admin-tools__metric-card">
            <span>同步账户</span>
            <strong>{{ accountingSummary.connections }}</strong>
            <small>{{ accountingSummary.active }} 启用 · {{ accountingSummary.disabled }} 停用</small>
          </BaseCard>
          <BaseCard variant="elevated" padding="md" class="admin-tools__metric-card" :class="{ 'admin-tools__metric-card--danger': accountingSummary.failed > 0 }">
            <span>异常账户</span>
            <strong>{{ accountingSummary.failed }}</strong>
            <small>最近同步失败或有错误</small>
          </BaseCard>
          <BaseCard variant="elevated" padding="md" class="admin-tools__metric-card">
            <span>Provider</span>
            <strong>{{ configuredProviderCount }}/{{ providerStatuses.length }}</strong>
            <small>真实银行接入准备状态</small>
          </BaseCard>
        </div>

        <BaseCard variant="elevated" padding="lg" class="admin-tools__provider-card">
          <div class="admin-tools__section-title">
            <Landmark :size="18" />
            <span>AI 记账 Provider 接入状态</span>
          </div>
          <div class="admin-tools__provider-grid">
            <div v-for="provider in providerStatuses" :key="provider.provider" class="admin-tools__provider-item" :class="{ 'admin-tools__provider-item--ready': provider.configured }">
              <strong>{{ provider.display_name }}</strong>
              <span>{{ provider.configured ? '已配置' : '未配置' }}</span>
              <small v-if="!provider.configured">缺少：{{ provider.missing_env?.join(', ') || '实现接入' }}</small>
              <small v-else>可用于真实银行账户同步</small>
            </div>
          </div>
        </BaseCard>

        <BaseCard variant="elevated" padding="lg" class="admin-tools__filters">
          <div class="admin-tools__section-title">
            <UserCog :size="18" />
            <span>成员与同步账户筛选</span>
          </div>
          <div class="admin-tools__filter-row">
            <input v-model="memberSearch" type="search" placeholder="搜索成员姓名或邮箱" />
            <select v-model="syncStatusFilter">
              <option value="all">全部成员</option>
              <option value="active">有启用账户</option>
              <option value="disabled">有停用账户</option>
              <option value="failed">有同步异常</option>
              <option value="none">未配置账户</option>
            </select>
          </div>
        </BaseCard>

        <BaseCard variant="elevated" padding="lg" class="admin-tools__lab">
          <div class="admin-tools__section-title">
            <Wand2 :size="18" />
            <span>升级特效实验室</span>
          </div>

          <div class="admin-tools__lab-grid">
            <label class="admin-tools__field">
              <span>起始等级</span>
              <input v-model.number="previewFromLevel" type="number" min="0" max="75" />
            </label>
            <label class="admin-tools__field">
              <span>目标等级</span>
              <input v-model.number="previewToLevel" type="number" min="1" max="75" />
            </label>
            <label class="admin-tools__field">
              <span>连升次数</span>
              <input v-model.number="previewChainCount" type="number" min="1" max="8" />
            </label>
          </div>

          <div class="admin-tools__lab-actions">
            <BaseButton variant="primary" @click="previewLevelEffect">预览单次升级</BaseButton>
            <BaseButton variant="outline" @click="previewLevelChain">预览连升队列</BaseButton>
          </div>

          <div class="admin-tools__tiers">
            <div
              v-for="tier in levelEffectTiers"
              :key="`${tier.min_level}-${tier.max_level}`"
              class="admin-tools__tier-item"
            >
              <span class="admin-tools__tier-range">Lv.{{ tier.min_level }}-{{ tier.max_level }}</span>
              <span class="admin-tools__tier-label">{{ tier.label }}</span>
              <span class="admin-tools__tier-desc">{{ tier.description }}</span>
            </div>
          </div>
        </BaseCard>

        <div v-if="isLoading" class="admin-tools__loading">
          <LoadingSpinner size="lg" />
        </div>

        <template v-else>
          <BaseCard
            v-for="member in filteredMembers"
            :key="member.user_id"
            variant="elevated"
            padding="lg"
            class="admin-tools__member"
          >
            <div class="admin-tools__member-header">
              <div class="admin-tools__member-basic">
                <Avatar :name="member.username" :src="member.avatar_url" size="md" />
                <div>
                  <div class="admin-tools__member-name">
                    <span>{{ member.username }}</span>
                    <span class="admin-tools__role-tag" :class="{ 'admin-tools__role-tag--super': member.is_super_admin }">
                      {{ roleLabel(member) }}
                    </span>
                  </div>
                  <div class="admin-tools__member-email">{{ member.email }}</div>
                </div>
              </div>
              <LevelBadge :level="getMemberLevel(member)" size="sm" />
            </div>

            <div class="admin-tools__member-admin-actions">
              <BaseButton
                v-if="canManageAdmins && member.role === 'member' && member.can_change_role"
                variant="outline"
                size="sm"
                :disabled="isSaving"
                @click="updateMemberRole(member, 'admin')"
              >
                <UserCog :size="14" />
                设为管理员
              </BaseButton>
              <BaseButton
                v-if="canManageAdmins && member.role === 'admin' && member.can_change_role"
                variant="outline"
                size="sm"
                :disabled="isSaving"
                @click="updateMemberRole(member, 'member')"
              >
                <UserCog :size="14" />
                移除管理员
              </BaseButton>
              <BaseButton
                v-if="member.can_remove"
                variant="ghost"
                size="sm"
                :disabled="isSaving"
                @click="removeMember(member)"
              >
                <UserMinus :size="14" />
                移除成员
              </BaseButton>
            </div>

            <div class="admin-tools__sync-box">
              <div class="admin-tools__coupon-title">
                <Landmark :size="14" />
                <span>AI 记账同步配置</span>
                <small>{{ syncSummary(member.user_id) }}</small>
              </div>

              <div v-if="syncConnectionsFor(member.user_id).length" class="admin-tools__sync-list">
                <div v-for="connection in syncConnectionsFor(member.user_id)" :key="connection.id" class="admin-tools__sync-item">
                  <div>
                    <strong>{{ connection.account_name }}</strong>
                    <em :class="providerConfigured(connection.provider) ? 'admin-tools__ready-badge' : 'admin-tools__warn-badge'">{{ connection.provider }}</em>
                    <span>{{ providerLabel(connection.provider) }} · {{ connection.institution_name }} · {{ connection.account_mask ? `尾号 ${connection.account_mask}` : '未设置尾号' }} · {{ connection.status }}</span>
                    <span>归属 #{{ connection.owner_user_id }} · {{ setupSourceLabel(connection) }} · 指纹 {{ shortId(connection.external_account_id) }}</span>
                    <small v-if="connection.latest_log"><Activity :size="12" /> 拉取 {{ connection.latest_log.fetched_count }} · 新增 {{ connection.latest_log.created_count }} · 重复 {{ connection.latest_log.duplicate_count }} · 错误 {{ connection.latest_log.error_count }}</small>
                    <small v-if="connection.last_error" class="admin-tools__sync-error">{{ connection.last_error }}</small>
                  </div>
                  <div class="admin-tools__coupon-actions">
                    <button type="button" class="admin-tools__icon-btn" :disabled="isSaving" @click="updateAdminSyncConnection(connection, connection.status === 'active' ? 'disabled' : 'active')">
                      {{ connection.status === 'active' ? '停' : '启' }}
                    </button>
                    <button type="button" class="admin-tools__icon-btn admin-tools__icon-btn--danger" :disabled="isSaving" @click="updateAdminSyncConnection(connection, 'deleted')">
                      <Trash2 :size="14" />
                    </button>
                  </div>
                </div>
              </div>
              <div v-else class="admin-tools__empty-coupons">该成员还没有同步账户</div>

            </div>

            <div class="admin-tools__editor-grid">
              <label class="admin-tools__field">
                <span><Coins :size="14" /> 钻石余额</span>
                <input v-model="balanceInputs[member.user_id]" type="number" min="0" />
              </label>

              <label class="admin-tools__field">
                <span><Sparkles :size="14" /> 等级经验(累计消费钻石)</span>
                <input v-model="expInputs[member.user_id]" type="number" min="0" />
              </label>

              <label class="admin-tools__field admin-tools__field--wide">
                <span>调整原因（可选）</span>
                <input v-model="reasonInputs[member.user_id]" type="text" placeholder="例如：活动补偿、手动校准" />
              </label>
            </div>

            <div class="admin-tools__editor-actions">
              <BaseButton
                variant="primary"
                :disabled="isSaving"
                :loading="isSaving"
                @click="saveBalance(member)"
              >
                保存钻石
              </BaseButton>
              <BaseButton
                variant="outline"
                :disabled="isSaving"
                :loading="isSaving"
                @click="saveExperience(member)"
              >
                保存经验
              </BaseButton>
            </div>

            <div class="admin-tools__coupon-title">
              <Ticket :size="14" />
              <span>成员券</span>
            </div>

            <div v-if="member.coupons.length" class="admin-tools__coupon-list">
              <div
                v-for="coupon in member.coupons"
                :key="coupon.id"
                class="admin-tools__coupon-item"
              >
                <div class="admin-tools__coupon-main">
                  <span class="admin-tools__coupon-name">{{ coupon.name }}</span>
                  <span class="admin-tools__coupon-qty">x{{ coupon.quantity }}</span>
                  <span v-if="coupon.description" class="admin-tools__coupon-desc">{{ coupon.description }}</span>
                </div>
                <div class="admin-tools__coupon-actions">
                  <button
                    type="button"
                    class="admin-tools__icon-btn"
                    :disabled="isSaving"
                    @click="removeCoupon(member, coupon, false)"
                  >
                    <Minus :size="14" />
                  </button>
                  <button
                    type="button"
                    class="admin-tools__icon-btn admin-tools__icon-btn--danger"
                    :disabled="isSaving"
                    @click="removeCoupon(member, coupon, true)"
                  >
                    <Trash2 :size="14" />
                  </button>
                </div>
              </div>
            </div>
            <div v-else class="admin-tools__empty-coupons">暂无券</div>

            <div class="admin-tools__coupon-add">
              <input v-model="couponNameInputs[member.user_id]" type="text" placeholder="券名称，例如：免洗碗券" />
              <input v-model.number="couponQtyInputs[member.user_id]" type="number" min="1" max="9999" />
              <input v-model="couponDescInputs[member.user_id]" type="text" placeholder="说明（可选）" />
              <BaseButton variant="ghost" :disabled="isSaving" @click="addCoupon(member)">
                <Plus :size="14" />
                添加
              </BaseButton>
            </div>
          </BaseCard>

          <BaseCard variant="elevated" padding="lg" class="admin-tools__logs">
            <div class="admin-tools__section-title">
              <Clock3 :size="18" />
              <span>最近管理操作</span>
            </div>

            <div v-if="operationLogs.length" class="admin-tools__log-list">
              <div v-for="log in operationLogs" :key="log.id" class="admin-tools__log-item">
                <div class="admin-tools__log-main">
                  <span class="admin-tools__log-user">{{ log.username }}</span>
                  <span class="admin-tools__log-type">{{ log.op_type === 'balance' ? '钻石' : '经验' }}</span>
                  <span class="admin-tools__log-delta">{{ log.delta > 0 ? `+${log.delta}` : log.delta }}</span>
                  <span class="admin-tools__log-target">目标 {{ log.target }}</span>
                </div>
                <div class="admin-tools__log-meta">
                  <span>{{ new Date(log.created_at).toLocaleString() }}</span>
                  <span v-if="log.reason">{{ log.reason }}</span>
                </div>
              </div>
            </div>
            <div v-else class="admin-tools__empty-coupons">暂无操作记录</div>
          </BaseCard>
        </template>
      </template>
    </div>
  </DefaultLayout>
</template>

<style lang="scss" scoped>
@use '@/assets/styles/variables' as *;
@use '@/assets/styles/mixins' as *;

.admin-tools {
  max-width: 980px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: $spacing-lg;
}

.admin-tools__forbidden {
  margin-top: $spacing-xl;
}

.admin-tools__forbidden-content {
  display: flex;
  align-items: center;
  gap: $spacing-sm;
  margin-bottom: $spacing-md;
  color: $text-primary;

  .dark-mode & {
    color: $dark-text;
  }
}

.admin-tools__headline-top {
  @include flex-between;
  margin-bottom: $spacing-sm;
}

.admin-tools__headline-title {
  display: flex;
  align-items: center;
  gap: $spacing-sm;
  font-weight: $font-weight-bold;
  color: $text-primary;

  .dark-mode & {
    color: $dark-text;
  }
}

.admin-tools__headline-text {
  margin: 0;
  color: $text-secondary;
  font-size: $font-size-small;

  .dark-mode & {
    color: $dark-text-secondary;
  }
}

.admin-tools__section-title {
  display: flex;
  align-items: center;
  gap: $spacing-xs;
  margin-bottom: $spacing-md;
  color: $text-primary;
  font-weight: $font-weight-bold;

  .dark-mode & {
    color: $dark-text;
  }
}


.admin-tools__overview-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: $spacing-md;

  @include tablet {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

.admin-tools__metric-card {
  display: flex;
  flex-direction: column;
  gap: 4px;

  span, small { color: $text-secondary; font-size: $font-size-caption; }
  strong { color: $text-primary; font-size: 1.8rem; }

  &--danger strong { color: $error; }
}

.admin-tools__provider-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: $spacing-sm;

  @include tablet { grid-template-columns: 1fr; }
}

.admin-tools__provider-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: $spacing-sm;
  border: 1px solid rgba($warning, 0.26);
  border-radius: $radius-md;
  background: rgba($warning, 0.06);

  span { color: $warning; font-weight: $font-weight-bold; font-size: $font-size-caption; }
  small { color: $text-secondary; font-size: $font-size-caption; }

  &--ready {
    border-color: rgba($success, 0.26);
    background: rgba($success, 0.06);
    span { color: $success; }
  }
}

.admin-tools__filter-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 220px;
  gap: $spacing-md;

  @include tablet { grid-template-columns: 1fr; }

  input, select {
    width: 100%;
    padding: $spacing-sm $spacing-md;
    border: 1px solid rgba($text-light, 0.2);
    border-radius: $radius-sm;
    background: white;
    color: $text-primary;
  }
}

.admin-tools__ready-badge,
.admin-tools__warn-badge {
  display: inline-flex;
  width: fit-content;
  padding: 2px 6px;
  border-radius: $radius-pill;
  font-size: $font-size-caption;
  font-style: normal;
}

.admin-tools__ready-badge { color: $success; background: rgba($success, 0.12); }
.admin-tools__warn-badge { color: $warning; background: rgba($warning, 0.12); }

.admin-tools__lab-grid {
  display: grid;
  gap: $spacing-md;
  grid-template-columns: repeat(3, minmax(0, 1fr));

  @include tablet {
    grid-template-columns: 1fr;
  }
}

.admin-tools__field {
  display: flex;
  flex-direction: column;
  gap: $spacing-xs;

  span {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    font-size: $font-size-caption;
    color: $text-secondary;
  }

  input {
    width: 100%;
    padding: $spacing-sm $spacing-md;
    border: 1px solid rgba($text-light, 0.2);
    border-radius: $radius-sm;
    background: white;
    color: $text-primary;
    font-size: $font-size-small;

    .dark-mode & {
      background: $dark-input;
      color: $dark-text;
      border-color: rgba(255, 255, 255, 0.12);
    }
  }
}

.admin-tools__lab-actions {
  display: flex;
  gap: $spacing-sm;
  margin: $spacing-md 0;
  flex-wrap: wrap;
}

.admin-tools__tiers {
  display: grid;
  gap: $spacing-sm;
}

.admin-tools__tier-item {
  display: grid;
  grid-template-columns: 120px 120px 1fr;
  gap: $spacing-sm;
  font-size: $font-size-caption;
  padding: $spacing-xs 0;
  border-bottom: 1px dashed rgba($text-light, 0.18);

  @include tablet {
    grid-template-columns: 1fr;
  }
}

.admin-tools__tier-range {
  color: $primary;
  font-weight: $font-weight-bold;
}

.admin-tools__tier-label {
  color: $text-primary;
}

.admin-tools__tier-desc {
  color: $text-secondary;
}

.admin-tools__loading {
  @include flex-center;
  min-height: 240px;
}

.admin-tools__member {
  display: flex;
  flex-direction: column;
  gap: $spacing-md;
}

.admin-tools__member-header {
  @include flex-between;
}

.admin-tools__member-basic {
  display: flex;
  align-items: center;
  gap: $spacing-md;
}

.admin-tools__member-admin-actions {
  display: flex;
  gap: $spacing-sm;
  flex-wrap: wrap;
}

.admin-tools__member-name {
  display: flex;
  align-items: center;
  gap: $spacing-xs;
  font-weight: $font-weight-bold;
  color: $text-primary;

  .dark-mode & {
    color: $dark-text;
  }
}

.admin-tools__role-tag {
  font-size: $font-size-caption;
  padding: 2px 6px;
  border-radius: $radius-pill;
  background: rgba($primary, 0.14);
  color: $primary;

  &--super {
    background: rgba($warning, 0.16);
    color: $warning;
  }
}

.admin-tools__member-email {
  font-size: $font-size-caption;
  color: $text-secondary;
}

.admin-tools__editor-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: $spacing-md;

  @include tablet {
    grid-template-columns: 1fr;
  }
}

.admin-tools__field--wide {
  grid-column: 1 / -1;
}

.admin-tools__editor-actions {
  display: flex;
  gap: $spacing-sm;
  flex-wrap: wrap;
}


.admin-tools__sync-box {
  border: 1px solid rgba($primary, 0.18);
  border-radius: $radius-md;
  padding: $spacing-md;
  background: rgba($primary, 0.05);
}

.admin-tools__sync-list {
  display: flex;
  flex-direction: column;
  gap: $spacing-xs;
  margin: $spacing-sm 0;
}

.admin-tools__sync-item {
  @include flex-between;
  gap: $spacing-sm;
  border: 1px solid rgba($text-light, 0.16);
  border-radius: $radius-sm;
  padding: $spacing-sm;
  background: rgba(255, 255, 255, 0.55);

  > div:first-child {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-width: 0;
  }

  span, small {
    color: $text-secondary;
    font-size: $font-size-caption;
    display: inline-flex;
    align-items: center;
    gap: 4px;
    flex-wrap: wrap;
  }
}

.admin-tools__sync-error {
  color: $error !important;
}

.admin-tools__coupon-title {
  display: inline-flex;
  align-items: center;
  gap: $spacing-xs;
  color: $text-primary;
  font-weight: $font-weight-medium;

  .dark-mode & {
    color: $dark-text;
  }
}

.admin-tools__coupon-list {
  display: flex;
  flex-direction: column;
  gap: $spacing-xs;
}

.admin-tools__coupon-item {
  @include flex-between;
  gap: $spacing-sm;
  border: 1px solid rgba($text-light, 0.18);
  border-radius: $radius-sm;
  padding: $spacing-sm $spacing-md;
}

.admin-tools__coupon-main {
  display: flex;
  align-items: center;
  gap: $spacing-xs;
  flex-wrap: wrap;
}

.admin-tools__coupon-name {
  font-weight: $font-weight-medium;
}

.admin-tools__coupon-qty {
  color: $primary;
  font-weight: $font-weight-bold;
}

.admin-tools__coupon-desc {
  color: $text-secondary;
  font-size: $font-size-caption;
}

.admin-tools__coupon-actions {
  display: inline-flex;
  gap: 6px;
}

.admin-tools__icon-btn {
  @include flex-center;
  width: 28px;
  height: 28px;
  border: 1px solid rgba($text-light, 0.24);
  border-radius: $radius-sm;
  background: transparent;
  color: $text-secondary;
  cursor: pointer;

  &--danger {
    color: $error;
    border-color: rgba($error, 0.4);
  }
}

.admin-tools__empty-coupons {
  font-size: $font-size-small;
  color: $text-secondary;
}

.admin-tools__coupon-add {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) 92px minmax(0, 1.4fr) auto;
  gap: $spacing-sm;

  @include tablet {
    grid-template-columns: 1fr;
  }

  input {
    width: 100%;
    padding: $spacing-sm $spacing-md;
    border: 1px solid rgba($text-light, 0.2);
    border-radius: $radius-sm;
    background: white;
    color: $text-primary;
    font-size: $font-size-small;

    .dark-mode & {
      background: $dark-input;
      color: $dark-text;
      border-color: rgba(255, 255, 255, 0.12);
    }
  }
}

.admin-tools__logs {
  margin-bottom: $spacing-lg;
}

.admin-tools__log-list {
  display: flex;
  flex-direction: column;
  gap: $spacing-xs;
}

.admin-tools__log-item {
  border-bottom: 1px solid rgba($text-light, 0.14);
  padding: $spacing-xs 0;
}

.admin-tools__log-main {
  display: flex;
  align-items: center;
  gap: $spacing-xs;
  font-size: $font-size-small;
  flex-wrap: wrap;
}

.admin-tools__log-user {
  font-weight: $font-weight-medium;
}

.admin-tools__log-type {
  color: $text-secondary;
}

.admin-tools__log-delta {
  color: $primary;
}

.admin-tools__log-target {
  color: $text-secondary;
}

.admin-tools__log-meta {
  margin-top: 2px;
  display: flex;
  gap: $spacing-sm;
  color: $text-light;
  font-size: $font-size-caption;
  flex-wrap: wrap;
}
</style>
