<script setup lang="ts">
import { ref, watch, nextTick, onBeforeUnmount } from 'vue'
import Cropper from 'cropperjs'
import 'cropperjs/dist/cropper.css'
import { Camera, RefreshCw } from 'lucide-vue-next'

import BaseButton from '@/components/common/BaseButton.vue'
import BaseModal from '@/components/common/BaseModal.vue'
import { userApi } from '@/utils/api'
import { useUserStore } from '@/stores/user'
import { useUIStore } from '@/stores/ui'

const userStore = useUserStore()
const uiStore = useUIStore()

const fileInput = ref<HTMLInputElement | null>(null)
const cropImageEl = ref<HTMLImageElement | null>(null)

const modalOpen = ref(false)
const rawObjectUrl = ref<string | null>(null)

const cropper = ref<Cropper | null>(null)
const isUploading = ref(false)

const OUTPUT_SIZE = 512

function openFilePicker() {
  fileInput.value?.click()
}

function revokeObjectUrl() {
  if (rawObjectUrl.value) {
    URL.revokeObjectURL(rawObjectUrl.value)
    rawObjectUrl.value = null
  }
}

function destroyCropper() {
  cropper.value?.destroy()
  cropper.value = null
}

async function onFileChange(event: Event) {
  const target = event.target as HTMLInputElement
  const file = target.files?.[0]
  target.value = ''

  if (!file) return

  if (!file.type.startsWith('image/')) {
    uiStore.showError('请选择图片文件')
    return
  }

  if (file.size > 10 * 1024 * 1024) {
    uiStore.showError('图片不能超过 10MB')
    return
  }

  revokeObjectUrl()
  rawObjectUrl.value = URL.createObjectURL(file)
  modalOpen.value = true
}

function blobFromCanvas(canvas: HTMLCanvasElement, mime = 'image/webp', quality = 0.88) {
  return new Promise<Blob>((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (!blob) return reject(new Error('生成图片失败'))
      resolve(blob)
    }, mime, quality)
  })
}

async function uploadCropped() {
  if (!cropper.value || isUploading.value) return

  isUploading.value = true
  try {
    const canvas = cropper.value.getCroppedCanvas({
      width: OUTPUT_SIZE,
      height: OUTPUT_SIZE,
      imageSmoothingEnabled: true,
      imageSmoothingQuality: 'high',
    })
    const blob = await blobFromCanvas(canvas, 'image/webp', 0.88)

    const resp = await userApi.uploadAvatar(blob, 'avatar.webp')
    const updatedUser = resp.data?.data
    if (updatedUser?.avatar_url) {
      await userStore.refreshCurrentUserProfile()
    }

    modalOpen.value = false
    uiStore.showSuccess('头像已更新')
  } catch (e: unknown) {
    const err = e as { response?: { data?: { detail?: string } }; message?: string }
    uiStore.showError(err?.response?.data?.detail || err?.message || '上传失败')
  } finally {
    isUploading.value = false
  }
}

watch(modalOpen, async (isOpen) => {
  if (!isOpen) {
    destroyCropper()
    revokeObjectUrl()
    return
  }

  await nextTick()
  destroyCropper()

  if (!cropImageEl.value) return
  cropper.value = new Cropper(cropImageEl.value, {
    aspectRatio: 1,
    viewMode: 1,
    autoCropArea: 0.9,
    background: false,
    responsive: true,
    movable: true,
    zoomable: true,
    rotatable: false,
    scalable: false,
    guides: false,
    center: true,
    preview: '.avatar-uploader__preview',
  })
})

onBeforeUnmount(() => {
  destroyCropper()
  revokeObjectUrl()
})
</script>

<template>
  <div class="avatar-uploader">
    <input
      ref="fileInput"
      type="file"
      accept="image/*"
      class="avatar-uploader__file"
      @change="onFileChange"
    />

    <button
      type="button"
      class="avatar-uploader__trigger"
      aria-label="更换头像"
      @click="openFilePicker"
    >
      <slot />
      <span class="avatar-uploader__overlay">
        <Camera :size="20" />
        <span>更换</span>
      </span>
    </button>

    <BaseModal
      v-model="modalOpen"
      title="裁剪头像"
      size="md"
      :closable="!isUploading"
      :close-on-backdrop="!isUploading"
    >
      <div class="avatar-uploader__crop">
        <div class="avatar-uploader__crop-main">
          <img
            v-if="rawObjectUrl"
            ref="cropImageEl"
            :src="rawObjectUrl"
            alt="裁剪头像"
            class="avatar-uploader__crop-img"
          />
        </div>

        <div class="avatar-uploader__crop-side">
          <div class="avatar-uploader__crop-label">预览</div>
          <div class="avatar-uploader__preview" />
          <div class="avatar-uploader__crop-tip">
            <RefreshCw :size="13" />
            <span>拖拽/缩放调整</span>
          </div>
        </div>
      </div>

      <template #footer>
        <div class="avatar-uploader__footer">
          <BaseButton type="button" variant="secondary" :disabled="isUploading" @click="modalOpen = false">
            取消
          </BaseButton>
          <BaseButton type="button" variant="primary" :loading="isUploading" @click="uploadCropped">
            裁剪并上传
          </BaseButton>
        </div>
      </template>
    </BaseModal>
  </div>
</template>

<style lang="scss" scoped>
@use '@/assets/styles/variables' as *;
@use '@/assets/styles/mixins' as *;

.avatar-uploader {
  &__file {
    display: none;
  }

  &__trigger {
    position: relative;
    display: inline-block;
    border: none;
    background: none;
    padding: 0;
    cursor: pointer;
    border-radius: $radius-circle;

    &:hover .avatar-uploader__overlay {
      opacity: 1;
    }
  }

  &__overlay {
    position: absolute;
    inset: 0;
    border-radius: $radius-circle;
    background: rgba(0, 0, 0, 0.45);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 4px;
    color: white;
    font-size: $font-size-caption;
    opacity: 0;
    @include transition(opacity);
  }

  &__crop {
    display: grid;
    grid-template-columns: 1fr 140px;
    gap: $spacing-lg;
    align-items: start;

    @include mobile {
      grid-template-columns: 1fr;
    }
  }

  &__crop-main {
    min-height: 300px;
    background: rgba($text-secondary, 0.06);
    border-radius: $radius-lg;
    overflow: hidden;
    display: flex;
    align-items: center;
    justify-content: center;
  }

  &__crop-img {
    max-width: 100%;
    display: block;
  }

  &__crop-side {
    display: flex;
    flex-direction: column;
    gap: $spacing-md;
  }

  &__crop-label {
    font-size: $font-size-small;
    font-weight: $font-weight-medium;
    color: $text-secondary;
  }

  &__preview {
    width: 100px;
    height: 100px;
    border-radius: $radius-circle;
    overflow: hidden;
    border: 2px solid rgba($text-secondary, 0.15);
    background: rgba($cream, 0.3);
  }

  &__crop-tip {
    display: flex;
    align-items: center;
    gap: $spacing-xs;
    font-size: $font-size-caption;
    color: $text-light;
  }

  &__footer {
    width: 100%;
    display: flex;
    justify-content: flex-end;
    gap: $spacing-sm;
  }
}
</style>
