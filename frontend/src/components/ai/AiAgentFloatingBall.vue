<script setup lang="ts">
/**
 * Draggable floating ball that opens/closes the AI chat panel.
 *
 * Drag behaviour:
 * - Pointer events (works on both mouse and touch).
 * - The ball snaps to the nearest vertical edge on release.
 * - A small movement threshold distinguishes a drag from a tap/click.
 */
import { ref, computed, onMounted, onUnmounted, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { MessageCircle, X } from 'lucide-vue-next'
import { useAiAgentStore } from '@/stores/aiAgent'
import { useUIStore } from '@/stores/ui'
import { useUserStore } from '@/stores/user'
import AiAgentPanel from './AiAgentPanel.vue'

const DRAG_THRESHOLD = 6   // px of movement before treated as drag
const BALL_SIZE = 56        // px, matches --ball-size CSS var
const EDGE_MARGIN = 12      // px gap from layout chrome when snapping
const HEADER_HEIGHT = 64
const BOTTOM_NAV_HEIGHT = 64
const SIDEBAR_WIDTH = 240
const SIDEBAR_COLLAPSED_WIDTH = 72
const TABLET_BREAKPOINT = 768

const aiStore = useAiAgentStore()
const uiStore = useUIStore()
const userStore = useUserStore()
const { isOpen, isLoading, pendingAction, ballPosition } = storeToRefs(aiStore)
const { isSidebarCollapsed } = storeToRefs(uiStore)
const { user } = storeToRefs(userStore)
const agentName = computed(() => user.value?.ai_agent_name || '糯米团子饲养员')

// ── Floating ball position ────────────────────────────────────────────────

const ballX = ref(0)
const ballY = ref(0)

// ── Drag state ────────────────────────────────────────────────────────────

let isDragging = false
let hasMoved = false
let startX = 0
let startY = 0
let startBallX = 0
let startBallY = 0

function onPointerDown(e: PointerEvent) {
  isDragging = true
  hasMoved = false
  startX = e.clientX
  startY = e.clientY
  startBallX = ballX.value
  startBallY = ballY.value
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}

function onPointerMove(e: PointerEvent) {
  if (!isDragging) return

  const dx = e.clientX - startX
  const dy = e.clientY - startY

  if (Math.abs(dx) > DRAG_THRESHOLD || Math.abs(dy) > DRAG_THRESHOLD) {
    hasMoved = true
  }

  if (hasMoved) {
    const bounds = getLauncherBounds()
    setBallPosition(
      clamp(startBallX + dx, bounds.minX, bounds.maxX),
      clamp(startBallY + dy, bounds.minY, bounds.maxY),
    )
  }
}

function onPointerUp(e: PointerEvent) {
  if (!isDragging) return
  isDragging = false
  ;(e.currentTarget as HTMLElement)?.releasePointerCapture?.(e.pointerId)

  if (hasMoved) {
    // Snap to nearest allowed horizontal edge, without covering header/sidebar/bottom nav.
    const bounds = getLauncherBounds()
    const midX = (bounds.minX + bounds.maxX + BALL_SIZE) / 2
    setBallPosition(
      ballX.value + BALL_SIZE / 2 < midX ? bounds.minX : bounds.maxX,
      clamp(ballY.value, bounds.minY, bounds.maxY),
    )
  } else {
    // It was a tap: toggle panel
    aiStore.togglePanel()
  }
}

function clamp(val: number, min: number, max: number) {
  return Math.max(min, Math.min(max, val))
}

function isMobileLayout() {
  return window.innerWidth <= TABLET_BREAKPOINT
}

function viewportHeight() {
  return window.visualViewport?.height ?? window.innerHeight
}

function viewportOffsetTop() {
  return window.visualViewport?.offsetTop ?? 0
}

function getLauncherBounds() {
  const reservedTop = viewportOffsetTop() + HEADER_HEIGHT + EDGE_MARGIN
  const reservedBottom = isMobileLayout() && !isOpen.value ? BOTTOM_NAV_HEIGHT + EDGE_MARGIN : EDGE_MARGIN
  const reservedLeft = isMobileLayout()
    ? EDGE_MARGIN
    : (isSidebarCollapsed.value ? SIDEBAR_COLLAPSED_WIDTH : SIDEBAR_WIDTH) + EDGE_MARGIN

  return {
    minX: reservedLeft,
    maxX: Math.max(reservedLeft, window.innerWidth - BALL_SIZE - EDGE_MARGIN),
    minY: reservedTop,
    maxY: Math.max(reservedTop, viewportOffsetTop() + viewportHeight() - BALL_SIZE - reservedBottom),
  }
}

function setBallPosition(x: number, y: number) {
  ballX.value = x
  ballY.value = y
  aiStore.setBallPosition(x, y)
}

function clampToBounds() {
  const bounds = getLauncherBounds()
  setBallPosition(
    clamp(ballX.value, bounds.minX, bounds.maxX),
    clamp(ballY.value, bounds.minY, bounds.maxY),
  )
}

function initializePosition() {
  const bounds = getLauncherBounds()
  const saved = ballPosition.value
  setBallPosition(
    saved ? clamp(saved.x, bounds.minX, bounds.maxX) : bounds.maxX,
    saved ? clamp(saved.y, bounds.minY, bounds.maxY) : bounds.maxY,
  )
}

onMounted(() => {
  initializePosition()
  window.addEventListener('resize', clampToBounds)
  window.visualViewport?.addEventListener('resize', clampToBounds)
  window.visualViewport?.addEventListener('scroll', clampToBounds)
})
onUnmounted(() => {
  window.removeEventListener('resize', clampToBounds)
  window.visualViewport?.removeEventListener('resize', clampToBounds)
  window.visualViewport?.removeEventListener('scroll', clampToBounds)
})
watch(isSidebarCollapsed, clampToBounds)
watch(isOpen, clampToBounds)

// ── Panel position (anchored to ball) ────────────────────────────────────

const DEFAULT_PANEL_W = 360
const DEFAULT_PANEL_H = 540
const MIN_PANEL_W = 320
const MIN_PANEL_H = 360
const MAX_PANEL_W = 760
const MAX_PANEL_H = 840

const panelWidthSetting = ref(DEFAULT_PANEL_W)
const panelHeightSetting = ref(DEFAULT_PANEL_H)
let isResizingPanel = false
let resizeDirection = ''
let resizeStartX = 0
let resizeStartY = 0
let resizeStartW = 0
let resizeStartH = 0

function onPanelResizeStart(e: PointerEvent, direction: string) {
  if (isMobileLayout()) return
  e.preventDefault()
  e.stopPropagation()
  isResizingPanel = true
  resizeDirection = direction
  resizeStartX = e.clientX
  resizeStartY = e.clientY
  resizeStartW = panelWidthSetting.value
  resizeStartH = panelHeightSetting.value
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  window.addEventListener('pointermove', onPanelResizeMove)
  window.addEventListener('pointerup', onPanelResizeEnd, { once: true })
}

function onPanelResizeMove(e: PointerEvent) {
  if (!isResizingPanel) return
  const dx = e.clientX - resizeStartX
  const dy = e.clientY - resizeStartY
  const horizontalDelta = resizeDirection.includes('w') ? -dx : resizeDirection.includes('e') ? dx : 0
  const verticalDelta = resizeDirection.includes('n') ? -dy : resizeDirection.includes('s') ? dy : 0
  panelWidthSetting.value = clamp(resizeStartW + horizontalDelta, MIN_PANEL_W, Math.min(MAX_PANEL_W, window.innerWidth - EDGE_MARGIN * 2))
  panelHeightSetting.value = clamp(resizeStartH + verticalDelta, MIN_PANEL_H, Math.min(MAX_PANEL_H, viewportHeight() - HEADER_HEIGHT - EDGE_MARGIN * 2))
}

function onPanelResizeEnd() {
  isResizingPanel = false
  resizeDirection = ''
  window.removeEventListener('pointermove', onPanelResizeMove)
}

const panelStyle = computed(() => {
  const bounds = getLauncherBounds()
  if (isMobileLayout()) {
    return {
      left: '0px',
      top: `${viewportOffsetTop() + HEADER_HEIGHT}px`,
      width: '100vw',
      height: `${Math.max(280, viewportHeight() - HEADER_HEIGHT)}px`,
      borderRadius: '0px',
    }
  }

  const panelWidth = Math.min(panelWidthSetting.value, window.innerWidth - bounds.minX - EDGE_MARGIN)
  const panelHeight = Math.min(panelHeightSetting.value, viewportHeight() - HEADER_HEIGHT - EDGE_MARGIN * 2)

  // Prefer opening panel to the left of the ball; flip if too close to left/content edge.
  let left = ballX.value - panelWidth - 8
  if (left < bounds.minX) left = ballX.value + BALL_SIZE + 8
  left = clamp(left, bounds.minX, window.innerWidth - panelWidth - EDGE_MARGIN)

  let top = ballY.value + BALL_SIZE / 2 - panelHeight / 2
  top = clamp(top, bounds.minY, viewportOffsetTop() + viewportHeight() - panelHeight - EDGE_MARGIN)

  return {
    left: `${left}px`,
    top: `${top}px`,
    width: `${panelWidth}px`,
    height: `${panelHeight}px`,
  }
})
</script>

<template>
  <teleport to="body">
    <!-- Chat panel -->
    <transition name="ai-panel">
      <div
        v-if="isOpen"
        class="ai-floating-panel"
        :style="panelStyle"
      >
        <AiAgentPanel />
        <template v-if="!isMobileLayout()">
          <span class="ai-floating-panel__resize ai-floating-panel__resize--n" @pointerdown="onPanelResizeStart($event, 'n')" />
          <span class="ai-floating-panel__resize ai-floating-panel__resize--e" @pointerdown="onPanelResizeStart($event, 'e')" />
          <span class="ai-floating-panel__resize ai-floating-panel__resize--s" @pointerdown="onPanelResizeStart($event, 's')" />
          <span class="ai-floating-panel__resize ai-floating-panel__resize--w" @pointerdown="onPanelResizeStart($event, 'w')" />
          <span class="ai-floating-panel__resize ai-floating-panel__resize--ne" @pointerdown="onPanelResizeStart($event, 'ne')" />
          <span class="ai-floating-panel__resize ai-floating-panel__resize--nw" @pointerdown="onPanelResizeStart($event, 'nw')" />
          <span class="ai-floating-panel__resize ai-floating-panel__resize--se" @pointerdown="onPanelResizeStart($event, 'se')" />
          <span class="ai-floating-panel__resize ai-floating-panel__resize--sw" @pointerdown="onPanelResizeStart($event, 'sw')" />
        </template>
      </div>
    </transition>

    <!-- Floating ball -->
    <button
      class="ai-ball"
      :class="{ 'ai-ball--open': isOpen, 'ai-ball--pulse': pendingAction }"
      :style="{ left: `${ballX}px`, top: `${ballY}px` }"
      :aria-label="isOpen ? `关闭${agentName}` : `打开${agentName}`"
      @pointerdown="onPointerDown"
      @pointermove="onPointerMove"
      @pointerup="onPointerUp"
    >
      <span v-if="isLoading" class="ai-ball__spinner" aria-hidden="true" />
      <X v-else-if="isOpen" :size="24" />
      <MessageCircle v-else :size="24" />

      <!-- Pending badge -->
      <span v-if="pendingAction && !isOpen" class="ai-ball__badge" aria-hidden="true">!</span>
    </button>
  </teleport>
</template>

<style lang="scss" scoped>
@use '@/assets/styles/variables' as *;

// ── Floating ball ────────────────────────────────────────────────────────

.ai-ball {
  --ball-size: 56px;

  position: fixed;
  // Stay below fixed app chrome so header/bottom nav visually block it.
  z-index: 190;
  width: var(--ball-size);
  height: var(--ball-size);
  border-radius: $radius-circle;
  border: none;
  background: $primary;
  color: $text-white;
  cursor: grab;
  display: flex;
  align-items: center;
  justify-content: center;
  box-shadow: $shadow-lg;
  touch-action: none;
  user-select: none;
  transition:
    background-color 200ms ease,
    transform 150ms ease,
    box-shadow 200ms ease;

  &:active { cursor: grabbing; }

  &--open {
    background: $primary-dark;
  }

  &--pulse {
    animation: ai-ball-pulse 1.8s ease-in-out infinite;
  }

  &:hover {
    transform: scale(1.06);
    box-shadow: $shadow-xl;
  }

  &__badge {
    position: absolute;
    top: 4px;
    right: 4px;
    width: 16px;
    height: 16px;
    border-radius: $radius-circle;
    background: $coral;
    color: $text-white;
    font-size: 10px;
    font-weight: $font-weight-bold;
    display: flex;
    align-items: center;
    justify-content: center;
    border: 2px solid white;
  }

  &__spinner {
    width: 22px;
    height: 22px;
    border: 2px solid rgba(255, 255, 255, 0.4);
    border-top-color: white;
    border-radius: $radius-circle;
    animation: ai-spin 0.8s linear infinite;
  }
}

// ── Panel container ──────────────────────────────────────────────────────

.ai-floating-panel {
  position: fixed;
  // Stay below fixed app chrome so the panel cannot cover header/bottom nav.
  z-index: 190;
  width: 360px;
  height: 540px;
  border-radius: $radius-xl;
  box-shadow: $shadow-xl;
  overflow: hidden;
  overscroll-behavior: contain;
  touch-action: pan-y;

  @media (max-width: 768px) {
    box-shadow: none;
  }

  &__resize {
    position: absolute;
    z-index: 2;
    background: transparent;
    touch-action: none;

    &--n, &--s { left: 12px; right: 12px; height: 8px; cursor: ns-resize; }
    &--n { top: -4px; }
    &--s { bottom: -4px; }
    &--e, &--w { top: 12px; bottom: 12px; width: 8px; cursor: ew-resize; }
    &--e { right: -4px; }
    &--w { left: -4px; }
    &--ne, &--nw, &--se, &--sw { width: 18px; height: 18px; }
    &--ne { top: -4px; right: -4px; cursor: nesw-resize; }
    &--nw { top: -4px; left: -4px; cursor: nwse-resize; }
    &--se { right: -4px; bottom: -4px; cursor: nwse-resize; }
    &--sw { left: -4px; bottom: -4px; cursor: nesw-resize; }
  }
}

// ── Transitions ──────────────────────────────────────────────────────────

.ai-panel-enter-active {
  transition: opacity 200ms ease, transform 200ms ease;
}

.ai-panel-leave-active {
  transition: opacity 150ms ease, transform 150ms ease;
}

.ai-panel-enter-from,
.ai-panel-leave-to {
  opacity: 0;
  transform: scale(0.92) translateY(8px);
}

@keyframes ai-ball-pulse {
  0%, 100% { box-shadow: $shadow-lg; }
  50% { box-shadow: 0 0 0 8px rgba($primary, 0.25), $shadow-lg; }
}

@keyframes ai-spin {
  from { transform: rotate(0deg); }
  to { transform: rotate(360deg); }
}
</style>
