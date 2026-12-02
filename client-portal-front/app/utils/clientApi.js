// Small helpers shared by the portal pages (auto-imported by Nuxt). The portal is a pure SPA (ssr: false),
// so localStorage is always available when these run.

/** Base URL of the shared Polychem backend, e.g. https://apimy.polychemmb.com/api */
export const apiBase = () => useRuntimeConfig().public.apiBase

export const getToken = () => localStorage.getItem('client_token') || ''

/** Forget the signed-in customer (token, refresh token and cached profile). */
export const clearSession = () => {
  localStorage.removeItem('client_token')
  localStorage.removeItem('client_refresh_token')
  localStorage.removeItem('client_user')
}
