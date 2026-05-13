<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Upload, FileSpreadsheet, CheckCircle2, AlertTriangle, RefreshCw, Landmark, Trash2, Activity, X } from 'lucide-vue-next'
import BaseCard from '@/components/common/BaseCard.vue'
import BaseButton from '@/components/common/BaseButton.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { expenseApi, expenseImportApi, expenseSyncApi, currencyApi } from '@/utils/api'
import { useUserStore } from '@/stores/user'
import { useUIStore } from '@/stores/ui'
import type { Currency, ExpenseCategory, ExpenseImportBatch, ExpenseImportConfirmItem, ExpenseImportRow, ExpenseImportSmartReview, ExpenseSyncConnection, ExpenseSyncLog, ExpenseSyncProvider, FamilyMember } from '@/types'

const props = withDefaults(defineProps<{ embedded?: boolean }>(), { embedded: false })

const userStore = useUserStore()
const uiStore = useUIStore()

const selectedFile = ref<File | null>(null)
const source = ref('auto')
const isUploading = ref(false)
const isConfirming = ref(false)
const isLoading = ref(false)
const isLinkingPlaid = ref(false)
const togglingConnectionId = ref<number | null>(null)
const deletingConnectionId = ref<number | null>(null)
const isDeletingBatchId = ref<number | null>(null)
const isRollingBackBatchId = ref<number | null>(null)
const isLoadingSmartReview = ref(false)
const syncingConnectionId = ref<number | null>(null)
const syncProviders = ref<ExpenseSyncProvider[]>([])
const syncConnections = ref<ExpenseSyncConnection[]>([])
const syncLogs = ref<Record<number, ExpenseSyncLog[]>>({})
const loadingLogsConnectionId = ref<number | null>(null)
const batch = ref<ExpenseImportBatch | null>(null)
const isReviewWindowOpen = ref(false)
const smartReview = ref<ExpenseImportSmartReview | null>(null)
const batches = ref<ExpenseImportBatch[]>([])
const categories = ref<ExpenseCategory[]>([])
const currencies = ref<Currency[]>([])
const selectedRowIds = ref<Set<number>>(new Set())
const rowDrafts = ref<Record<number, ExpenseImportConfirmItem>>({})
const rowFilter = ref<'all' | 'ready' | 'duplicates' | 'errors' | 'imported' | 'ignored'>('all')

const sourceOptions = [
  { value: 'auto', label: '自动识别' },
  { value: 'wechat', label: '微信支付' },
  { value: 'alipay', label: '支付宝' },
  { value: 'apple_card', label: 'Apple Card' },
  { value: 'chase', label: 'Chase' },
  { value: 'amex', label: 'Amex' },
  { value: 'citi', label: 'Citi' },
  { value: 'bank', label: '其他银行' },
]

const flatCategories = computed(() => flattenCategories(categories.value))
const members = computed<FamilyMember[]>(() => userStore.familyMembers || [])
const defaultCurrency = computed(() => currencies.value.find(c => c.code === 'CNY') || currencies.value[0])
const rows = computed(() => batch.value?.rows || [])
const importableRows = computed(() => rows.value.filter(row => row.status === 'pending' && !row.error_message && row.duplicate_status === 'none'))
const highConfidenceRows = computed(() => importableRows.value.filter(row => Number(row.suggestion_confidence || 0) >= 0.85))
const duplicateRows = computed(() => rows.value.filter(row => row.duplicate_status !== 'none'))
const errorRows = computed(() => rows.value.filter(row => row.error_message || row.status === 'error'))
const importedRows = computed(() => rows.value.filter(row => row.status === 'imported'))
const ignoredRows = computed(() => rows.value.filter(row => row.status === 'ignored'))
const selectedCount = computed(() => selectedRowIds.value.size)
const selectedTotal = computed(() => rows.value
  .filter(row => selectedRowIds.value.has(row.id))
  .reduce((sum, row) => sum + Number(ensureDraft(row).amount || row.amount || 0), 0)
)
const filteredRows = computed(() => {
  if (rowFilter.value === 'ready') return importableRows.value
  if (rowFilter.value === 'duplicates') return duplicateRows.value
  if (rowFilter.value === 'errors') return errorRows.value
  if (rowFilter.value === 'imported') return importedRows.value
  if (rowFilter.value === 'ignored') return ignoredRows.value
  return rows.value
})
const activeSyncConnections = computed(() => syncConnections.value.filter(connection => connection.status !== 'deleted'))
const plaidProvider = computed(() => syncProviders.value.find(provider => provider.provider === 'plaid'))
const plaidEnvironmentLabel = computed(() => plaidProvider.value?.environment === 'production' ? '银行账户' : '测试环境账户')
const plaidConnectLabel = computed(() => plaidProvider.value?.environment === 'production' ? '连接银行账户' : '连接 Plaid 测试环境')
const newConnectionSyncStartDate = ref(todayDateInput())
const connectionStartDateDrafts = ref<Record<number, string>>({})
const connectionNameDrafts = ref<Record<number, string>>({})
const selectedSourceLabel = computed(() => sourceOptions.find(option => option.value === source.value)?.label || '自动识别')
const selectedFileSize = computed(() => {
  if (!selectedFile.value) return ''
  const size = selectedFile.value.size
  if (size >= 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`
  return `${Math.max(1, Math.round(size / 1024))} KB`
})
const importProgressText = computed(() => {
  if (!batch.value) return '等待上传'
  if (batch.value.status === 'imported') return '已完成入账'
  if (batch.value.imported_rows > 0) return `已入账 ${batch.value.imported_rows} 条`
  return '等待确认'
})

function flattenCategories(items: ExpenseCategory[], depth = 0): ExpenseCategory[] {
  return items.flatMap(item => [
    { ...item, name: `${'　'.repeat(depth)}${item.icon || ''} ${item.name}`.trim() },
    ...flattenCategories(item.children || [], depth + 1),
  ])
}

function responseData<T>(response: any): T {
  return (response?.data?.data ?? response?.data) as T
}

function todayDateInput(): string {
  return new Date().toISOString().slice(0, 10)
}

function normalizeDateInput(value?: string | null): string {
  return value ? value.slice(0, 10) : ''
}

function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  selectedFile.value = input.files?.[0] || null
}

function ensureDraft(row: ExpenseImportRow): ExpenseImportConfirmItem {
  if (!rowDrafts.value[row.id]) {
    const currency = currencies.value.find(c => c.code === row.currency_code) || defaultCurrency.value
    rowDrafts.value[row.id] = {
      row_id: row.id,
      category_id: row.suggested_category_id || flatCategories.value[0]?.id,
      currency_id: currency?.id,
      user_id: row.suggested_user_id || userStore.user?.id,
      description: row.description || row.merchant || '',
      expense_date: row.transaction_date,
      amount: row.amount,
      split_user_ids: Array.isArray(row.raw_data?.split_user_ids) ? row.raw_data.split_user_ids.map(Number).filter(Boolean) : [],
      import_duplicate: false,
    }
  }
  return rowDrafts.value[row.id]
}

function resetSelectionForBatch(nextBatch: ExpenseImportBatch) {
  rowDrafts.value = {}
  selectedRowIds.value = new Set(
    (nextBatch.rows || [])
      .filter(row => row.status === 'pending' && row.duplicate_status === 'none' && !row.error_message && Number(row.suggestion_confidence || 0) >= 0.85)
      .map(row => row.id)
  )
  ;(nextBatch.rows || []).forEach(ensureDraft)
}

async function loadBootstrap() {
  isLoading.value = true
  try {
    const [categoryResp, currencyResp, batchResp, providerResp, syncResp] = await Promise.all([
      expenseApi.getCategories(),
      currencyApi.getCurrencies(),
      expenseImportApi.listBatches(10),
      expenseSyncApi.listProviders(),
      expenseSyncApi.listConnections(),
      userStore.fetchFamilyMembers().catch(() => undefined),
    ])
    categories.value = responseData<ExpenseCategory[]>(categoryResp)
    currencies.value = responseData<Currency[]>(currencyResp)
    batches.value = responseData<ExpenseImportBatch[]>(batchResp)
    syncProviders.value = responseData<ExpenseSyncProvider[]>(providerResp)
    syncConnections.value = responseData<ExpenseSyncConnection[]>(syncResp)
    connectionStartDateDrafts.value = Object.fromEntries(syncConnections.value.map(connection => [connection.id, normalizeDateInput(connection.sync_start_date)]))
    connectionNameDrafts.value = Object.fromEntries(syncConnections.value.map(connection => [connection.id, connection.account_name]))
    await Promise.all(syncConnections.value.slice(0, 3).map(connection => loadSyncLogs(connection.id).catch(() => undefined)))
  } finally {
    isLoading.value = false
  }
}

async function ensurePlaidScript() {
  if ((window as any).Plaid) return
  await new Promise<void>((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>('script[data-plaid-link]')
    if (existing) {
      existing.addEventListener('load', () => resolve(), { once: true })
      existing.addEventListener('error', () => reject(new Error('Plaid Link 加载失败')), { once: true })
      return
    }
    const script = document.createElement('script')
    script.src = 'https://cdn.plaid.com/link/v2/stable/link-initialize.js'
    script.async = true
    script.dataset.plaidLink = 'true'
    script.onload = () => resolve()
    script.onerror = () => reject(new Error('Plaid Link 加载失败'))
    document.head.appendChild(script)
  })
}

async function connectPlaid() {
  if (plaidProvider.value && !plaidProvider.value.configured) {
    uiStore.showError(`Plaid 尚未配置：缺少 ${plaidProvider.value.missing_env.join(', ')}`)
    return
  }
  isLinkingPlaid.value = true
  try {
    const tokenResponse = await expenseSyncApi.createPlaidLinkToken()
    const { link_token } = responseData<{ link_token: string }>(tokenResponse)
    await ensurePlaidScript()
    await new Promise<void>((resolve, reject) => {
      const handler = (window as any).Plaid.create({
        token: link_token,
        onSuccess: async (publicToken: string, metadata: any) => {
          try {
            const institutionName = metadata?.institution?.name || undefined
            const exchangeResponse = await expenseSyncApi.exchangePlaidPublicToken(publicToken, {
              sync_start_date: newConnectionSyncStartDate.value || undefined,
              institution_name: institutionName,
            })
            const { connections } = responseData<{ connections: ExpenseSyncConnection[] }>(exchangeResponse)
            syncConnections.value = [
              ...connections,
              ...syncConnections.value.filter(item => !connections.some(connection => connection.id === item.id)),
            ]
            connectionStartDateDrafts.value = {
              ...connectionStartDateDrafts.value,
              ...Object.fromEntries(connections.map(connection => [connection.id, normalizeDateInput(connection.sync_start_date)])),
            }
            connectionNameDrafts.value = {
              ...connectionNameDrafts.value,
              ...Object.fromEntries(connections.map(connection => [connection.id, connection.account_name])),
            }
            uiStore.showSuccess(`已连接 ${connections.length} 个 Plaid 账户`)
            resolve()
          } catch (err) {
            reject(err)
          }
        },
        onExit: (err: any) => {
          if (err) reject(new Error(err.display_message || err.error_message || 'Plaid Link 已退出'))
          else resolve()
        },
      })
      handler.open()
    })
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '连接 Plaid 失败')
  } finally {
    isLinkingPlaid.value = false
  }
}

async function syncNow(connection: ExpenseSyncConnection) {
  syncingConnectionId.value = connection.id
  try {
    const response = await expenseSyncApi.syncConnection(connection.id)
    const result = responseData<{ connection: ExpenseSyncConnection; batch?: ExpenseImportBatch | null; log?: ExpenseSyncLog }>(response)
    syncConnections.value = [result.connection, ...syncConnections.value.filter(item => item.id !== result.connection.id)]
    connectionStartDateDrafts.value = { ...connectionStartDateDrafts.value, [result.connection.id]: normalizeDateInput(result.connection.sync_start_date) }
    connectionNameDrafts.value = { ...connectionNameDrafts.value, [result.connection.id]: result.connection.account_name }
    if (result.log) {
      syncLogs.value = {
        ...syncLogs.value,
        [result.connection.id]: [result.log, ...(syncLogs.value[result.connection.id] || []).filter(item => item.id !== result.log?.id)].slice(0, 5),
      }
    }
    if (result.batch) {
      batch.value = result.batch
      resetSelectionForBatch(result.batch)
      await loadSmartReview(result.batch.id)
      await loadBatches()
      uiStore.showSuccess('同步完成，请审核后入账')
    } else {
      await loadBatches()
      uiStore.showSuccess('同步完成，没有新的可导入交易')
    }
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '同步失败')
  } finally {
    syncingConnectionId.value = null
  }
}

async function updateConnectionName(connection: ExpenseSyncConnection) {
  const nextName = (connectionNameDrafts.value[connection.id] || '').trim()
  if (!nextName) {
    connectionNameDrafts.value = { ...connectionNameDrafts.value, [connection.id]: connection.account_name }
    uiStore.showError('账户名称不能为空')
    return
  }
  if (nextName === connection.account_name) return
  togglingConnectionId.value = connection.id
  try {
    const response = await expenseSyncApi.updateConnection(connection.id, { account_name: nextName })
    const updated = responseData<ExpenseSyncConnection>(response)
    syncConnections.value = [updated, ...syncConnections.value.filter(item => item.id !== updated.id)]
    connectionNameDrafts.value = { ...connectionNameDrafts.value, [updated.id]: updated.account_name }
    uiStore.showSuccess('账户名称已更新')
  } catch (err: any) {
    connectionNameDrafts.value = { ...connectionNameDrafts.value, [connection.id]: connection.account_name }
    uiStore.showError(err?.detail || err?.message || '保存账户名称失败')
  } finally {
    togglingConnectionId.value = null
  }
}

async function updateConnectionSyncStartDate(connection: ExpenseSyncConnection) {
  const nextDate = connectionStartDateDrafts.value[connection.id] || undefined
  togglingConnectionId.value = connection.id
  try {
    const response = await expenseSyncApi.updateConnection(connection.id, { sync_start_date: nextDate })
    const updated = responseData<ExpenseSyncConnection>(response)
    syncConnections.value = [updated, ...syncConnections.value.filter(item => item.id !== updated.id)]
    connectionStartDateDrafts.value = { ...connectionStartDateDrafts.value, [updated.id]: normalizeDateInput(updated.sync_start_date) }
    uiStore.showSuccess(nextDate ? `已忽略 ${nextDate} 之前的交易` : '已取消同步日期限制')
  } catch (err: any) {
    connectionStartDateDrafts.value = { ...connectionStartDateDrafts.value, [connection.id]: normalizeDateInput(connection.sync_start_date) }
    uiStore.showError(err?.detail || err?.message || '保存同步起始日期失败')
  } finally {
    togglingConnectionId.value = null
  }
}

function syncConnectionSubtitle(connection: ExpenseSyncConnection): string {
  const institution = connection.institution_name === 'Plaid' ? '银行账户' : connection.institution_name
  const mask = connection.account_mask ? `尾号 ${connection.account_mask}` : '未设置尾号'
  const lastSync = connection.last_sync_at ? `上次同步 ${new Date(connection.last_sync_at).toLocaleString()}` : '尚未同步'
  return `${institution} · ${mask} · ${lastSync}`
}

function latestSyncLog(connectionId: number): ExpenseSyncLog | undefined {
  return syncLogs.value[connectionId]?.[0]
}

function syncLogText(log?: ExpenseSyncLog): string {
  if (!log) return '暂无同步记录'
  const status = log.status === 'failed' ? '失败' : log.created_count > 0 ? '有新交易' : '无新交易'
  return `${status} · 拉取 ${log.fetched_count} · 新增 ${log.created_count} · 重复 ${log.duplicate_count} · 错误 ${log.error_count}`
}

function syncLogTime(log?: ExpenseSyncLog): string {
  if (!log) return ''
  return new Date(log.finished_at || log.created_at).toLocaleString()
}

function syncLogClass(log?: ExpenseSyncLog): string {
  if (!log) return 'sync-log-pill'
  if (log.status === 'failed') return 'sync-log-pill sync-log-pill--danger'
  if (log.created_count > 0) return 'sync-log-pill sync-log-pill--success'
  return 'sync-log-pill sync-log-pill--neutral'
}

async function loadSyncLogs(connectionId: number) {
  loadingLogsConnectionId.value = connectionId
  try {
    const response = await expenseSyncApi.listLogs(connectionId, 5)
    syncLogs.value = { ...syncLogs.value, [connectionId]: responseData<ExpenseSyncLog[]>(response) }
  } finally {
    loadingLogsConnectionId.value = null
  }
}

async function toggleConnectionStatus(connection: ExpenseSyncConnection) {
  const nextStatus = connection.status === 'active' ? 'disabled' : 'active'
  togglingConnectionId.value = connection.id
  try {
    const response = await expenseSyncApi.updateConnection(connection.id, { status: nextStatus })
    const updated = responseData<ExpenseSyncConnection>(response)
    syncConnections.value = syncConnections.value.map(item => item.id === updated.id ? updated : item)
    uiStore.showSuccess(nextStatus === 'active' ? '同步账户已启用' : '同步账户已停用')
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '更新同步账户失败')
  } finally {
    togglingConnectionId.value = null
  }
}

async function deleteConnection(connection: ExpenseSyncConnection) {
  if (!window.confirm(`确认删除同步账户“${connection.account_name}”吗？历史导入、支出和同步日志会保留。`)) return
  deletingConnectionId.value = connection.id
  try {
    await expenseSyncApi.deleteConnection(connection.id)
    syncConnections.value = syncConnections.value.filter(item => item.id !== connection.id)
    uiStore.showSuccess('同步账户已删除')
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '删除同步账户失败')
  } finally {
    deletingConnectionId.value = null
  }
}

async function uploadFile() {
  if (!selectedFile.value) {
    uiStore.showError('请先选择 CSV、XLSX、OFX 或 QFX 账单文件')
    return
  }
  isUploading.value = true
  try {
    const response = await expenseImportApi.uploadFile(selectedFile.value, source.value)
    const nextBatch = responseData<ExpenseImportBatch>(response)
    batch.value = nextBatch
    isReviewWindowOpen.value = true
    resetSelectionForBatch(nextBatch)
    await loadSmartReview(nextBatch.id)
    uiStore.showSuccess('解析完成，请预览确认后入账')
    await loadBatches()
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '账单解析失败')
  } finally {
    isUploading.value = false
  }
}

async function loadBatch(batchId: number) {
  const response = await expenseImportApi.getBatch(batchId)
  const nextBatch = responseData<ExpenseImportBatch>(response)
  batch.value = nextBatch
  isReviewWindowOpen.value = true
  resetSelectionForBatch(nextBatch)
  await loadSmartReview(nextBatch.id)
}

function closeReviewWindow() {
  isReviewWindowOpen.value = false
}

async function loadSmartReview(batchId: number) {
  isLoadingSmartReview.value = true
  try {
    const response = await expenseImportApi.getSmartReview(batchId)
    smartReview.value = responseData<ExpenseImportSmartReview>(response)
  } catch {
    smartReview.value = null
  } finally {
    isLoadingSmartReview.value = false
  }
}

async function deleteBatch(item: ExpenseImportBatch) {
  if (item.imported_rows > 0 || item.status === 'imported' || item.status === 'partial') {
    uiStore.showError('这个批次已经有正式入账记录，请先在支出列表删除对应支出')
    return
  }
  const label = item.filename || `批次 #${item.id}`
  if (!window.confirm(`确认删除“${label}”及其中 ${item.total_rows} 条待确认记录吗？这只会删除导入/同步预览，不会删除正式支出。`)) {
    return
  }
  isDeletingBatchId.value = item.id
  try {
    await expenseImportApi.deleteBatch(item.id)
    batches.value = batches.value.filter(batchItem => batchItem.id !== item.id)
    if (batch.value?.id === item.id) {
      batch.value = null
      smartReview.value = null
      selectedRowIds.value = new Set()
      rowDrafts.value = {}
    }
    uiStore.showSuccess('已删除这批导入/同步记录')
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '删除导入记录失败')
  } finally {
    isDeletingBatchId.value = null
  }
}

async function rollbackBatch(item: ExpenseImportBatch) {
  if (item.imported_rows <= 0 && item.status !== 'imported' && item.status !== 'partial') {
    uiStore.showError('这个批次没有需要撤销的正式入账记录')
    return
  }
  const label = item.filename || `批次 #${item.id}`
  if (!window.confirm(`确认撤销“${label}”本批次已入账的 ${item.imported_rows} 条支出吗？只会删除该批次创建的支出，不会删除手动记账或其他批次记录。`)) {
    return
  }
  isRollingBackBatchId.value = item.id
  try {
    await expenseImportApi.rollbackBatch(item.id)
    await loadBatches()
    if (batch.value?.id === item.id) {
      await loadBatch(item.id)
    }
    uiStore.showSuccess('已撤销本批次入账')
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '撤销入账失败')
  } finally {
    isRollingBackBatchId.value = null
  }
}

async function loadBatches() {
  const response = await expenseImportApi.listBatches(10)
  batches.value = responseData<ExpenseImportBatch[]>(response)
}

function toggleRow(row: ExpenseImportRow, checked: boolean) {
  const next = new Set(selectedRowIds.value)
  const draft = ensureDraft(row)
  if (row.error_message || row.status !== 'pending') return
  if (row.duplicate_status !== 'none' && !draft.import_duplicate) return
  if (checked) next.add(row.id)
  else next.delete(row.id)
  selectedRowIds.value = next
  ensureDraft(row)
}

function toggleForceDuplicate(row: ExpenseImportRow, checked: boolean) {
  const draft = ensureDraft(row)
  draft.import_duplicate = checked
  if (!checked) {
    const next = new Set(selectedRowIds.value)
    next.delete(row.id)
    selectedRowIds.value = next
  }
}


function selectAllSafeRows() {
  selectedRowIds.value = new Set(importableRows.value.map(row => row.id))
}

function selectHighConfidenceRows() {
  selectedRowIds.value = new Set(highConfidenceRows.value.map(row => row.id))
}

async function ignoreRow(row: ExpenseImportRow) {
  if (!batch.value || row.status === 'imported') return
  const label = row.merchant || row.description || `第 ${row.row_index} 行`
  const ok = window.confirm(`确认忽略“${label}”吗？这只会忽略当前这条记录，并从本次全选中排除。`)
  if (!ok) return
  try {
    const response = await expenseImportApi.ignoreRow(batch.value.id, row.id)
    const updated = responseData<ExpenseImportRow>(response)
    if (batch.value?.rows) {
      batch.value.rows = batch.value.rows.map(item => item.id === updated.id ? updated : item)
    }
    const next = new Set(selectedRowIds.value)
    next.delete(row.id)
    selectedRowIds.value = next
    uiStore.showSuccess('已手动忽略')
    await loadBatches()
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '忽略失败')
  }
}

function suggestionText(row: ExpenseImportRow): string {
  const sourceMap: Record<string, string> = { merchant_rule: '规则', ai: 'AI', provider: '账单', keyword: '关键词', fallback: '默认' }
  const source = sourceMap[row.suggestion_source || 'fallback'] || row.suggestion_source || '默认'
  return `${source} · ${Math.round(Number(row.suggestion_confidence || 0) * 100)}%`
}

function categoryLabel(categoryId?: number): string {
  if (!categoryId) return '待选择分类'
  return flatCategories.value.find(category => category.id === categoryId)?.name || `分类 ${categoryId}`
}

function userLabel(userId?: number): string {
  if (!userId) return '当前用户'
  if (userStore.user?.id === userId) return userStore.user.username || '当前用户'
  const member = members.value.find(item => item.user_id === userId)
  return member?.username || member?.user?.username || `成员 ${userId}`
}

function splitUsersLabel(row: ExpenseImportRow): string {
  const ids = ensureDraft(row).split_user_ids || []
  if (!ids.length) return '不均摊'
  return ids.map(userLabel).join('、')
}

function clearSelection() {
  selectedRowIds.value = new Set()
}

function rawPreview(row: ExpenseImportRow): string {
  if (!row.raw_data) return '无原始行数据'
  return Object.entries(row.raw_data)
    .filter(([, value]) => value !== null && value !== undefined && String(value).trim() !== '')
    .map(([key, value]) => `${key}: ${value}`)
    .join(' ｜ ')
}

async function confirmItems(items: ExpenseImportConfirmItem[], emptyMessage: string) {
  if (!batch.value) return
  const validItems = items.filter(item => item.category_id && item.amount && item.expense_date)
  if (validItems.length === 0) {
    uiStore.showError(emptyMessage)
    return
  }

  isConfirming.value = true
  try {
    const response = await expenseImportApi.confirmBatch(batch.value.id, validItems)
    const result = responseData<{ imported_count: number; skipped_count: number; error_count: number; errors: string[] }>(response)
    uiStore.showSuccess(`已入账 ${result.imported_count} 条，跳过 ${result.skipped_count} 条`)
    if (result.errors?.length) uiStore.showError(result.errors.slice(0, 3).join('；'))
    await loadBatch(batch.value.id)
    await loadBatches()
    clearSelection()
  } catch (err: any) {
    uiStore.showError(err?.detail || err?.message || '确认导入失败')
  } finally {
    isConfirming.value = false
  }
}

async function confirmImport() {
  if (!batch.value || selectedRowIds.value.size === 0) {
    uiStore.showError('请选择要入账的记录')
    return
  }
  const items = rows.value
    .filter(row => selectedRowIds.value.has(row.id))
    .map(row => ensureDraft(row))
  await confirmItems(items, '选中的记录缺少分类、金额或日期')
}

async function confirmSmartHighConfidence() {
  if (!batch.value) return
  const smartRowIds = new Set((smartReview.value?.items || []).map(item => item.row_id))
  const targetRows = rows.value.filter(row => smartRowIds.has(row.id))
  if (targetRows.length === 0) {
    uiStore.showError('当前没有可一键确认的高置信账单')
    return
  }
  const ok = window.confirm(`确认一键入账 ${targetRows.length} 条高置信账单吗？疑似重复和错误记录不会入账。`)
  if (!ok) return
  await confirmItems(targetRows.map(row => ensureDraft(row)), '高置信记录缺少分类、金额或日期')
}

function rowBadgeClass(row: ExpenseImportRow) {
  if (row.status === 'imported') return 'badge badge--success'
  if (row.status === 'ignored') return 'badge badge--neutral'
  if (row.status === 'error') return 'badge badge--danger'
  if (row.duplicate_status !== 'none') return 'badge badge--warning'
  return 'badge badge--neutral'
}

function rowStatusText(row: ExpenseImportRow) {
  if (row.status === 'imported') return '已入账'
  if (row.status === 'ignored') return '已忽略'
  if (row.status === 'skipped') return '已跳过'
  if (row.error_message) return row.error_message
  if (row.duplicate_status === 'existing') return '疑似已存在'
  if (row.duplicate_status === 'in_batch') return '批次内重复'
  return '待确认'
}

function batchStatusText(item: ExpenseImportBatch) {
  if (item.status === 'rolled_back') return '已撤销'
  if (item.status === 'imported') return '已完成'
  if (item.status === 'skipped') return '已处理'
  if (item.status === 'partial') return '部分入账'
  if (item.error_rows > 0) return '需检查'
  return '待确认'
}

function batchStatusClass(item: ExpenseImportBatch) {
  if (item.status === 'rolled_back') return 'status-pill status-pill--neutral'
  if (item.status === 'imported') return 'status-pill status-pill--success'
  if (item.status === 'partial') return 'status-pill status-pill--warning'
  if (item.error_rows > 0) return 'status-pill status-pill--danger'
  return 'status-pill status-pill--neutral'
}

onMounted(loadBootstrap)
</script>

<template>
  <div class="import-page" :class="{ 'import-page--embedded': props.embedded }">
      <div class="page-header">
        <div>
          <h1>账单导入中心</h1>
          <p>第一阶段支持 CSV / XLSX / OFX / QFX 文件导入，解析后先预览确认，再正式入账。</p>
        </div>
      </div>

      <BaseCard class="sync-card">
        <div class="upload-card__header">
          <div class="upload-card__icon"><Landmark :size="26" /></div>
          <div>
            <h2>账户同步</h2>
            <p>银行账户交易会先进待确认账单，确认后才会正式入账；可设置起始日期忽略旧账单。</p>
            <p class="sync-note">Apple Card、微信、支付宝支出请使用账单导入功能。</p>
          </div>
        </div>

        <div class="sync-layout">
          <div class="sync-copy">
            <strong>{{ plaidProvider?.configured ? 'Plaid 账户已配置' : 'Plaid 账户同步未配置' }}</strong>
            <span v-if="plaidProvider?.configured">用 Plaid Link 连接银行账户；同步后仍需在待确认账单里手动确认。</span>
            <span v-else>请先配置 Plaid 凭证，然后连接银行账户。</span>
            <label class="sync-start-field">
              <span>新账户只同步这天之后</span>
              <input v-model="newConnectionSyncStartDate" type="date" />
              <small>留空则由 Plaid 返回的历史交易全部进入待确认。</small>
            </label>
          </div>
          <div class="sync-connection-actions">
            <BaseButton :disabled="isLinkingPlaid || plaidProvider?.configured === false" @click="connectPlaid">
              <LoadingSpinner v-if="isLinkingPlaid" size="sm" />
              <span v-else>{{ plaidConnectLabel }}</span>
            </BaseButton>
          </div>
        </div>

        <div v-if="activeSyncConnections.length" class="sync-connection-list">
          <div v-for="connection in activeSyncConnections" :key="connection.id" class="sync-connection-item">
            <div class="sync-connection-main">
              <div class="sync-connection-title-row">
                <input
                  v-model="connectionNameDrafts[connection.id]"
                  class="sync-name-input"
                  type="text"
                  :disabled="togglingConnectionId === connection.id"
                  @blur="updateConnectionName(connection)"
                  @keydown.enter.prevent="updateConnectionName(connection)"
                />
                <span class="status-pill" :class="connection.status === 'active' ? 'status-pill--success' : 'status-pill--neutral'">
                  {{ connection.status === 'active' ? '启用中' : '已停用' }}
                </span>
              </div>
              <span>{{ syncConnectionSubtitle(connection) }}</span>
              <label class="sync-start-field sync-start-field--inline">
                <span>忽略此日期之前</span>
                <input
                  v-model="connectionStartDateDrafts[connection.id]"
                  type="date"
                  :disabled="togglingConnectionId === connection.id"
                  @change="updateConnectionSyncStartDate(connection)"
                />
                <small v-if="!connectionStartDateDrafts[connection.id]">未限制，会按 Plaid 返回范围同步</small>
              </label>
              <div class="sync-log-row">
                <Activity :size="14" />
                <span :class="syncLogClass(latestSyncLog(connection.id))">{{ syncLogText(latestSyncLog(connection.id)) }}</span>
                <small>{{ syncLogTime(latestSyncLog(connection.id)) }}</small>
                <button class="sync-log-refresh" type="button" :disabled="loadingLogsConnectionId === connection.id" @click="loadSyncLogs(connection.id)">
                  <RefreshCw :size="13" />
                </button>
              </div>
              <div v-if="syncLogs[connection.id]?.length > 1" class="sync-log-history">
                <span v-for="log in syncLogs[connection.id].slice(1, 4)" :key="log.id">
                  {{ syncLogTime(log) }} · {{ syncLogText(log) }}
                </span>
              </div>
              <p v-if="connection.last_error" class="sync-error">最近错误：{{ connection.last_error }}</p>
            </div>
            <div class="sync-connection-actions">
              <button class="ghost-btn" type="button" :disabled="togglingConnectionId === connection.id" @click="toggleConnectionStatus(connection)">
                {{ connection.status === 'active' ? '停用' : '启用' }}
              </button>
              <button class="ghost-btn ghost-btn--danger" type="button" :disabled="deletingConnectionId === connection.id" @click="deleteConnection(connection)">
                删除
              </button>
              <BaseButton :disabled="syncingConnectionId === connection.id || connection.status !== 'active'" @click="syncNow(connection)">
                <LoadingSpinner v-if="syncingConnectionId === connection.id" size="sm" />
                <span v-else>立即同步</span>
              </BaseButton>
            </div>
          </div>
        </div>
      </BaseCard>

      <BaseCard class="upload-card">
        <div class="upload-card__header">
          <div class="upload-card__icon"><Upload :size="26" /></div>
          <div>
            <h2>上传账单文件</h2>
            <p>先解析预览，不会直接写入记账。确认后才会创建正式支出。</p>
          </div>
        </div>

        <div class="import-steps">
          <div class="import-step import-step--active"><strong>1</strong><span>选择来源</span></div>
          <div class="import-step" :class="{ 'import-step--active': selectedFile }"><strong>2</strong><span>上传解析</span></div>
          <div class="import-step" :class="{ 'import-step--active': batch }"><strong>3</strong><span>{{ importProgressText }}</span></div>
        </div>

        <div class="upload-layout">
          <div class="source-panel">
            <div class="field-title">账单来源</div>
            <div class="source-grid">
              <button
                v-for="option in sourceOptions"
                :key="option.value"
                type="button"
                class="source-option"
                :class="{ 'source-option--active': source === option.value }"
                @click="source = option.value"
              >
                {{ option.label }}
              </button>
            </div>
          </div>

          <label class="file-drop" :class="{ 'file-drop--ready': selectedFile }">
            <input type="file" accept=".csv,.xlsx,.ofx,.qfx" @change="onFileChange" />
            <FileSpreadsheet :size="30" />
            <strong>{{ selectedFile?.name || '点击选择账单文件' }}</strong>
            <span>{{ selectedFile ? `${selectedSourceLabel} · ${selectedFileSize}` : '支持 CSV / XLSX / OFX / QFX，最大 10MB' }}</span>
          </label>
        </div>

        <div class="upload-card__footer">
          <div class="source-hints">
            <span>微信/支付宝：支持带说明头的 CSV/XLSX</span>
            <span>银行：支持 Chase/Amex/Citi 常见 CSV 与 OFX/QFX</span>
            <span>导入前可逐条改分类、日期、金额、付款人</span>
          </div>
          <BaseButton class="parse-btn" :disabled="!selectedFile || isUploading" @click="uploadFile">
            <LoadingSpinner v-if="isUploading" size="sm" />
            <span v-else>解析账单</span>
          </BaseButton>
        </div>
      </BaseCard>

      <div class="content-grid">
        <BaseCard class="history-card">
          <div class="section-title">
            <h2>最近导入</h2>
            <button class="icon-btn" @click="loadBatches"><RefreshCw :size="16" /></button>
          </div>
          <LoadingSpinner v-if="isLoading" />
          <div v-else-if="batches.length === 0" class="muted">暂无导入批次</div>
          <div
            v-for="item in batches"
            v-else
            :key="item.id"
            class="batch-item"
            :class="{ 'batch-item--active': batch?.id === item.id }"
          >
            <button class="batch-item__select" type="button" @click="loadBatch(item.id)">
              <div class="batch-item__icon"><FileSpreadsheet :size="18" /></div>
              <span class="batch-item__main">
                <strong>{{ item.filename || `批次 #${item.id}` }}</strong>
                <small>{{ item.valid_rows }} 待入账 · {{ item.duplicate_rows }} 重复 · {{ item.error_rows }} 待处理</small>
              </span>
              <span :class="batchStatusClass(item)">{{ batchStatusText(item) }}</span>
            </button>
            <button
              v-if="item.imported_rows > 0 || item.status === 'imported' || item.status === 'partial'"
              class="batch-item__delete batch-item__delete--rollback"
              type="button"
              :disabled="isRollingBackBatchId === item.id"
              title="撤销这批导入创建的支出"
              @click="rollbackBatch(item)"
            >
              <LoadingSpinner v-if="isRollingBackBatchId === item.id" size="sm" />
              <span v-else>撤</span>
            </button>
            <button
              v-else
              class="batch-item__delete"
              type="button"
              :disabled="isDeletingBatchId === item.id"
              title="删除这批导入/同步记录"
              @click="deleteBatch(item)"
            >
              <LoadingSpinner v-if="isDeletingBatchId === item.id" size="sm" />
              <Trash2 v-else :size="15" />
            </button>
          </div>
        </BaseCard>

        <div v-if="batch && isReviewWindowOpen" class="review-backdrop" @click.self="closeReviewWindow">
        <BaseCard class="review-card review-window">
          <div v-if="!batch" class="empty-wrap">
            <EmptyState title="还没有待确认账单" description="上传文件后，我会把识别出的交易列在这里，确认后才会写入记账。" />
          </div>
          <template v-else>
            <div class="section-title review-title">
              <div>
                <h2>{{ batch.filename || `导入批次 #${batch.id}` }}</h2>
                <p>{{ batch.total_rows }} 行 · {{ batch.valid_rows }} 可识别 · {{ batch.duplicate_rows }} 疑似重复 · {{ batch.error_rows }} 错误</p>
              </div>
              <div class="review-actions">
                <button class="ghost-btn" @click="selectHighConfidenceRows">勾选高置信</button>
                <button class="ghost-btn" @click="selectAllSafeRows">全部入账</button>
                <button class="ghost-btn" @click="clearSelection">清空选择</button>
                <BaseButton :disabled="selectedCount === 0 || isConfirming" @click="confirmImport">
                  <LoadingSpinner v-if="isConfirming" size="sm" />
                  <span v-else>确认入账 {{ selectedCount }} 条</span>
                </BaseButton>
                <button class="icon-btn review-close" type="button" title="关闭详情窗口" @click="closeReviewWindow"><X :size="18" /></button>
              </div>
            </div>

            <div v-if="smartReview" class="smart-review-card">
              <div class="smart-review-main">
                <span class="smart-review-eyebrow">AI 智能审核</span>
                <strong>{{ smartReview.summary }}</strong>
                <p>只会一键确认无重复、无错误、分类完整且置信度 ≥ 85% 的记录；确认后会继续沉淀商户规则。</p>
              </div>
              <div class="smart-review-actions">
                <BaseButton :disabled="smartReview.auto_confirmable_count === 0 || isConfirming" @click="confirmSmartHighConfidence">
                  <LoadingSpinner v-if="isConfirming" size="sm" />
                  <span v-else>一键确认高置信度</span>
                </BaseButton>
                <button class="ghost-btn" type="button" :disabled="isLoadingSmartReview" @click="loadSmartReview(batch.id)">
                  刷新分析
                </button>
              </div>
              <div v-if="smartReview.merchant_groups.length" class="merchant-rule-preview">
                <span v-for="group in smartReview.merchant_groups.slice(0, 4)" :key="group.merchant" class="merchant-rule-chip">
                  {{ group.merchant }} · {{ group.count }} 笔 · {{ categoryLabel(group.category_id) }} · {{ userLabel(group.user_id) }}
                </span>
              </div>
            </div>

            <div class="summary-grid">
              <button class="summary-card summary-card--ready" :class="{ active: rowFilter === 'ready' }" @click="rowFilter = 'ready'">
                <CheckCircle2 :size="18" /><span>高置信度</span><strong>{{ highConfidenceRows.length }}</strong>
              </button>
              <button class="summary-card summary-card--warning" :class="{ active: rowFilter === 'duplicates' }" @click="rowFilter = 'duplicates'">
                <AlertTriangle :size="18" /><span>疑似重复</span><strong>{{ duplicateRows.length }}</strong>
              </button>
              <button class="summary-card summary-card--danger" :class="{ active: rowFilter === 'errors' }" @click="rowFilter = 'errors'">
                <AlertTriangle :size="18" /><span>需处理</span><strong>{{ errorRows.length }}</strong>
              </button>
              <button class="summary-card" :class="{ active: rowFilter === 'all' }" @click="rowFilter = 'all'">
                <span>已选金额</span><strong>{{ selectedTotal.toFixed(2) }}</strong>
              </button>
            </div>

            <div class="filter-tabs">
              <button :class="{ active: rowFilter === 'all' }" @click="rowFilter = 'all'">全部 {{ rows.length }}</button>
              <button :class="{ active: rowFilter === 'ready' }" @click="rowFilter = 'ready'">可入账 {{ importableRows.length }}</button>
              <button :class="{ active: rowFilter === 'duplicates' }" @click="rowFilter = 'duplicates'">重复 {{ duplicateRows.length }}</button>
              <button :class="{ active: rowFilter === 'errors' }" @click="rowFilter = 'errors'">错误 {{ errorRows.length }}</button>
              <button :class="{ active: rowFilter === 'imported' }" @click="rowFilter = 'imported'">已入账 {{ importedRows.length }}</button>
              <button :class="{ active: rowFilter === 'ignored' }" @click="rowFilter = 'ignored'">已忽略 {{ ignoredRows.length }}</button>
            </div>

            <div class="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>入账</th>
                    <th>状态</th>
                    <th>日期</th>
                    <th>金额</th>
                    <th>说明</th>
                    <th>分类建议</th>
                    <th>分类</th>
                    <th>付款人</th>
                    <th>均摊人</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in filteredRows" :key="row.id" :class="{ 'row--muted': row.status !== 'pending' || !!row.error_message }">
                    <td data-label="入账">
                      <input
                        type="checkbox"
                        :checked="selectedRowIds.has(row.id)"
                        :disabled="row.status !== 'pending' || !!row.error_message || (row.duplicate_status !== 'none' && !ensureDraft(row).import_duplicate)"
                        @change="toggleRow(row, ($event.target as HTMLInputElement).checked)"
                      />
                    </td>
                    <td data-label="状态">
                      <span :class="rowBadgeClass(row)">{{ rowStatusText(row) }}</span>
                      <label v-if="row.duplicate_status !== 'none' && row.status === 'pending'" class="force-duplicate">
                        <input
                          type="checkbox"
                          :checked="Boolean(ensureDraft(row).import_duplicate)"
                          @change="toggleForceDuplicate(row, ($event.target as HTMLInputElement).checked)"
                        />
                        <span>强制入账</span>
                      </label>
                      <button v-if="row.status !== 'imported' && row.status !== 'ignored'" class="row-action-btn" type="button" @click="ignoreRow(row)">忽略</button>
                    </td>
                    <td data-label="日期"><input v-model="ensureDraft(row).expense_date" type="date" :disabled="row.status !== 'pending'" /></td>
                    <td data-label="金额" class="amount-cell">
                      <input v-model.number="ensureDraft(row).amount" type="number" min="0" step="0.01" :disabled="row.status !== 'pending'" />
                      <small>{{ row.currency_code }}</small>
                    </td>
                    <td data-label="说明">
                      <input v-model="ensureDraft(row).description" type="text" :disabled="row.status !== 'pending'" />
                      <details class="raw-preview">
                        <summary>原始行</summary>
                        <p>{{ rawPreview(row) }}</p>
                      </details>
                    </td>
                    <td data-label="分类建议"><span class="suggestion-pill">{{ suggestionText(row) }}</span></td>
                    <td data-label="分类">
                      <select v-model.number="ensureDraft(row).category_id" :disabled="row.status !== 'pending'">
                        <option v-for="category in flatCategories" :key="category.id" :value="category.id">
                          {{ category.name }}
                        </option>
                      </select>
                    </td>
                    <td data-label="付款人">
                      <select v-model.number="ensureDraft(row).user_id" :disabled="row.status !== 'pending'">
                        <option :value="userStore.user?.id">当前用户</option>
                        <option v-for="member in members" :key="member.user_id" :value="member.user_id">
                          {{ member.username || member.user?.username || `成员 ${member.user_id}` }}
                        </option>
                      </select>
                    </td>
                    <td data-label="均摊人">
                      <details class="split-picker" :class="{ 'split-picker--disabled': row.status !== 'pending' }">
                        <summary>{{ splitUsersLabel(row) }}</summary>
                        <div class="split-picker__menu">
                          <label class="split-picker__option">
                            <input type="checkbox" :value="userStore.user?.id" v-model="ensureDraft(row).split_user_ids" :disabled="row.status !== 'pending' || !userStore.user?.id" />
                            <span>当前用户</span>
                          </label>
                          <label v-for="member in members" :key="member.user_id" class="split-picker__option">
                            <input type="checkbox" :value="member.user_id" v-model="ensureDraft(row).split_user_ids" :disabled="row.status !== 'pending'" />
                            <span>{{ member.username || member.user?.username || `成员 ${member.user_id}` }}</span>
                          </label>
                        </div>
                      </details>
                    </td>
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="review-note">
              <AlertTriangle :size="16" />
              疑似重复项默认禁止直接入账；“全部入账”只会勾选无错误、无重复、未忽略的安全项。确认入账后，系统会把商户与分类沉淀为家庭规则。
            </div>
          </template>
        </BaseCard>
        </div>
      </div>
  </div>
</template>

<style scoped lang="scss">
.import-page { padding: 24px; max-width: 1440px; margin: 0 auto; }
.import-page--embedded { padding: 0; max-width: none; }
.import-page--embedded .page-header { display: none; }
.page-header { display: flex; justify-content: space-between; gap: 16px; margin-bottom: 20px; }
.page-header h1 { margin: 8px 0; font-size: 28px; letter-spacing: -0.02em; }
.page-header p, .muted { color: var(--color-text-secondary); }
.back-btn, .ghost-btn, .icon-btn { border: none; background: transparent; color: var(--color-primary); cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
.ghost-btn { padding: 8px 10px; border-radius: 999px; background: rgba(148, 163, 184, 0.10); }
.ghost-btn--danger { color: #dc2626; background: rgba(239, 68, 68, 0.10); }
.icon-btn { width: 34px; height: 34px; justify-content: center; border-radius: 999px; background: rgba(148, 163, 184, 0.10); }
.upload-card { margin-bottom: 20px; overflow: hidden; }
.sync-card { margin-bottom: 20px; overflow: hidden; border: 1px solid rgba(99, 102, 241, 0.16); }
.sync-layout { display: flex; justify-content: space-between; gap: 16px; align-items: center; padding: 14px; border-radius: 18px; background: rgba(99, 102, 241, 0.08); }
.sync-copy { display: flex; flex-direction: column; gap: 6px; }
.sync-copy span, .sync-connection-item span { color: var(--color-text-secondary); font-size: 13px; }
.sync-note { margin-top: 4px; color: var(--color-text-secondary); font-size: 13px; }
.sync-start-field { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 6px; color: var(--color-text-secondary); font-size: 12px; }
.sync-start-field input { border: 1px solid var(--color-border); border-radius: 10px; padding: 7px 9px; background: var(--color-bg-primary); color: var(--color-text-primary); }
.sync-start-field small { color: var(--color-text-muted, var(--color-text-secondary)); }
.sync-start-field--inline { margin-top: 4px; }
.sync-connection-list { display: grid; gap: 10px; margin-top: 12px; }
.sync-connection-item { display: flex; justify-content: space-between; gap: 12px; align-items: center; padding: 12px 14px; border-radius: 16px; border: 1px solid var(--color-border); background: var(--color-bg-primary); }
.sync-connection-item > div { display: flex; flex-direction: column; gap: 4px; min-width: 0; }
.sync-connection-actions { display: flex !important; flex-direction: row !important; gap: 8px !important; align-items: center; flex-wrap: wrap; justify-content: flex-end; }

.sync-connection-main { flex: 1; min-width: 0; }
.sync-connection-title-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.sync-name-input { min-width: min(360px, 100%); border: 1px solid transparent; border-radius: 10px; padding: 6px 8px; background: rgba(148, 163, 184, 0.08); color: var(--color-text-primary); font-weight: 700; font-size: 15px; }
.sync-name-input:focus { outline: none; border-color: var(--color-primary); background: var(--color-bg-primary); box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.12); }
.sync-log-row { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; margin-top: 7px; font-size: 12px; color: var(--color-text-secondary); }
.sync-log-pill { display: inline-flex; padding: 3px 8px; border-radius: 999px; background: rgba(148, 163, 184, 0.14); color: var(--color-text-secondary); }
.sync-log-pill--success { background: rgba(34, 197, 94, 0.13); color: #16a34a; }
.sync-log-pill--danger { background: rgba(239, 68, 68, 0.13); color: #dc2626; }
.sync-log-pill--neutral { background: rgba(99, 102, 241, 0.10); color: var(--color-primary); }
.sync-log-refresh { border: none; background: transparent; color: var(--color-primary); cursor: pointer; display: inline-flex; align-items: center; padding: 2px; }
.sync-log-refresh:disabled { opacity: 0.45; cursor: not-allowed; }
.sync-log-history { display: grid; gap: 3px; margin-top: 6px; color: var(--color-text-secondary); font-size: 12px; }
.sync-error { margin: 6px 0 0; color: #dc2626; font-size: 12px; }
.upload-card__header { display: flex; gap: 14px; align-items: flex-start; margin-bottom: 18px; }
.upload-card__icon { width: 52px; height: 52px; display: grid; place-items: center; border-radius: 18px; background: linear-gradient(135deg, rgba(255, 181, 186, 0.28), rgba(99, 102, 241, 0.12)); color: var(--color-primary); box-shadow: 0 10px 28px rgba(255, 181, 186, 0.18); }
.upload-card h2, .section-title h2 { margin: 0 0 6px; }
.upload-card p { margin: 0; color: var(--color-text-secondary); }
.import-steps { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; margin-bottom: 18px; }
.import-step { display: flex; align-items: center; gap: 9px; padding: 10px 12px; border-radius: 14px; background: rgba(148, 163, 184, 0.10); color: var(--color-text-secondary); font-size: 13px; }
.import-step strong { width: 24px; height: 24px; border-radius: 999px; display: grid; place-items: center; background: rgba(148, 163, 184, 0.20); color: inherit; }
.import-step--active { background: rgba(255, 181, 186, 0.16); color: var(--color-primary); }
.import-step--active strong { background: var(--color-primary); color: white; }
.upload-layout { display: grid; grid-template-columns: minmax(260px, 0.9fr) minmax(320px, 1.1fr); gap: 16px; align-items: stretch; }
.field-title { margin-bottom: 10px; color: var(--color-text-secondary); font-size: 13px; }
.source-panel { padding: 14px; border: 1px solid var(--color-border); border-radius: 18px; background: rgba(148, 163, 184, 0.06); }
.source-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.source-option { border: 1px solid var(--color-border); border-radius: 12px; padding: 9px 10px; background: var(--color-bg-primary); color: var(--color-text-secondary); cursor: pointer; text-align: center; transition: 0.18s ease; }
.source-option:hover { border-color: var(--color-primary); color: var(--color-primary); }
.source-option--active { border-color: var(--color-primary); background: rgba(255, 181, 186, 0.14); color: var(--color-primary); box-shadow: 0 0 0 2px rgba(255, 181, 186, 0.13); }
.file-drop { min-height: 178px; border: 1.5px dashed rgba(148, 163, 184, 0.55); border-radius: 20px; display: flex; flex-direction: column; justify-content: center; align-items: center; gap: 8px; padding: 20px; color: var(--color-text-secondary); background: linear-gradient(135deg, rgba(148, 163, 184, 0.07), rgba(255, 181, 186, 0.08)); cursor: pointer; text-align: center; transition: 0.18s ease; }
.file-drop:hover, .file-drop--ready { border-color: var(--color-primary); background: rgba(255, 181, 186, 0.13); color: var(--color-primary); }
.file-drop input { display: none; }
.file-drop strong { color: var(--color-text-primary); max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.file-drop span { font-size: 13px; }
.upload-card__footer { display: flex; justify-content: space-between; align-items: center; gap: 16px; margin-top: 16px; }
.source-hints { display: flex; flex-wrap: wrap; gap: 8px; }
.source-hints span { padding: 5px 9px; border-radius: 999px; background: rgba(148, 163, 184, 0.14); color: var(--color-text-secondary); font-size: 12px; }
.parse-btn { min-width: 128px; }
.content-grid { display: grid; grid-template-columns: minmax(0, 1fr); gap: 20px; align-items: start; }
.history-card { max-width: 760px; margin: 0 auto; width: 100%; }
.section-title { display: flex; justify-content: space-between; gap: 12px; align-items: center; margin-bottom: 14px; }
.section-title p { margin: 4px 0 0; color: var(--color-text-secondary); }
.batch-item { width: 100%; border: 1px solid var(--color-border); background: var(--color-bg-primary); border-radius: 16px; padding: 8px; display: flex; gap: 8px; align-items: center; text-align: left; margin-bottom: 10px; color: var(--color-text-primary); transition: 0.18s ease; }
.batch-item:hover { transform: translateY(-1px); border-color: rgba(255, 181, 186, 0.65); }
.batch-item__select { flex: 1; min-width: 0; border: none; background: transparent; padding: 4px; display: flex; gap: 10px; align-items: center; text-align: left; cursor: pointer; color: var(--color-text-primary); }
.batch-item--active { border-color: var(--color-primary); background: rgba(255, 181, 186, 0.12); box-shadow: 0 0 0 2px rgba(255, 181, 186, 0.10); }
.batch-item__icon { width: 36px; height: 36px; border-radius: 12px; display: grid; place-items: center; flex-shrink: 0; background: rgba(148, 163, 184, 0.12); color: var(--color-primary); }
.batch-item__main { min-width: 0; flex: 1; }
.batch-item__delete { width: 32px; height: 32px; border: none; border-radius: 999px; display: inline-flex; align-items: center; justify-content: center; flex-shrink: 0; cursor: pointer; color: #dc2626; background: rgba(239, 68, 68, 0.10); transition: 0.18s ease; }
.batch-item__delete:hover:not(:disabled) { background: rgba(239, 68, 68, 0.18); transform: translateY(-1px); }
.batch-item__delete--rollback { color: #d97706; background: rgba(245, 158, 11, 0.12); font-size: 12px; font-weight: 700; }
.batch-item__delete--rollback:hover:not(:disabled) { background: rgba(245, 158, 11, 0.20); }
.batch-item__delete:disabled { cursor: not-allowed; opacity: 0.42; }
.batch-item strong { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.batch-item small { display: block; margin-top: 4px; color: var(--color-text-secondary); }
.status-pill { white-space: nowrap; padding: 4px 8px; border-radius: 999px; font-size: 12px; }
.status-pill--success { background: rgba(34, 197, 94, 0.14); color: #16a34a; }
.status-pill--warning { background: rgba(245, 158, 11, 0.16); color: #d97706; }
.status-pill--danger { background: rgba(239, 68, 68, 0.14); color: #dc2626; }
.status-pill--neutral { background: rgba(148, 163, 184, 0.18); color: var(--color-text-secondary); }
.review-backdrop { position: fixed; inset: 0; z-index: 80; padding: 28px; display: flex; align-items: center; justify-content: center; background: rgba(15, 23, 42, 0.42); backdrop-filter: blur(7px); }
.review-card { min-height: 420px; }
.review-window { width: min(1280px, calc(100vw - 56px)); max-height: calc(100vh - 56px); overflow: auto; box-shadow: 0 24px 80px rgba(15, 23, 42, 0.28); border: 1px solid rgba(255, 255, 255, 0.22); }
.review-close { color: var(--color-text-secondary); background: rgba(148, 163, 184, 0.14); }
.empty-wrap { padding: 48px 0; }
.review-title { align-items: flex-start; padding-bottom: 12px; border-bottom: 1px solid var(--color-border); }
.review-actions { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; justify-content: flex-end; }
.smart-review-card { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 14px; align-items: center; margin: 14px 0 12px; padding: 14px; border-radius: 18px; border: 1px solid rgba(99, 102, 241, 0.18); background: linear-gradient(135deg, rgba(99, 102, 241, 0.08), rgba(255, 181, 186, 0.10)); }
.smart-review-main { display: grid; gap: 4px; }
.smart-review-eyebrow { color: var(--color-primary); font-size: 12px; font-weight: 700; letter-spacing: 0.04em; }
.smart-review-main p { margin: 0; color: var(--color-text-secondary); font-size: 13px; }
.smart-review-actions { display: flex; gap: 8px; align-items: center; justify-content: flex-end; flex-wrap: wrap; }
.merchant-rule-preview { grid-column: 1 / -1; display: flex; flex-wrap: wrap; gap: 8px; }
.merchant-rule-chip { display: inline-flex; padding: 6px 9px; border-radius: 999px; background: var(--color-bg-primary); color: var(--color-text-secondary); border: 1px solid var(--color-border); font-size: 12px; }
.summary-grid { display: grid; grid-template-columns: repeat(4, minmax(120px, 1fr)); gap: 10px; margin: 14px 0 12px; }
.summary-card { border: 1px solid var(--color-border); border-radius: 16px; padding: 12px; display: flex; align-items: center; gap: 8px; color: var(--color-text-secondary); background: var(--color-bg-primary); cursor: pointer; text-align: left; transition: 0.18s ease; }
.summary-card:hover, .summary-card.active { transform: translateY(-1px); border-color: var(--color-primary); box-shadow: 0 0 0 2px rgba(255, 181, 186, 0.12); }
.summary-card strong { margin-left: auto; color: var(--color-text-primary); font-size: 18px; }
.summary-card--ready { background: rgba(34, 197, 94, 0.08); }
.summary-card--warning { background: rgba(245, 158, 11, 0.10); }
.summary-card--danger { background: rgba(239, 68, 68, 0.08); }
.filter-tabs { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 12px; }
.filter-tabs button { border: 1px solid var(--color-border); border-radius: 999px; background: var(--color-bg-primary); color: var(--color-text-secondary); padding: 7px 11px; cursor: pointer; }
.filter-tabs button.active { border-color: var(--color-primary); color: var(--color-primary); background: rgba(255, 181, 186, 0.12); }
.table-wrap { overflow: auto; border: 1px solid var(--color-border); border-radius: 18px; background: var(--color-bg-primary); }
table { width: 100%; border-collapse: collapse; min-width: 1240px; }
th, td { padding: 10px 12px; border-bottom: 1px solid var(--color-border); vertical-align: middle; }
td { height: 58px; }
th { text-align: left; font-size: 12px; color: var(--color-text-secondary); background: rgba(148, 163, 184, 0.08); position: sticky; top: 0; z-index: 1; }
select, input[type='text'], input[type='date'], input[type='number'] { border: 1px solid var(--color-border); border-radius: 10px; padding: 8px 10px; background: var(--color-bg-primary); color: var(--color-text-primary); min-width: 120px; }
td input[type='text'] { min-width: 220px; width: 100%; }
.raw-preview { margin-top: 4px; font-size: 12px; color: var(--color-text-secondary); max-width: 360px; }
.raw-preview summary { cursor: pointer; }
.raw-preview p { margin: 4px 0 0; white-space: normal; line-height: 1.5; }
.amount-cell { display: table-cell; white-space: nowrap; }
.amount-cell input { vertical-align: middle; }
.amount-cell input { width: 112px; }
.amount-cell small { color: var(--color-text-secondary); }
.badge { display: inline-flex; align-items: center; white-space: nowrap; padding: 4px 8px; border-radius: 999px; font-size: 12px; }
.badge--success { background: rgba(34, 197, 94, 0.14); color: #16a34a; }
.badge--danger { background: rgba(239, 68, 68, 0.14); color: #dc2626; }
.badge--warning { background: rgba(245, 158, 11, 0.16); color: #d97706; }
.badge--neutral { background: rgba(148, 163, 184, 0.18); color: var(--color-text-secondary); }
.suggestion-pill { display: inline-flex; padding: 4px 8px; border-radius: 999px; background: rgba(99, 102, 241, 0.10); color: var(--color-primary); font-size: 12px; white-space: nowrap; }
.force-duplicate { margin-top: 6px; display: flex; align-items: center; gap: 5px; font-size: 12px; color: #d97706; white-space: nowrap; }
.row--muted { opacity: 0.68; }
.split-picker { position: relative; min-width: 150px; }
.split-picker summary { list-style: none; cursor: pointer; border: 1px solid var(--color-border); border-radius: 10px; padding: 8px 10px; background: var(--color-bg-primary); color: var(--color-text-primary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.split-picker summary::-webkit-details-marker { display: none; }
.split-picker__menu { position: absolute; right: 0; top: calc(100% + 6px); z-index: 8; min-width: 180px; padding: 8px; border: 1px solid var(--color-border); border-radius: 14px; background: var(--color-bg-primary); box-shadow: 0 14px 34px rgba(15, 23, 42, 0.16); display: grid; gap: 6px; }
.split-picker__option { display: flex; align-items: center; gap: 8px; padding: 6px 8px; border-radius: 10px; cursor: pointer; color: var(--color-text-primary); }
.split-picker__option:hover { background: rgba(148, 163, 184, 0.10); }
.split-picker--disabled summary { opacity: 0.6; cursor: not-allowed; }
.review-note { margin-top: 12px; display: flex; align-items: center; gap: 6px; color: var(--color-text-secondary); font-size: 13px; }
@media (max-width: 960px) {
  .import-page { padding: 16px; }
  .page-header h1 { font-size: 24px; }
  .upload-card__header, .upload-card__footer, .review-title { flex-direction: column; align-items: stretch; }
  .import-steps, .upload-layout, .content-grid { grid-template-columns: 1fr; }
  .review-backdrop { padding: 12px; align-items: stretch; }
  .review-window { width: 100%; max-height: calc(100vh - 24px); }
  .content-grid { gap: 14px; }
  .source-grid, .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .history-card { order: 2; }
  .review-card { order: 1; }
  .review-actions { justify-content: stretch; }
  .review-actions > * { flex: 1; justify-content: center; }
  .smart-review-card { grid-template-columns: 1fr; }
  .smart-review-actions { justify-content: stretch; }
  .smart-review-actions > * { flex: 1; justify-content: center; }
  .table-wrap { border: none; background: transparent; overflow: visible; }
  table { min-width: 0; border-collapse: separate; border-spacing: 0 10px; }
  thead { display: none; }
  tbody, tr, td { display: block; width: 100%; }
  tr { border: 1px solid var(--color-border); border-radius: 18px; padding: 10px; background: var(--color-bg-primary); box-shadow: 0 8px 24px rgba(15, 23, 42, 0.04); }
  td { border: none; padding: 8px 0; display: grid; grid-template-columns: 72px minmax(0, 1fr); gap: 8px; align-items: center; }
  td::before { content: attr(data-label); color: var(--color-text-secondary); font-size: 12px; }
  td input[type='text'], td select, td input[type='date'], td input[type='number'] { width: 100%; min-width: 0; }
  .amount-cell { display: grid; grid-template-columns: 72px minmax(0, 1fr) auto; }
  .amount-cell::before { grid-column: 1; }
  .amount-cell input { width: 100%; grid-column: 2; }
  .amount-cell small { grid-column: 3; }
}
@media (max-width: 560px) {
  .source-grid, .summary-grid { grid-template-columns: 1fr; }
  .import-step span { font-size: 12px; }
  .batch-item { align-items: flex-start; }
  .status-pill { align-self: flex-start; }
}
</style>
