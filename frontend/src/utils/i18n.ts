import { nextTick, ref } from 'vue'
import { messages as enUSMessages } from '@/locales/en-US'
import { messages as zhCNMessages } from '@/locales/zh-CN'

export type AppLanguage = 'zh-CN' | 'en-US'

const STORAGE_KEY = 'family-hub-language'
const LEGACY_STORAGE_KEYS = ['family…uage']

function readStoredLanguage(): AppLanguage {
  const stored = localStorage.getItem(STORAGE_KEY) || LEGACY_STORAGE_KEYS
    .map((key) => localStorage.getItem(key))
    .find(Boolean)

  return stored === 'en-US' || stored === 'zh-CN' ? stored : 'zh-CN'
}

export const currentLanguage = ref<AppLanguage>(readStoredLanguage())

const localeMessages: Record<AppLanguage, Record<string, string>> = {
  'zh-CN': zhCNMessages,
  'en-US': enUSMessages,
}

const attributeNames = ['placeholder', 'title', 'aria-label']
let observer: MutationObserver | null = null
let translating = false

function normalizeText(text: string): string {
  return text.replace(/\s+/g, ' ').trim()
}

export function translateText(text: string): string {
  if (currentLanguage.value === 'zh-CN') return text
  const normalized = normalizeText(text)
  if (!normalized) return text

  const dictionary = localeMessages[currentLanguage.value] || {}
  if (dictionary[normalized]) {
    return text.replace(normalized, dictionary[normalized])
  }

  let translated = text
  const entries = Object.entries(dictionary).sort((a, b) => b[0].length - a[0].length)
  for (const [zh, en] of entries) {
    if (translated.includes(zh)) translated = translated.split(zh).join(en)
  }
  return translated
}

function translateNode(node: Node): void {
  if (node.nodeType === Node.TEXT_NODE) {
    const original = node.textContent || ''
    const translated = translateText(original)
    if (translated !== original) node.textContent = translated
    return
  }

  if (!(node instanceof HTMLElement)) return
  if (['SCRIPT', 'STYLE', 'TEXTAREA'].includes(node.tagName)) return

  for (const attr of attributeNames) {
    const value = node.getAttribute(attr)
    if (!value) continue
    const translated = translateText(value)
    if (translated !== value) node.setAttribute(attr, translated)
  }

  node.childNodes.forEach(translateNode)
}

export async function applyRuntimeTranslations(): Promise<void> {
  await nextTick()
  if (currentLanguage.value === 'zh-CN') {
    document.documentElement.lang = 'zh-CN'
    // Restoring original Chinese safely requires Vue to re-render; reload is handled on language switch.
    return
  }

  document.documentElement.lang = 'en-US'
  if (translating) return
  translating = true
  try {
    translateNode(document.body)
  } finally {
    translating = false
  }
}

export function setLanguage(language: AppLanguage): void {
  currentLanguage.value = language
  localStorage.setItem(STORAGE_KEY, language)
  LEGACY_STORAGE_KEYS.forEach((key) => localStorage.removeItem(key))
  document.documentElement.lang = language
  window.dispatchEvent(new CustomEvent('family-hub:language-changed', { detail: language }))
}

export function initRuntimeI18n(): void {
  document.documentElement.lang = currentLanguage.value
  observer?.disconnect()
  observer = new MutationObserver(() => {
    if (currentLanguage.value === 'en-US') void applyRuntimeTranslations()
  })
  observer.observe(document.body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: attributeNames })
  void applyRuntimeTranslations()
}
