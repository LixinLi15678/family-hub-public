<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Upload, FileSpreadsheet, CheckCircle2, AlertTriangle, ArrowLeft, RefreshCw } from 'lucide-vue-next'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
import BaseCard from '@/components/common/BaseCard.vue'
import BaseButton from '@/components/common/BaseButton.vue'
import LoadingSpinner from '@/components/common/LoadingSpinner.vue'
import EmptyState from '@/components/common/EmptyState.vue'
import { expenseApi, expenseImportApi, currencyApi } from '@/utils/api'
import { useUserStore } from '@/stores/user'
import { useUIStore } from '@/stores/ui'
import type { Currency, ExpenseCategory, ExpenseImportBatch, ExpenseImportConfirmItem, ExpenseImportRow, FamilyMember } from '@/types'

const router = useRouter()
const userStore = useUserStore()
const uiStore = useUIStore()

const selectedFile = ref<File | null>(null)
const source = ref('auto')
const isUploading = ref(false)
const isConfirming = ref(false)
const isLoading = ref(false)
const batch = ref<ExpenseImportBatch | null>(null)
const batches = ref<ExpenseImportBatch[]>([])
const categories = ref<ExpenseCategory[]>([])
const currencies = ref<Currency[]>([])
const selectedRowIds = ref<Set<number>>(new Set())
const rowDrafts = ref<Record<number, ExpenseImportConfirmItem>>({})
const rowFilter = ref<'all' | 'ready' | 'duplicates' | 'errors' | 'imported'>('all')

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
const duplicateRows = computed(() => rows.value.filter(row => row.duplicate_status !== 'none'))
const errorRows = computed(() => rows.value.filter(row => row.error_message || row.status === 'error'))
const importedRows = computed(() => rows.value.filter(row => row.status === 'imported'))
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
  return rows.value
})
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
      import_duplicate: false,
    }
  }
  return rowDrafts.value[row.id]
}

function resetSelectionForBatch(nextBatch: ExpenseImportBatch) {
  rowDrafts.value = {}
  selectedRowIds.value = new Set(
    (nextBatch.rows || [])
      .filter(row => row.status === 'pending' && row.duplicate_status === 'none' && !row.error_message)
      .map(row => row.id)
  )
  ;(nextBatch.rows || []).forEach(ensureDraft)
}

async function loadBootstrap() {
  isLoading.value = true
  try {
    const [categoryResp, currencyResp, batchResp] = await Promise.all([
      expenseApi.getCategories(),
      currencyApi.getCurrencies(),
      expenseImportApi.listBatches(10),
      userStore.fetchFamilyMembers().catch(() => undefined),
    ])
    categories.value = responseData<ExpenseCategory[]>(categoryResp)
    currencies.value = responseData<Currency[]>(currencyResp)
    batches.value = responseData<ExpenseImportBatch[]>(batchResp)
  } finally {
    isLoading.value = false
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
    resetSelectionForBatch(nextBatch)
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
  resetSelectionForBatch(nextBatch)
}

async function loadBatches() {
  const response = await expenseImportApi.listBatches(10)
  batches.value = responseData<ExpenseImportBatch[]>(response)
}

function toggleRow(row: ExpenseImportRow, checked: boolean) {
  const next = new Set(selectedRowIds.value)
  if (row.duplicate_status !== 'none' || row.error_message || row.status !== 'pending') return
  if (checked) next.add(row.id)
  else next.delete(row.id)
  selectedRowIds.value = next
  ensureDraft(row)
}

function selectAllSafeRows() {
  selectedRowIds.value = new Set(importableRows.value.map(row => row.id))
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

async function confirmImport() {
  if (!batch.value || selectedRowIds.value.size === 0) {
    uiStore.showError('请选择要入账的记录')
    return
  }
  const items = rows.value
    .filter(row => selectedRowIds.value.has(row.id))
    .map(row => ensureDraft(row))
    .filter(item => item.category_id && item.amount && item.expense_date)

  if (items.length === 0) {
    uiStore.showError('选中的记录缺少分类、金额或日期')
    return
  }

  isConfirming.value = true
  try {
    const response = await expenseImportApi.confirmBatch(batch.value.id, items)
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

function rowBadgeClass(row: ExpenseImportRow) {
  if (row.status === 'imported') return 'badge badge--success'
  if (row.status === 'error') return 'badge badge--danger'
  if (row.duplicate_status !== 'none') return 'badge badge--warning'
  return 'badge badge--neutral'
}

function rowStatusText(row: ExpenseImportRow) {
  if (row.status === 'imported') return '已入账'
  if (row.status === 'skipped') return '已跳过'
  if (row.error_message) return row.error_message
  if (row.duplicate_status === 'existing') return '疑似已存在'
  if (row.duplicate_status === 'in_batch') return '批次内重复'
  return '待确认'
}

function batchStatusText(item: ExpenseImportBatch) {
  if (item.status === 'imported') return '已完成'
  if (item.status === 'partial') return '部分入账'
  if (item.error_rows > 0) return '需检查'
  return '待确认'
}

function batchStatusClass(item: ExpenseImportBatch) {
  if (item.status === 'imported') return 'status-pill status-pill--success'
  if (item.status === 'partial') return 'status-pill status-pill--warning'
  if (item.error_rows > 0) return 'status-pill status-pill--danger'
  return 'status-pill status-pill--neutral'
}

onMounted(loadBootstrap)
</script>

<template>
  <DefaultLayout>
    <div class="import-page">
      <div class="page-header">
        <div>
          <button class="back-btn" @click="router.push('/expenses')">
            <ArrowLeft :size="18" /> 返回记账
          </button>
          <h1>账单导入中心</h1>
          <p>第一阶段支持 CSV / XLSX / OFX / QFX 文件导入，解析后先预览确认，再正式入账。</p>
        </div>
      </div>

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
          <button
            v-for="item in batches"
            v-else
            :key="item.id"
            class="batch-item"
            :class="{ 'batch-item--active': batch?.id === item.id }"
            @click="loadBatch(item.id)"
          >
            <div class="batch-item__icon"><FileSpreadsheet :size="18" /></div>
            <span class="batch-item__main">
              <strong>{{ item.filename || `批次 #${item.id}` }}</strong>
              <small>{{ item.valid_rows }} 可导入 · {{ item.duplicate_rows }} 重复 · {{ item.error_rows }} 错误</small>
            </span>
            <span :class="batchStatusClass(item)">{{ batchStatusText(item) }}</span>
          </button>
        </BaseCard>

        <BaseCard class="review-card">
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
                <button class="ghost-btn" @click="selectAllSafeRows">选择安全项</button>
                <button class="ghost-btn" @click="clearSelection">清空选择</button>
                <BaseButton :disabled="selectedCount === 0 || isConfirming" @click="confirmImport">
                  <LoadingSpinner v-if="isConfirming" size="sm" />
                  <span v-else>确认入账 {{ selectedCount }} 条</span>
                </BaseButton>
              </div>
            </div>

            <div class="summary-grid">
              <button class="summary-card summary-card--ready" :class="{ active: rowFilter === 'ready' }" @click="rowFilter = 'ready'">
                <CheckCircle2 :size="18" /><span>可入账</span><strong>{{ importableRows.length }}</strong>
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
                    <th>分类</th>
                    <th>付款人</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="row in filteredRows" :key="row.id" :class="{ 'row--muted': row.status !== 'pending' || !!row.error_message }">
                    <td data-label="入账">
                      <input
                        type="checkbox"
                        :checked="selectedRowIds.has(row.id)"
                        :disabled="row.status !== 'pending' || !!row.error_message || row.duplicate_status !== 'none'"
                        @change="toggleRow(row, ($event.target as HTMLInputElement).checked)"
                      />
                    </td>
                    <td data-label="状态"><span :class="rowBadgeClass(row)">{{ rowStatusText(row) }}</span></td>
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
                  </tr>
                </tbody>
              </table>
            </div>

            <div class="review-note">
              <AlertTriangle :size="16" />
              疑似重复项本阶段先不允许直接入账，避免误重复；如确实需要，可手动新增支出或等后续细化重复导入策略。
            </div>
          </template>
        </BaseCard>
      </div>
    </div>
  </DefaultLayout>
</template>

<style scoped lang="scss">
.import-page { padding: 24px; max-width: 1440px; margin: 0 auto; }
.page-header { display: flex; justify-content: space-between; gap: 16px; margin-bottom: 20px; }
.page-header h1 { margin: 8px 0; font-size: 28px; letter-spacing: -0.02em; }
.page-header p, .muted { color: var(--color-text-secondary); }
.back-btn, .ghost-btn, .icon-btn { border: none; background: transparent; color: var(--color-primary); cursor: pointer; display: inline-flex; align-items: center; gap: 6px; }
.ghost-btn { padding: 8px 10px; border-radius: 999px; background: rgba(148, 163, 184, 0.10); }
.icon-btn { width: 34px; height: 34px; justify-content: center; border-radius: 999px; background: rgba(148, 163, 184, 0.10); }
.upload-card { margin-bottom: 20px; overflow: hidden; }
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
.content-grid { display: grid; grid-template-columns: 320px minmax(0, 1fr); gap: 20px; align-items: start; }
.section-title { display: flex; justify-content: space-between; gap: 12px; align-items: center; margin-bottom: 14px; }
.section-title p { margin: 4px 0 0; color: var(--color-text-secondary); }
.batch-item { width: 100%; border: 1px solid var(--color-border); background: var(--color-bg-primary); border-radius: 16px; padding: 12px; display: flex; gap: 10px; align-items: center; text-align: left; margin-bottom: 10px; cursor: pointer; color: var(--color-text-primary); transition: 0.18s ease; }
.batch-item:hover { transform: translateY(-1px); border-color: rgba(255, 181, 186, 0.65); }
.batch-item--active { border-color: var(--color-primary); background: rgba(255, 181, 186, 0.12); box-shadow: 0 0 0 2px rgba(255, 181, 186, 0.10); }
.batch-item__icon { width: 36px; height: 36px; border-radius: 12px; display: grid; place-items: center; flex-shrink: 0; background: rgba(148, 163, 184, 0.12); color: var(--color-primary); }
.batch-item__main { min-width: 0; flex: 1; }
.batch-item strong { display: block; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.batch-item small { display: block; margin-top: 4px; color: var(--color-text-secondary); }
.status-pill { white-space: nowrap; padding: 4px 8px; border-radius: 999px; font-size: 12px; }
.status-pill--success { background: rgba(34, 197, 94, 0.14); color: #16a34a; }
.status-pill--warning { background: rgba(245, 158, 11, 0.16); color: #d97706; }
.status-pill--danger { background: rgba(239, 68, 68, 0.14); color: #dc2626; }
.status-pill--neutral { background: rgba(148, 163, 184, 0.18); color: var(--color-text-secondary); }
.review-card { min-height: 420px; }
.empty-wrap { padding: 48px 0; }
.review-title { align-items: flex-start; padding-bottom: 12px; border-bottom: 1px solid var(--color-border); }
.review-actions { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; justify-content: flex-end; }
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
table { width: 100%; border-collapse: collapse; min-width: 980px; }
th, td { padding: 11px 10px; border-bottom: 1px solid var(--color-border); vertical-align: middle; }
th { text-align: left; font-size: 12px; color: var(--color-text-secondary); background: rgba(148, 163, 184, 0.08); position: sticky; top: 0; z-index: 1; }
select, input[type='text'], input[type='date'], input[type='number'] { border: 1px solid var(--color-border); border-radius: 10px; padding: 9px 10px; background: var(--color-bg-primary); color: var(--color-text-primary); min-width: 120px; }
td input[type='text'] { min-width: 220px; width: 100%; }
.raw-preview { margin-top: 4px; font-size: 12px; color: var(--color-text-secondary); max-width: 360px; }
.raw-preview summary { cursor: pointer; }
.raw-preview p { margin: 4px 0 0; white-space: normal; line-height: 1.5; }
.amount-cell { display: flex; gap: 6px; align-items: center; }
.amount-cell input { width: 110px; }
.amount-cell small { color: var(--color-text-secondary); }
.badge { display: inline-flex; align-items: center; white-space: nowrap; padding: 4px 8px; border-radius: 999px; font-size: 12px; }
.badge--success { background: rgba(34, 197, 94, 0.14); color: #16a34a; }
.badge--danger { background: rgba(239, 68, 68, 0.14); color: #dc2626; }
.badge--warning { background: rgba(245, 158, 11, 0.16); color: #d97706; }
.badge--neutral { background: rgba(148, 163, 184, 0.18); color: var(--color-text-secondary); }
.row--muted { opacity: 0.68; }
.review-note { margin-top: 12px; display: flex; align-items: center; gap: 6px; color: var(--color-text-secondary); font-size: 13px; }
@media (max-width: 960px) {
  .import-page { padding: 16px; }
  .page-header h1 { font-size: 24px; }
  .upload-card__header, .upload-card__footer, .review-title { flex-direction: column; align-items: stretch; }
  .import-steps, .upload-layout, .content-grid { grid-template-columns: 1fr; }
  .content-grid { gap: 14px; }
  .source-grid, .summary-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .history-card { order: 2; }
  .review-card { order: 1; }
  .review-actions { justify-content: stretch; }
  .review-actions > * { flex: 1; justify-content: center; }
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
