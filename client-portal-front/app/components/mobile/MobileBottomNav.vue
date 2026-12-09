<script setup lang="ts">
// Mobile-only shell around LiquidGlassBottomNavBar: fixed position, safe area, fit to the screen width,
// and it steps out of the way while the on-screen keyboard is open. Mounted by pages/index.vue only below `md`.
import { ref, computed, onMounted, onUnmounted } from 'vue'
import LiquidGlassBottomNavBar from './LiquidGlassBottomNavBar.vue'

interface NavItem { id: string, label: string, icon?: string }

const props = defineProps<{ modelValue: string, items: NavItem[] }>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()

// The bar is laid out left-to-right (its thumb maths work in physical pixels). The portal is RTL, so the first tab
// has to end up on the right: hand the bar the items in reverse.
const ordered = computed(() => [...props.items].reverse())

const viewportWidth = ref(typeof window !== 'undefined' ? window.innerWidth : 360)
const fitWidth = computed(() => Math.max(280, Math.min(viewportWidth.value - 24, 440)))

let resizeTimer: ReturnType<typeof setTimeout> | undefined
const onResize = () => {
  clearTimeout(resizeTimer)
  resizeTimer = setTimeout(() => { viewportWidth.value = window.innerWidth }, 120)
}

// Keyboard: hide the bar while a text field has focus, otherwise it floats on top of the keyboard / the field
const keyboardOpen = ref(false)
const isTextField = (el: Element | null) => {
  if (!el) return false
  if (el instanceof HTMLTextAreaElement || el instanceof HTMLSelectElement) return true
  if (el instanceof HTMLInputElement) return !['checkbox', 'radio', 'button', 'submit', 'reset', 'file', 'range', 'color', 'image'].includes(el.type)
  return (el as HTMLElement).isContentEditable === true
}
const onFocusIn = (e: FocusEvent) => { if (isTextField(e.target as Element)) keyboardOpen.value = true }
const onFocusOut = () => {
  setTimeout(() => { keyboardOpen.value = isTextField(document.activeElement) }, 60)
}

onMounted(() => {
  window.addEventListener('resize', onResize)
  window.addEventListener('orientationchange', onResize)
  document.addEventListener('focusin', onFocusIn)
  document.addEventListener('focusout', onFocusOut)
})
onUnmounted(() => {
  clearTimeout(resizeTimer)
  window.removeEventListener('resize', onResize)
  window.removeEventListener('orientationchange', onResize)
  document.removeEventListener('focusin', onFocusIn)
  document.removeEventListener('focusout', onFocusOut)
})
</script>

<template>
  <div class="mobile-nav" :class="{ 'mobile-nav--hidden': keyboardOpen }">
    <div class="mobile-nav__inner">
      <LiquidGlassBottomNavBar
        :model-value="modelValue"
        :items="ordered"
        size="medium"
        color="#FFCD05"
        :fit-width="fitWidth"
        @update:model-value="emit('update:modelValue', $event)"
      />
    </div>
  </div>
</template>

<style scoped>
.mobile-nav {
  position: fixed;
  left: 0;
  right: 0;
  bottom: 0;
  z-index: 40; /* below modals (z-50), above page content */
  display: flex;
  justify-content: center;
  padding: 0 12px max(10px, env(safe-area-inset-bottom));
  pointer-events: none;
  transition: transform 0.25s ease, opacity 0.2s ease, visibility 0s linear 0s;
}
.mobile-nav__inner { pointer-events: auto; }
.mobile-nav--hidden {
  transform: translateY(calc(100% + 24px));
  opacity: 0;
  visibility: hidden;
  transition: transform 0.25s ease, opacity 0.2s ease, visibility 0s linear 0.25s;
}
/* never print / show on desktop even if mounted by mistake */
@media (min-width: 768px) {
  .mobile-nav { display: none; }
}
</style>
