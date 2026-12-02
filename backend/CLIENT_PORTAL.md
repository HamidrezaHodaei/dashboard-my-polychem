# Customer portal (portal.polychemmb.com) — backend integration

Shared backend `apimy.polychemmb.com` serves two independent frontends:

| Frontend | Domain | API prefix | Authentication |
|---|---|---|---|
| Staff panel | myportal.polychemmb.com | `/api/*`, `/api/portal-admin/*` | staff JWT (`sub` = user id) + `portal.*` permissions |
| Customer portal | portal.polychemmb.com | `/api/client/*` | customer JWT (`sub` = `c:<account id>`, `scope=customer`) |

Module: `app/modules/client_portal/` · migration `a1c4e7b2d9f3_customer_portal` · tests `tests/modules/client_portal/`.

## Data model (no duplicated customer table)
* The company is the existing customer bank row (`customers`). `portal_accounts.customer_id` → `customers.id`; several accounts per company.
* A customer without a portal simply has no `portal_accounts` row. Staff create the login from «مدیریت پرتال مشتریان».
* Company data shown in the portal (name, addresses, economic code) is read from `customers`; the portal cannot change it (a changed value is refused with a message pointing to the ticket system).
* Prices: `portal_price_categories`, `portal_products`, `portal_weight_brackets`, `portal_packaging_types`, `portal_payment_terms`, `portal_settings`; per-customer special prices: `portal_customer_prices`.
* Orders: `portal_orders` (+ `portal_order_files`); tickets: `portal_tickets`, `portal_ticket_messages`, `portal_ticket_files`.
* Logins/activity: `portal_activity_logs`; sessions: `portal_refresh_tokens` (hashed, rotated).
* The old standalone `clients` / `admins` tables are not used any more.

## Security rules
* Separate authentication: a staff token is rejected on `/api/client/*` and a customer token is rejected on every staff route (different `sub` format, checked on both sides).
* Every customer query is filtered by `g.portal_customer_id`, which is read from the account row on each request (never from the request). Another company's order/ticket/file answers 404.
* Account or company disabled/deleted → the existing access token stops working immediately. 5 wrong passwords lock the account for 15 minutes; one message for every login failure.
* Order totals are computed on the server from the price list; amounts sent by the browser are ignored.
* Uploads: extension allow-list + magic-byte check, random on-disk names, served as attachments with `nosniff`.

## Permissions (matrix rows «Customer Portal - …», all non-delegable, granted to `admin` by the migration)
`portal.customer.read` (list customers, stats) · `portal.account.read|create|update|delete` (accounts, passwords, activation, access level, activity log) · `portal.price.read|create|update|delete` (price list, special prices, delivery cost) · `portal.order.read|update` (view, status, proforma upload, driver data) · `portal.ticket.read|update` (view, reply, status).
`create/delete` of `portal.customer`, `create/delete` of `portal.order|ticket` exist because the matrix manages the four CRUD actions for every row, but nothing checks them.

## Customer access levels
`VIEWER` – price list only · `ORDERER` – price list, orders, tickets (set per account by staff).

## Deploy
1. Upload the changed backend files, `flask db upgrade` (creates the `portal_*` tables and the 20 permissions).
2. Add `https://portal.polychemmb.com` to `CORS_ORIGINS` in the backend `.env` and restart the Passenger app.
3. Staff: Customer Portal → Prices (create categories/products/packaging/payment terms) → Customers (create accounts).
4. Build and upload the Nuxt portal (see its README).
