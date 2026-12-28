// Keeps this device's push registration in step with the signed-in user, and reacts to messages from the
// service worker (a push arrived while the app is open / a notification was tapped).
export default defineNuxtPlugin(() => {
  const auth = useAuthStore()
  const push = usePush()

  // set by the service worker when a tapped notification had to open the app (read before any redirect)
  let openedId = Number(new URLSearchParams(window.location.search).get('n')) || 0
  const markOpened = (id: number) => {
    if (id > 0) useNotificationsStore().markRead([id]).catch(() => {})
  }
  let syncedAt = 0
  const sync = () => { syncedAt = Date.now(); push.sync() }

  watch(() => auth.isLoggedIn, (loggedIn) => {
    if (!loggedIn) return
    sync()
    markOpened(openedId)
    openedId = 0
  }, { immediate: true })

  // an installed app can stay open for days: repair a dropped / expired registration when it comes back
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && auth.isLoggedIn && Date.now() - syncedAt > 60 * 60 * 1000) sync()
  })

  if (!('serviceWorker' in navigator)) return
  navigator.serviceWorker.addEventListener('message', (event) => {
    const msg = event.data
    if (!msg || typeof msg !== 'object') return
    if (msg.type === 'PUSH_RECEIVED') {
      // refresh the bell right away instead of waiting for the next 20 s poll
      if (auth.isLoggedIn) useNotificationsStore().fetchNow()
    }
    else if (msg.type === 'NAVIGATE' && typeof msg.url === 'string' && msg.url.startsWith('/') && !msg.url.startsWith('//')) {
      if (auth.isLoggedIn) markOpened(Number(msg.id) || 0)
      navigateTo(msg.url)
    }
    else if (msg.type === 'PUSH_RESYNC' && auth.isLoggedIn) {
      push.sync() // the browser rotated the subscription
    }
  })
})
