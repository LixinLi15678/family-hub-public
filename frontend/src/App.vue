<script setup lang="ts">
import { onBeforeUnmount, onMounted, watch, nextTick } from 'vue'
import { RouterView, useRoute } from 'vue-router'
import { useUIStore } from '@/stores/ui'
import { useUserStore } from '@/stores/user'
import { useExpenseStore } from '@/stores/expense'
import { useSocket } from '@/composables/useSocket'
import LevelUpCelebration from '@/components/common/LevelUpCelebration.vue'
import { applyRuntimeTranslations, initRuntimeI18n } from '@/utils/i18n'

const route = useRoute()
const uiStore = useUIStore()
const userStore = useUserStore()
const expenseStore = useExpenseStore()
const { connect, disconnect } = useSocket()

function handlePurpleDreamClick(event: MouseEvent) {
  const root = document.documentElement
  if (!root.classList.contains('theme-purple-dream')) return
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return

  const burst = document.createElement('span')
  burst.className = `theme-purple-dream-click-burst${root.classList.contains('dark-mode') ? ' theme-purple-dream-click-burst--dark' : ''}`
  burst.style.left = `${event.clientX}px`
  burst.style.top = `${event.clientY}px`

  for (let index = 0; index < 10; index += 1) {
    const spark = document.createElement('i')
    spark.style.setProperty('--spark-index', String(index))
    burst.appendChild(spark)
  }

  document.body.appendChild(burst)
  window.setTimeout(() => burst.remove(), 760)
}

onMounted(() => {
  uiStore.initialize()
  initRuntimeI18n()
  document.addEventListener('click', handlePurpleDreamClick, { passive: true })
})

onBeforeUnmount(() => {
  document.removeEventListener('click', handlePurpleDreamClick)
})

// 登录后连接Socket，登出后断开
watch(() => userStore.isAuthenticated, (isAuth) => {
  if (isAuth) {
    connect()
    uiStore.setAppTheme(userStore.user?.active_theme_key || 'classic', false)
    userStore.claimDailyLoginReward().then((result) => {
      if (result?.awarded && result.amount > 0) {
        uiStore.openModal('dailyLoginReward', { amount: result.amount })
      }
    })
  } else {
    disconnect()
  }
}, { immediate: true })

watch(() => userStore.user?.active_theme_key, (themeKey) => {
  uiStore.setAppTheme(themeKey || 'classic', false)
})

// 监听路由变化，强制刷新需要的页面数据
watch(() => route.path, async (newPath) => {
  await applyRuntimeTranslations()
  if (!userStore.isAuthenticated) return

  await nextTick()

  // 需要强制刷新的页面
  const needsRefresh = [
    '/expenses/add',
    '/expenses/income',
    '/expenses/stats',
    '/chores'
  ]

  if (needsRefresh.includes(newPath)) {
    console.log('[App] Force refreshing data for:', newPath)

    // 确保基础数据已加载
    await expenseStore.initialize()

    // 确保家庭成员数据已加载
    if (!userStore.familyMembers.length) {
      await userStore.fetchFamily()
      await userStore.fetchFamilyMembers()
    }
  }
})
</script>

<template>
  <RouterView />
  <LevelUpCelebration />
</template>

<style lang="scss">
@use '@/assets/styles/global';
</style>
