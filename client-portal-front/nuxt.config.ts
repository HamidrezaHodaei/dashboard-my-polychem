// https://nuxt.com/docs/api/configuration/nuxt-config
// Customer portal -- portal.polychemmb.com. Independent Nuxt 4 SPA that talks to the shared Polychem backend
// (apimy.polychemmb.com). Built with `nuxt generate` and uploaded as static files (shared cPanel hosting).
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  future: { compatibilityVersion: 4 },
  // Everything behind the login lives in the browser (token in localStorage), exactly like the original pages.
  ssr: false,
  devtools: { enabled: false },
  modules: ['@nuxtjs/tailwindcss'],
  css: ['~/assets/css/fonts.css', '~/assets/css/mobile.css'],
  app: {
    head: {
      htmlAttrs: { lang: 'fa', dir: 'rtl' },
      title: 'پرتال مشتریان پلیکم',
      meta: [
        // viewport-fit=cover      -> env(safe-area-inset-*) works (notch / home indicator)
        // interactive-widget      -> the layout shrinks when the on-screen keyboard opens (Chrome Android)
        // (zoom is NOT disabled: pinch zoom stays available for accessibility)
        { name: 'viewport', content: 'width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content' },
        { name: 'theme-color', content: '#1c1d20' },
        { name: 'color-scheme', content: 'light' },
        // installed-app behaviour on iOS / Android
        { name: 'mobile-web-app-capable', content: 'yes' },
        { name: 'apple-mobile-web-app-capable', content: 'yes' },
        { name: 'apple-mobile-web-app-status-bar-style', content: 'black' },
        { name: 'apple-mobile-web-app-title', content: 'پلیکم' },
        { name: 'application-name', content: 'پلیکم' },
        { name: 'format-detection', content: 'telephone=no' },
      ],
      link: [
        { rel: 'icon', href: '/favicon.ico' },
        { rel: 'manifest', href: '/manifest.webmanifest' },
        { rel: 'apple-touch-icon', href: '/icons/apple-touch-icon.png' },
      ],
    },
  },
  runtimeConfig: {
    public: {
      // override at build time: NUXT_PUBLIC_API_BASE=https://apimy.polychemmb.com/api
      apiBase: 'https://apimy.polychemmb.com/api',
      // the company website (the login page's «خانه / تماس با ما / فراموشی رمز» links)
      siteUrl: 'https://polychemmb.com',
      // the staff panel (the login page's «پنل ادمین» link)
      staffUrl: 'https://myportal.polychemmb.com',
    },
  },
  // old addresses of the pages when they lived inside the company website
  routeRules: {
    '/clientarea': { redirect: '/' },
    '/clientarea/login': { redirect: '/login' },
    '/client/login': { redirect: '/login' },
  },
})
