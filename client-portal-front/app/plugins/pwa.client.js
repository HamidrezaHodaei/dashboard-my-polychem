// Registers the service worker (public/sw.js): static files + an offline page only, never API data -- see the
// comments in sw.js. Production builds only, so `nuxt dev` is never served from a cache.
export default defineNuxtPlugin(() => {
  if (!import.meta.env.PROD || !('serviceWorker' in navigator)) return
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch((error) => {
      console.warn('Service worker registration failed:', error)
    })
  })
})
