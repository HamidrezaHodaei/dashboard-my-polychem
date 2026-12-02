// The portal is a SPA: every page except /login needs a signed-in customer (a token in localStorage).
// The token itself is verified by the backend on every API call; an expired/invalid one ends up on /login via
// the 401 handling of the pages.
export default defineNuxtRouteMiddleware((to) => {
  if (import.meta.server) return
  const signedIn = !!localStorage.getItem('client_token')
  if (to.path === '/login') return signedIn ? navigateTo('/') : undefined
  if (!signedIn) return navigateTo('/login')
})
