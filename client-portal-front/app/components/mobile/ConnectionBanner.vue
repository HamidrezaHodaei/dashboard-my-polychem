<script setup>
// Small status pill on phones: tells the customer when the connection is lost (and when it is back).
// Pure UI -- nothing is cached or queued; requests simply fail the way they always did.
import { ref, onMounted, onUnmounted } from 'vue'

const online = ref(true)
const justBack = ref(false)
let timer

const update = () => {
  const now = navigator.onLine
  if (now && !online.value) {
    justBack.value = true
    clearTimeout(timer)
    timer = setTimeout(() => { justBack.value = false }, 2500)
  }
  online.value = now
}

onMounted(() => {
  online.value = navigator.onLine
  window.addEventListener('online', update)
  window.addEventListener('offline', update)
})
onUnmounted(() => {
  clearTimeout(timer)
  window.removeEventListener('online', update)
  window.removeEventListener('offline', update)
})
</script>

<template>
  <Transition name="conn">
    <div
      v-if="!online || justBack"
      class="conn-banner"
      :class="online ? 'conn-banner--ok' : 'conn-banner--off'"
      role="status"
      aria-live="polite"
    >
      {{ online ? 'اتصال دوباره برقرار شد' : 'اتصال اینترنت برقرار نیست' }}
    </div>
  </Transition>
</template>

<style scoped>
.conn-banner {
  position: fixed;
  left: 50%;
  bottom: calc(var(--mnav-space, 1rem) - 0.25rem);
  transform: translateX(-50%);
  z-index: 60;
  max-width: calc(100vw - 24px);
  padding: 0.5rem 1rem;
  border-radius: 9999px;
  font-size: 0.8125rem;
  font-weight: 600;
  color: #fff;
  white-space: nowrap;
  box-shadow: 0 2px 10px rgba(0, 0, 0, 0.25);
}
.conn-banner--off { background: #b91c1c; }
.conn-banner--ok { background: #15803d; }
.conn-enter-active, .conn-leave-active { transition: opacity 0.2s ease, transform 0.2s ease; }
.conn-enter-from, .conn-leave-to { opacity: 0; transform: translateX(-50%) translateY(8px); }
/* phones only */
@media (min-width: 768px) {
  .conn-banner { display: none; }
}
</style>
