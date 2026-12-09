/*
 * Polychem customer portal -- service worker.
 *
 * Deliberately small and conservative, because the portal shows private customer data:
 *   - It only caches PUBLIC, same-origin static files: the hashed build files (/_nuxt/*), fonts, icons, images and
 *     the offline page.
 *   - It never caches, or even looks at, the API (another origin: apimy.polychemmb.com), login/refresh calls,
 *     uploads, profile pictures, or any HTML page. Tokens, orders, tickets and profiles are therefore never
 *     available offline.
 *   - A page navigation always goes to the network; only if the network is down does the visitor get /offline.html.
 *
 * Bump VERSION to drop the old cache on the next deploy.
 */
const VERSION = 'v1'
const STATIC_CACHE = `portal-static-${VERSION}`
const OFFLINE_URL = '/offline.html'
const PRECACHE = [OFFLINE_URL, '/icons/icon-192.png', '/icons/icon-512.png']

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(STATIC_CACHE).then(cache => cache.addAll(PRECACHE)).then(() => self.skipWaiting()),
  )
})

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then(keys => Promise.all(
        keys.filter(k => k.startsWith('portal-static-') && k !== STATIC_CACHE).map(k => caches.delete(k)),
      ))
      .then(() => self.clients.claim()),
  )
})

const isCacheable = (url) =>
  url.pathname.startsWith('/_nuxt/')
  || url.pathname.startsWith('/fonts/')
  || url.pathname.startsWith('/icons/')
  || /\.(?:png|webp|jpe?g|svg|ico|woff2?)$/i.test(url.pathname)

self.addEventListener('fetch', (event) => {
  const request = event.request
  if (request.method !== 'GET') return

  const url = new URL(request.url)
  if (url.origin !== self.location.origin) return // API, avatars, third parties: not ours to cache

  // Pages: network only, offline page as the fallback (HTML is never stored)
  if (request.mode === 'navigate') {
    event.respondWith(fetch(request).catch(() => caches.match(OFFLINE_URL)))
    return
  }

  // Nuxt's update-check files must always be fresh
  if (url.pathname.startsWith('/_nuxt/builds/')) return
  if (!isCacheable(url)) return

  // Hashed build files never change -> cache first. Everything else static -> stale-while-revalidate.
  const immutable = url.pathname.startsWith('/_nuxt/')
  event.respondWith(
    caches.open(STATIC_CACHE).then(async (cache) => {
      const cached = await cache.match(request)
      if (cached && immutable) return cached
      const network = fetch(request)
        .then((response) => {
          const type = response.headers.get('content-type') || ''
          // the cPanel SPA fallback answers missing files with index.html -- never store that
          if (response.ok && response.type === 'basic' && !type.includes('text/html')) cache.put(request, response.clone())
          return response
        })
        .catch(() => cached)
      return cached || network
    }),
  )
})
