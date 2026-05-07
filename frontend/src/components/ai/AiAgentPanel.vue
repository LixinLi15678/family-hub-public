<script setup lang="ts">
import { ref, nextTick, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { X, Send, Loader2, CheckCircle, XCircle, Brain, AlertCircle } from 'lucide-vue-next'
import { useAiAgentStore } from '@/stores/aiAgent'
import { useUserStore } from '@/stores/user'
import type { AiChatMessage } from '@/types'

const aiStore = useAiAgentStore()
const userStore = useUserStore()

const {
  messages,
  isLoading,
  isConfirming,
  pendingAction,
  error,
} = storeToRefs(aiStore)

const { user: currentUser } = storeToRefs(userStore)

const inputText = ref('')
const messagesEl = ref<HTMLElement | null>(null)

async function scrollToBottom() {
  await nextTick()
  if (messagesEl.value) {
    messagesEl.value.scrollTop = messagesEl.value.scrollHeight
  }
}

watch(messages, scrollToBottom, { deep: true })
watch(pendingAction, scrollToBottom)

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
          <div class="ai-panel__title">糯米团子饲养员</div>
          <div class="ai-panel__subtitle">家庭管理小助手</div>
        </div>
      </div>
      <button class="ai-panel__close" @click="aiStore.closePanel" aria-label="关闭">
        <X :size="18" />
      </button>
    </div>

    <!-- Messages -->
    <div class="ai-panel__messages" ref="messagesEl" role="log" aria-live="polite">
      <!-- Welcome -->
      <div v-if="messages.length === 0" class="ai-panel__welcome">
        <div class="ai-panel__welcome-emoji">🐾</div>
        <p>你好！我是糯米团子饲养员～<br>可以帮你记录支出、管理待办，或者回答家庭账务问题。</p>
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

      <!-- Expense confirmation card -->
      <div v-if="pendingAction && !isLoading" class="ai-panel__confirm-card">
        <div class="ai-panel__confirm-card-header">
          <Brain :size="16" />
          <span>支出提案 — 请确认</span>
        </div>

        <div class="ai-panel__confirm-card-body">
          <div class="ai-panel__confirm-row">
            <span class="ai-panel__confirm-label">金额</span>
            <span class="ai-panel__confirm-value ai-panel__confirm-value--amount">
              {{ formatAmount(pendingAction.amount, pendingAction.currency_code) }}
            </span>
          </div>
          <div class="ai-panel__confirm-row">
            <span class="ai-panel__confirm-label">分类</span>
            <span class="ai-panel__confirm-value">{{ pendingAction.category_name }}</span>
          </div>
          <div v-if="pendingAction.description" class="ai-panel__confirm-row">
            <span class="ai-panel__confirm-label">备注</span>
            <span class="ai-panel__confirm-value">{{ pendingAction.description }}</span>
          </div>
          <div class="ai-panel__confirm-row">
            <span class="ai-panel__confirm-label">日期</span>
            <span class="ai-panel__confirm-value">{{ pendingAction.expense_date }}</span>
          </div>
          <div v-if="pendingAction.is_big_expense" class="ai-panel__confirm-badge ai-panel__confirm-badge--big">
            大额支出
          </div>
          <div v-if="pendingAction.split_only" class="ai-panel__confirm-badge ai-panel__confirm-badge--split">
            仅分摊结算
          </div>
          <div v-if="pendingAction.splits && pendingAction.splits.length" class="ai-panel__confirm-splits">
            <span class="ai-panel__confirm-label">均摊</span>
            <ul>
              <li v-for="s in pendingAction.splits" :key="s.user_id">
                用户 {{ s.user_id }}：{{ formatAmount(s.share_amount, pendingAction.currency_code) }}
              </li>
            </ul>
          </div>
        </div>

        <div class="ai-panel__confirm-card-actions">
          <button
            class="ai-panel__btn ai-panel__btn--cancel"
            :disabled="isConfirming"
            @click="aiStore.cancelExpense"
          >
            <XCircle :size="15" /> 取消
          </button>
          <button
            class="ai-panel__btn ai-panel__btn--confirm"
            :disabled="isConfirming"
            @click="aiStore.confirmExpense"
          >
            <Loader2 v-if="isConfirming" :size="15" class="ai-panel__spin" />
            <CheckCircle v-else :size="15" />
            {{ isConfirming ? '记录中…' : '确认记录' }}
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

  &__close {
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

  // ── Messages ─────────────────────────────────────────────────────────────

  &__messages {
    flex: 1;
    overflow-y: auto;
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
  }

  &__confirm-row {
    display: flex;
    align-items: baseline;
    gap: $spacing-sm;
  }

  &__confirm-label {
    font-size: $font-size-caption;
    color: $text-secondary;
    min-width: 40px;
    flex-shrink: 0;

    .dark-mode & { color: $dark-text-secondary; }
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

  &__confirm-card-actions {
    display: flex;
    gap: $spacing-sm;
    padding: $spacing-sm $spacing-md $spacing-md;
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
