<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRouter } from 'vue-router'
import {
  Users,
  Palette,
  Award,
  ShieldCheck,
  LogOut,
  ChevronRight,
  Copy,
  Moon,
  Sun,
  Bot,
  Loader2,
  Mail,
} from 'lucide-vue-next'
import { useUserStore } from '@/stores/user'
import { useUIStore } from '@/stores/ui'
import { useShopStore } from '@/stores/shop'
import DefaultLayout from '@/layouts/DefaultLayout.vue'
import BaseCard from '@/components/common/BaseCard.vue'
import Avatar from '@/components/common/Avatar.vue'
import AvatarUploader from '@/components/common/AvatarUploader.vue'
import LevelBadge from '@/components/common/LevelBadge.vue'
import { getLevelInfo } from '@/utils/level'
import { formatNumber } from '@/utils/formatters'
import { currentLanguage, setLanguage, type AppLanguage } from '@/utils/i18n'
import type { AppThemeKey } from '@/types'

const router = useRouter()
const userStore = useUserStore()
const uiStore = useUIStore()
const shopStore = useShopStore()

const { user, family, displayName, isAdmin } = storeToRefs(userStore)
const { isDarkMode, activeThemeKey } = storeToRefs(uiStore)
const selectedLanguage = ref<AppLanguage>(currentLanguage.value)
const isSavingTheme = ref(false)

const levelInfo = computed(() => getLevelInfo(user.value?.points_spent_total ?? 0))
const remainingToNext = computed(() => {
  if (levelInfo.value.isMax) return '已满级'
  return `${formatNumber(levelInfo.value.toNext)} 钻石`
})

const levelProgress = computed(() => {
  if (levelInfo.value.isMax || levelInfo.value.nextRequired == null) return 1
  const span = levelInfo.value.nextRequired - levelInfo.value.currentRequired
  if (span <= 0) return 0
  const progressed = levelInfo.value.spent - levelInfo.value.currentRequired
  return Math.min(1, Math.max(0, progressed / span))
})

const levelProgressText = computed(() => {
  if (levelInfo.value.isMax || levelInfo.value.nextRequired == null) return '已满级'
  const progressed = Math.max(0, levelInfo.value.spent - levelInfo.value.currentRequired)
  const span = Math.max(1, levelInfo.value.nextRequired - levelInfo.value.currentRequired)
  return `${formatNumber(progressed)}/${formatNumber(span)}`
})

const aiAgentName = ref('')
const isSavingAgentName = ref(false)
const agentNameError = ref('')
const currentAgentName = computed(() => user.value?.ai_agent_name || '糯米团子饲养员')
const isAgentNameUnchanged = computed(() => aiAgentName.value.trim() === currentAgentName.value)
const purpleDreamPreview = '/assets/themes/purple-dream-theme-preview.svg'

function resolveThemePreview(themeKey: AppThemeKey, imageUrl?: string | null): string {
  if (themeKey === 'purple-dream') return purpleDreamPreview
  return imageUrl || ''
}

const themeOptions = computed(() => {
  const themesByKey = new Map<AppThemeKey, {
    key: AppThemeKey
    name: string
    description: string
    preview: string
    locked: boolean
  }>()

  const addTheme = (theme: {
    theme_key?: string | null
    name?: string
    description?: string | null
    image_url?: string | null
  }) => {
    if (!theme.theme_key) return
    const key = theme.theme_key as AppThemeKey
    themesByKey.set(key, {
      key,
      name: theme.name || '已购买主题',
      description: theme.description || '已购买主题',
      preview: resolveThemePreview(key, theme.image_url),
      locked: false,
    })
  }

  shopStore.myPurchases
    .filter((purchase) => purchase.status === 'owned' && purchase.product?.item_type === 'theme')
    .forEach((purchase) => addTheme(purchase.product!))

  shopStore.products
    .filter((product) => product.item_type === 'theme' && product.is_purchased)
    .forEach(addTheme)

  return [
    {
      key: 'classic' as AppThemeKey,
      name: '经典蜜桃主题',
      description: 'Family Hub 默认治愈系外观。',
      preview: '',
      locked: false,
    },
    ...themesByKey.values(),
  ]
})

watch(
  currentAgentName,
  (name) => {
    aiAgentName.value = name
    agentNameError.value = ''
  },
  { immediate: true },
)

// Fetch family info on mount
onMounted(async () => {
  if (!family.value && user.value?.family_id) {
    await userStore.fetchFamily()
  }
  await Promise.all([
    shopStore.fetchMyPurchases(),
    shopStore.fetchProducts({ category: 'system' }),
  ])
})

async function copyInviteCode() {
  if (family.value?.invite_code) {
    const text = family.value.invite_code
    
    // Try modern clipboard API first
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try {
        await navigator.clipboard.writeText(text)
        uiStore.showSuccess('邀请码已复制')
        return
      } catch (err) {
        // Fall through to fallback
      }
    }
    
    // Fallback for HTTP or older browsers
    const textArea = document.createElement('textarea')
    textArea.value = text
    textArea.style.position = 'fixed'
    textArea.style.left = '-9999px'
    document.body.appendChild(textArea)
    textArea.select()
    try {
      document.execCommand('copy')
      uiStore.showSuccess('邀请码已复制')
    } catch (err) {
      uiStore.showError('复制失败，请手动复制')
    }
    document.body.removeChild(textArea)
  }
}

function handleLanguageChange(language: AppLanguage) {
  setLanguage(language)
  selectedLanguage.value = language
  uiStore.showSuccess(language === 'en-US' ? 'Interface language updated' : '界面语言已更新')
  window.setTimeout(() => window.location.reload(), 350)
}

async function handleThemeSelect(themeKey: AppThemeKey) {
  if (themeKey === activeThemeKey.value || isSavingTheme.value) return

  isSavingTheme.value = true
  const ok = await userStore.updateProfile({ active_theme_key: themeKey })
  isSavingTheme.value = false

  if (ok) {
    uiStore.setAppTheme(themeKey)
    uiStore.showSuccess('主题已切换')
  } else {
    uiStore.showError(userStore.error || '主题切换失败')
  }
}

async function handleSaveAgentName() {
  const name = aiAgentName.value.trim()
  if (!name) {
    agentNameError.value = 'AI Agent 名字不能为空'
    return
  }
  if (name.length > 50) {
    agentNameError.value = 'AI Agent 名字不能超过 50 个字符'
    return
  }
  if (name === currentAgentName.value) {
    uiStore.showSuccess('AI Agent 名字没有变化')
    return
  }

  isSavingAgentName.value = true
  agentNameError.value = ''
  const ok = await userStore.updateProfile({ ai_agent_name: name })
  isSavingAgentName.value = false

  if (ok) {
    aiAgentName.value = name
    uiStore.showSuccess('AI Agent 名字已更新')
  } else {
    agentNameError.value = userStore.error || '保存失败，请稍后重试'
    uiStore.showError(agentNameError.value)
  }
}

async function handleLogout() {
  await userStore.logout()
  router.push('/login')
}

function goToAdminTools() {
  router.push('/settings/admin')
}

function goToMailTodoSettings() {
  router.push('/settings/mail-todos')
}
</script>

<template>
  <DefaultLayout title="设置">
    <div class="settings">
      <!-- User Profile Card -->
      <BaseCard variant="elevated" padding="lg" class="settings__profile">
        <div class="settings__profile-content">
          <AvatarUploader>
            <Avatar :name="displayName" :src="user?.avatar_url" size="xl" />
          </AvatarUploader>
          <div class="settings__profile-info">
            <h2 class="settings__profile-name">{{ displayName }}</h2>
            <p class="settings__profile-email">{{ user?.email }}</p>
          </div>
        </div>
      </BaseCard>

      <!-- Level -->
      <BaseCard variant="elevated" padding="none" class="settings__section">
        <div class="settings__section-header">
          <Award :size="18" />
          <span>等级</span>
        </div>

        <div class="settings__item">
          <span class="settings__item-label">当前等级</span>
          <LevelBadge :level="levelInfo.level" size="md" />
        </div>

        <div class="settings__item">
          <span class="settings__item-label">升级还需消费</span>
          <div class="settings__progress">
            <div class="settings__progress-top">
              <span class="settings__progress-text">{{ levelProgressText }}</span>
              <span class="settings__item-value">{{ remainingToNext }}</span>
            </div>
            <div
              class="settings__progress-bar"
              role="progressbar"
              :aria-valuenow="Math.round(levelProgress * 100)"
              aria-valuemin="0"
              aria-valuemax="100"
            >
              <div class="settings__progress-fill" :style="{ width: `${levelProgress * 100}%` }" />
            </div>
          </div>
        </div>
      </BaseCard>
      
      <!-- Family Info -->
      <BaseCard variant="elevated" padding="none" class="settings__section">
        <div class="settings__section-header">
          <Users :size="18" />
          <span>家庭信息</span>
        </div>
        
        <div class="settings__item">
          <span class="settings__item-label">家庭名称</span>
          <span class="settings__item-value">{{ family?.name || '未设置' }}</span>
        </div>
        
        <button type="button" class="settings__item settings__item--clickable" @click="copyInviteCode">
          <span class="settings__item-label">邀请码</span>
          <div class="settings__item-action">
            <span class="settings__item-value settings__item-value--code">
              {{ family?.invite_code || '---' }}
            </span>
            <Copy :size="16" />
          </div>
        </button>
      </BaseCard>
      
      <!-- Mail Todo -->
      <BaseCard variant="elevated" padding="none" class="settings__section">
        <div class="settings__section-header">
          <Mail :size="18" />
          <span>邮件自动待办</span>
        </div>

        <button
          type="button"
          class="settings__item settings__item--clickable"
          @click="goToMailTodoSettings"
        >
          <span class="settings__item-label">设置 Gmail / QQ / 163 邮箱</span>
          <div class="settings__item-action">
            <span class="settings__item-value">AI 判断并创建待办</span>
            <ChevronRight :size="16" />
          </div>
        </button>
      </BaseCard>

      <!-- AI Agent -->
      <BaseCard variant="elevated" padding="none" class="settings__section">
        <div class="settings__section-header">
          <Bot :size="18" />
          <span>AI Agent 设置</span>
        </div>

        <form class="settings__form-item" @submit.prevent="handleSaveAgentName">
          <label class="settings__item-label" for="ai-agent-name">AI Agent 名字</label>
          <div class="settings__field-group">
            <input
              id="ai-agent-name"
              v-model="aiAgentName"
              class="settings__input"
              type="text"
              maxlength="50"
              placeholder="例如：糯米团子饲养员"
              :disabled="isSavingAgentName"
            />
            <button
              type="submit"
              class="settings__save-button"
              :disabled="isSavingAgentName || isAgentNameUnchanged"
            >
              <Loader2 v-if="isSavingAgentName" :size="16" class="settings__spin" />
              <span v-else>保存</span>
            </button>
          </div>
          <p class="settings__hint">只影响你自己的 AI Agent 显示名和对话自称。</p>
          <p v-if="agentNameError" class="settings__error">{{ agentNameError }}</p>
        </form>
      </BaseCard>

      <!-- Language -->
      <BaseCard variant="elevated" padding="none" class="settings__section">
        <div class="settings__section-header">
          <Palette :size="18" />
          <span>语言设置</span>
        </div>

        <div class="settings__form-item">
          <label class="settings__item-label" for="app-language">界面语言</label>
          <select
            id="app-language"
            v-model="selectedLanguage"
            class="settings__input"
            @change="handleLanguageChange(selectedLanguage)"
          >
            <option value="zh-CN">中文</option>
            <option value="en-US">English</option>
          </select>
        </div>
      </BaseCard>

      <!-- Appearance -->
      <BaseCard variant="elevated" padding="none" class="settings__section">
        <div class="settings__section-header">
          <Palette :size="18" />
          <span>外观设置</span>
        </div>
        
        <button
          type="button"
          class="settings__item settings__item--clickable"
          @click="uiStore.toggleDarkMode"
        >
          <span class="settings__item-label">深色模式</span>
          <div class="settings__item-action">
            <span class="settings__toggle" :class="{ 'settings__toggle--active': isDarkMode }">
              <Moon v-if="isDarkMode" :size="14" />
              <Sun v-else :size="14" />
            </span>
          </div>
        </button>

        <div class="settings__form-item settings__theme-setting">
          <div class="settings__theme-title-row">
            <span class="settings__item-label">主题设置</span>
            <span class="settings__hint">已购买主题会出现在这里</span>
          </div>
          <div class="settings__theme-list">
            <button
              v-for="theme in themeOptions"
              :key="theme.key"
              type="button"
              class="settings__theme-card"
              :class="{ 'settings__theme-card--active': activeThemeKey === theme.key }"
              :disabled="isSavingTheme"
              @click="handleThemeSelect(theme.key)"
            >
              <div class="settings__theme-preview" :class="`settings__theme-preview--${theme.key}`">
                <img v-if="theme.preview" :src="theme.preview" :alt="theme.name" />
                <div v-else class="settings__theme-preview-classic">
                  <span />
                  <span />
                  <span />
                </div>
              </div>
              <div class="settings__theme-info">
                <strong>{{ theme.name }}</strong>
                <small>{{ theme.description }}</small>
              </div>
              <span class="settings__theme-status">
                {{ activeThemeKey === theme.key ? '使用中' : '切换' }}
              </span>
            </button>
          </div>
        </div>
      </BaseCard>

      <!-- Admin -->
      <BaseCard v-if="isAdmin" variant="elevated" padding="none" class="settings__section">
        <div class="settings__section-header">
          <ShieldCheck :size="18" />
          <span>管理员功能</span>
        </div>

        <button
          type="button"
          class="settings__item settings__item--clickable"
          @click="goToAdminTools"
        >
          <span class="settings__item-label">进入家庭管理控制台</span>
          <div class="settings__item-action">
            <span class="settings__item-value">成员资产与特效实验室</span>
            <ChevronRight :size="16" />
          </div>
        </button>
      </BaseCard>
      
      <!-- Account -->
      <BaseCard variant="elevated" padding="none" class="settings__section">
        <button
          type="button"
          class="settings__item settings__item--clickable settings__item--danger"
          @click="handleLogout"
        >
          <LogOut :size="18" />
          <span>退出登录</span>
        </button>
      </BaseCard>
      
      <!-- App Info -->
      <div class="settings__footer">
        <p>Family Hub v2.11.0</p>
        <p>Made with 💕 for families</p>
      </div>
    </div>
  </DefaultLayout>
</template>

<style lang="scss" scoped>
@use '@/assets/styles/variables' as *;
@use '@/assets/styles/mixins' as *;

.settings {
  max-width: 600px;
  margin: 0 auto;
  
  &__profile {
    margin-bottom: $spacing-xl;
  }
  
  &__profile-content {
    display: flex;
    align-items: center;
    gap: $spacing-lg;
  }
  
  &__profile-info {
    flex: 1;
  }
  
  &__profile-name {
    font-family: $font-cn-title;
    font-size: $font-size-h2;
    color: $text-primary;
    margin: 0 0 $spacing-xs;
    
    .dark-mode & {
      color: $dark-text;
    }
  }
  
  &__profile-email {
    font-size: $font-size-small;
    color: $text-secondary;
    margin: 0;
    
    .dark-mode & {
      color: $dark-text-secondary;
    }
  }
  
  &__section {
    margin-bottom: $spacing-lg;
  }
  
  &__section-header {
    display: flex;
    align-items: center;
    gap: $spacing-sm;
    padding: $spacing-md $spacing-lg;
    font-size: $font-size-small;
    font-weight: $font-weight-medium;
    color: $text-secondary;
    background: rgba($text-light, 0.1);
    
    .dark-mode & {
      color: $dark-text-secondary;
      background: rgba(255, 255, 255, 0.05);
    }
  }
  
  &__item {
    @include flex-between;
    padding: $spacing-lg;
    border-bottom: 1px solid rgba($text-light, 0.1);
    width: 100%;
    background: transparent;
    border-left: none;
    border-right: none;
    border-top: none;
    text-align: left;
    
    &:last-child {
      border-bottom: none;
    }
    
    .dark-mode & {
      border-color: rgba(255, 255, 255, 0.05);
    }
    
    &--clickable {
      cursor: pointer;
      @include transition(background);
      
      &:hover {
        background: rgba($text-primary, 0.02);
        
        .dark-mode & {
          background: rgba(255, 255, 255, 0.02);
        }
      }
    }
    
    &--danger {
      color: $error;
      gap: $spacing-md;
      justify-content: flex-start;
    }
  }
  
  &__item-label {
    color: $text-primary;
    
    .dark-mode & {
      color: $dark-text;
    }
  }
  
  &__item-value {
    color: $text-secondary;
    
    .dark-mode & {
      color: $dark-text-secondary;
    }
    
    &--code {
      font-family: $font-en;
      font-weight: $font-weight-medium;
      letter-spacing: 2px;
    }
  }
  
  &__item-action {
    display: flex;
    align-items: center;
    gap: $spacing-sm;
    color: $text-light;
  }

  &__progress {
    display: flex;
    flex-direction: column;
    gap: $spacing-sm;
    min-width: 220px;
    align-items: flex-end;

    @include tablet {
      min-width: 180px;
    }
  }

  &__progress-top {
    display: flex;
    align-items: baseline;
    gap: $spacing-md;
  }

  &__progress-text {
    font-family: $font-en;
    font-size: $font-size-caption;
    color: $text-light;

    .dark-mode & {
      color: $dark-text-secondary;
    }
  }

  &__progress-bar {
    width: 100%;
    height: 10px;
    border-radius: $radius-pill;
    background: rgba($text-light, 0.14);
    overflow: hidden;

    .dark-mode & {
      background: rgba(255, 255, 255, 0.08);
    }
  }

  &__progress-fill {
    height: 100%;
    border-radius: $radius-pill;
    background: linear-gradient(90deg, $primary, $primary-light);
    @include transition(width);
  }
  
  &__form-item {
    display: flex;
    flex-direction: column;
    gap: $spacing-sm;
    padding: $spacing-lg;
    border-bottom: 1px solid rgba($text-light, 0.1);

    .dark-mode & {
      border-color: rgba(255, 255, 255, 0.05);
    }
  }

  &__field-group {
    display: flex;
    gap: $spacing-sm;

    @include mobile {
      flex-direction: column;
    }
  }

  &__input {
    flex: 1;
    min-width: 0;
    padding: $spacing-sm $spacing-md;
    border: 1px solid rgba($text-light, 0.25);
    border-radius: $radius-md;
    background: $cream-light;
    color: $text-primary;
    font: inherit;

    &:focus {
      outline: none;
      border-color: $primary;
      box-shadow: 0 0 0 3px rgba($primary, 0.12);
    }

    &:disabled {
      opacity: 0.65;
      cursor: not-allowed;
    }

    .dark-mode & {
      background: rgba(255, 255, 255, 0.04);
      color: $dark-text;
      border-color: rgba(255, 255, 255, 0.12);
    }
  }

  &__save-button {
    @include flex-center;
    min-width: 72px;
    padding: $spacing-sm $spacing-md;
    border: none;
    border-radius: $radius-md;
    background: $primary;
    color: $text-white;
    font-weight: $font-weight-medium;
    cursor: pointer;
    @include transition;

    &:hover:not(:disabled) {
      background: $primary-dark;
    }

    &:disabled {
      opacity: 0.55;
      cursor: not-allowed;
    }
  }

  &__hint {
    margin: 0;
    color: $text-light;
    font-size: $font-size-caption;

    .dark-mode & {
      color: $dark-text-secondary;
    }
  }

  &__error {
    margin: 0;
    color: $error;
    font-size: $font-size-caption;
  }

  &__spin {
    animation: settings-spin 0.9s linear infinite;
  }

  &__toggle {
    @include flex-center;
    width: 32px;
    height: 32px;
    background: rgba($text-light, 0.2);
    border-radius: $radius-circle;
    color: $text-secondary;
    @include transition;
    
    &--active {
      background: $primary;
      color: white;
    }
  }

  &__theme-setting {
    gap: $spacing-md;
  }

  &__theme-title-row {
    display: flex;
    align-items: baseline;
    justify-content: space-between;
    gap: $spacing-md;
    flex-wrap: wrap;
  }

  &__theme-list {
    display: flex;
    flex-direction: column;
    gap: $spacing-md;
  }

  &__theme-card {
    display: grid;
    grid-template-columns: 150px 1fr auto;
    gap: $spacing-md;
    align-items: center;
    width: 100%;
    padding: $spacing-sm;
    border: 1px solid rgba($text-light, 0.18);
    border-radius: $radius-lg;
    background: rgba($cream-light, 0.78);
    text-align: left;
    cursor: pointer;
    @include transition;

    &:hover:not(:disabled) {
      transform: translateY(-1px);
      border-color: rgba($primary, 0.55);
      box-shadow: $shadow-md;
    }

    &:disabled {
      cursor: wait;
      opacity: 0.7;
    }

    &--active {
      border-color: $primary-dark;
      box-shadow: 0 0 0 3px rgba($primary, 0.16);
    }

    .dark-mode & {
      background: rgba(255, 255, 255, 0.04);
      border-color: rgba(255, 255, 255, 0.1);
    }

    @include mobile {
      grid-template-columns: 1fr;
    }
  }

  &__theme-preview {
    height: 84px;
    overflow: hidden;
    border-radius: $radius-md;
    background: linear-gradient(135deg, #fff2f3, #ffe5e8);

    img {
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }
  }

  &__theme-preview-classic {
    height: 100%;
    padding: $spacing-sm;
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: $spacing-sm;
    background: linear-gradient(135deg, #fff5e6, #fff0f1);

    span {
      border-radius: $radius-sm;
      background: rgba($primary, 0.42);

      &:first-child {
        grid-row: span 2;
        background: rgba($lavender, 0.85);
      }
    }
  }

  &__theme-info {
    display: flex;
    flex-direction: column;
    gap: $spacing-xs;
    min-width: 0;

    strong {
      color: $text-primary;

      .dark-mode & {
        color: $dark-text;
      }
    }

    small {
      color: $text-secondary;
      line-height: $line-height-small;

      .dark-mode & {
        color: $dark-text-secondary;
      }
    }
  }

  &__theme-status {
    padding: $spacing-xs $spacing-md;
    border-radius: $radius-pill;
    color: $primary-dark;
    background: rgba($primary, 0.14);
    font-size: $font-size-caption;
    font-weight: $font-weight-bold;
    white-space: nowrap;
  }
  
  &__footer {
    text-align: center;
    padding: $spacing-2xl;
    color: $text-light;
    font-size: $font-size-caption;
    
    p {
      margin: $spacing-xs 0;
    }
  }
}

@keyframes settings-spin {
  to { transform: rotate(360deg); }
}
</style>
