// https://nuxt.com/docs/api/configuration/nuxt-config
// Customer portal -- portal.polychemmb.com. Independent Nuxt 4 SPA that talks to the shared Polychem backend
// (apimy.polychemmb.com). Built with `nuxt generate` and uploaded as static files (shared cPanel hosting).
export default defineNuxtConfig({
  compatibilityDate: '2025-07-15',
  future: { compatibilityVersion: 4 },
  // Everything behind the login lives in the browser (token in localStorage), exactly like the original pages.
  ssr: false,
  devtools: { enabled: false },
  modules: ['@nuxtjs/tailwindcss', '@nuxtjs/google-fonts'],
  // fallback behind IRANYekan -- identical to the staff dashboard (the font files are downloaded at build time)
  googleFonts: { families: { Vazirmatn: [400, 500, 600, 700] }, display: 'swap', download: true },
  css: ['~/assets/css/fonts.css'],
  app: {
    head: {
      htmlAttrs: { lang: 'fa', dir: 'rtl' },
      title: 'پرتال مشتریان پلیکم',
      meta: [{ name: 'viewport', content: 'width=device-width, initial-scale=1' }],
      link: [{ rel: 'icon', href: '/favicon.ico' }],
    },
  },
  runtimeConfig: {
    public: {
      // override at build time: NUXT_PUBLIC_API_BASE=https://apimy.polychemmb.com/api
      apiBase: 'http://localhost:5000/api',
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
