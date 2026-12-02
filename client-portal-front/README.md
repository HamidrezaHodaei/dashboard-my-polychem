# Polychem customer portal (portal.polychemmb.com)

Standalone **Nuxt 4** SPA (`ssr: false`, Tailwind 3 via `@nuxtjs/tailwindcss`). Pages, templates, styles and texts are the original ones; only the `<script>` parts were adapted (API address, token handling, routes).

```
app/pages/index.vue            dashboard (tabs: داشبورد / ثبت سفارش / سفارشات / تیکت / تنظیمات)
app/pages/login.vue            login
app/components/portal/*.vue    Orders, PriceList, Tickets, Settings (the dashboard tabs)
app/utils/clientApi.js         apiBase(), getToken(), clearSession()
app/plugins/session.client.js  silent refresh of the access token on 401 (fetch + axios)
app/middleware/auth.global.js  everything except /login needs a signed-in customer
```
Old addresses `/clientarea`, `/clientarea/login`, `/client/login` redirect to `/` and `/login`.

## Build & deploy (shared cPanel hosting)
```
cp .env.example .env      # check the three addresses
npm install
npm run generate          # static files in .output/public
```
Upload the content of `.output/public` to the document root of `portal.polychemmb.com` (the `.htaccess` SPA fallback is included).
The backend must list `https://portal.polychemmb.com` in `CORS_ORIGINS`.

## Files that are NOT in the archive you sent — copy them into `public/`
The original pages reference these; without them the look differs from the current portal:
* `public/login.webp`, `public/polychem wall B.png`, `public/english logo W1.png`, `public/Product/index/Rafcolor-1.webp`, `public/favicon.ico`
* IRANYekan font files in `public/fonts/` named `IRANYekan-Regular|Medium|Bold.woff2` (see `app/assets/css/fonts.css`)
* If the old site's `tailwind.config` had custom colors/fonts/plugins, copy them to `tailwind.config.js` (all classes seen in the six pages are stock Tailwind 3 utilities).
