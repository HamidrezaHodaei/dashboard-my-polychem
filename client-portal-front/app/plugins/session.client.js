// Silent token renewal. The pages (kept exactly as designed) call fetch()/axios directly with the access token;
// when the backend answers 401 this plugin trades the refresh token for a new access token once and repeats the
// request, so a customer is not thrown to the login page every time the access token expires.
import axios from 'axios'

export default defineNuxtPlugin(() => {
  const base = useRuntimeConfig().public.apiBase
  const originalFetch = window.fetch.bind(window)
  let inflight = null

  const isAuthCall = (url) => url.includes('/client/login') || url.includes('/client/refresh')
  const isApi = (url) => typeof url === 'string' && url.startsWith(base)

  function refresh() {
    if (!inflight) {
      inflight = (async () => {
        const refreshToken = localStorage.getItem('client_refresh_token')
        if (!refreshToken) return false
        try {
          const res = await originalFetch(`${base}/client/refresh`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ refresh_token: refreshToken }),
          })
          if (!res.ok) return false
          const data = await res.json()
          if (!data.access_token) return false
          localStorage.setItem('client_token', data.access_token)
          if (data.refresh_token) localStorage.setItem('client_refresh_token', data.refresh_token)
          return true
        }
        catch {
          return false
        }
      })().finally(() => { inflight = null })
    }
    return inflight
  }

  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input?.url
    let res = await originalFetch(input, init)
    if (res.status === 401 && isApi(url) && !isAuthCall(url) && await refresh()) {
      const headers = new Headers(init.headers || {})
      headers.set('Authorization', `Bearer ${getToken()}`)
      res = await originalFetch(input, { ...init, headers })
    }
    return res
  }

  axios.interceptors.response.use(
    response => response,
    async (error) => {
      const config = error.config
      const url = config?.url || ''
      if (error.response?.status === 401 && config && !config._retried && isApi(url) && !isAuthCall(url) && await refresh()) {
        config._retried = true
        config.headers.Authorization = `Bearer ${getToken()}`
        return axios(config)
      }
      throw error
    },
  )
})
