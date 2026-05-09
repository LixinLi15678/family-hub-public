/**
 * AI Agent store — in-memory only.
 * Chat history is intentionally NOT persisted to localStorage/sessionStorage.
 * The session is ephemeral: closing the tab or refreshing the page resets it.
 */
import { ref } from 'vue'
import { defineStore } from 'pinia'
import { aiAgentApi } from '@/utils/api'
import type { AiActionProposal, AiChatMessage } from '@/types'

const GUIDE_SEEN_KEY = 'family-hub-ai-agent-guide-seen-v1'

export const useAiAgentStore = defineStore('aiAgent', () => {
  const isOpen = ref(false)
  const isGuideOpen = ref(false)
  const isGuideRequired = ref(false)
  const isLoading = ref(false)

  /** Floating launcher position — kept in memory only, so route changes do not reset it. */
  const ballPosition = ref<{ x: number; y: number } | null>(null)

  /** Ephemeral message history — cleared on store/page reset. */
  const messages = ref<AiChatMessage[]>([])

  /** Proposed write action awaiting user confirmation. */
  const pendingAction = ref<AiActionProposal | null>(null)

  /** True while confirming the pending action. */
  const isConfirming = ref(false)

  /** Shown after a successful confirmation. */
  const lastConfirmedActionId = ref<number | null>(null)

  /** Non-blocking error to surface in the chat UI. */
  const error = ref<string | null>(null)

  // ── Panel open/close ─────────────────────────────────────────────────────

  function hasSeenGuide(): boolean {
    return localStorage.getItem(GUIDE_SEEN_KEY) === 'true'
  }

  function openGuide(options?: { required?: boolean }) {
    isGuideRequired.value = !!options?.required
    isGuideOpen.value = true
  }

  function closeGuide() {
    localStorage.setItem(GUIDE_SEEN_KEY, 'true')
    isGuideOpen.value = false
    isGuideRequired.value = false
  }

  function openPanel() {
    isOpen.value = true
    if (!hasSeenGuide()) openGuide({ required: true })
  }

  function closePanel() {
    isOpen.value = false
  }

  function togglePanel() {
    isOpen.value = !isOpen.value
  }

  function setBallPosition(x: number, y: number) {
    ballPosition.value = { x, y }
  }

  // ── Chat ─────────────────────────────────────────────────────────────────


function getPendingActionCardMessage(type: string): string {
  if (type === 'create_expense') return '已生成一笔可编辑支出卡片，请检查后点确认。'
  if (type === 'create_expenses') return '已生成多笔可编辑支出卡片，请逐笔检查后点确认。'
  return '已生成可编辑操作卡片，请检查后点确认。'
}

  async function sendMessage(content: string) {
    if (!content.trim() || isLoading.value) return

    error.value = null

    // Append user message to local history
    messages.value = [...messages.value, { role: 'user', content }]

    isLoading.value = true
    pendingAction.value = null

    try {
      const resp = await aiAgentApi.chat(messages.value)
      const chatResp = resp.data?.data

      if (!chatResp) throw new Error('empty response')

      if (chatResp.pending_action) {
        pendingAction.value = chatResp.pending_action
        const cardMessage = getPendingActionCardMessage(chatResp.pending_action.type)
        messages.value = [
          ...messages.value,
          { role: 'assistant', content: cardMessage },
        ]
      } else {
        // Append assistant reply
        messages.value = [
          ...messages.value,
          { role: 'assistant', content: chatResp.reply },
        ]
      }
    } catch (err: unknown) {
      const msg =
        (err as { detail?: string })?.detail ||
        (err instanceof Error ? err.message : '消息发送失败，请稍后重试')
      error.value = msg
      // Remove the user message that failed so user can retry cleanly
      messages.value = messages.value.slice(0, -1)
    } finally {
      isLoading.value = false
    }
  }

  // ── Confirmation ─────────────────────────────────────────────────────────

  async function confirmAction() {
    if (!pendingAction.value || isConfirming.value) return

    isConfirming.value = true
    error.value = null

    try {
      const resp = await aiAgentApi.confirmAction(pendingAction.value)
      const result = resp.data?.data

      lastConfirmedActionId.value = result?.id ?? null

      // Append a confirmation message to the chat so it's visible in history
      messages.value = [
        ...messages.value,
        {
          role: 'assistant',
          content: `✅ ${result?.message || '操作已完成'}${result?.id ? `（ID: ${result.id}）` : ''}`,
        },
      ]

      pendingAction.value = null
    } catch (err: unknown) {
      const msg =
        (err as { detail?: string })?.detail ||
        (err instanceof Error ? err.message : '操作执行失败，请重试')
      error.value = msg
    } finally {
      isConfirming.value = false
    }
  }

  function cancelAction() {
    pendingAction.value = null
    messages.value = [
      ...messages.value,
      { role: 'assistant', content: '好的，已取消这次操作～' },
    ]
  }

  // ── Reset ────────────────────────────────────────────────────────────────

  function resetSession() {
    messages.value = []
    pendingAction.value = null
    error.value = null
    lastConfirmedActionId.value = null
  }

  return {
    isOpen,
    isGuideOpen,
    isGuideRequired,
    isLoading,
    isConfirming,
    ballPosition,
    messages,
    pendingAction,
    lastConfirmedActionId,
    error,
    openPanel,
    closePanel,
    togglePanel,
    openGuide,
    closeGuide,
    setBallPosition,
    sendMessage,
    confirmExpense: confirmAction,
    confirmAction,
    cancelExpense: cancelAction,
    cancelAction,
    resetSession,
  }
})
