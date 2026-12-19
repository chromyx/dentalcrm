# Website now, kartela.al later (written 2026-12-13)

The owner has a company (NIPT), a bank account and an accountant, and has written to AKEP for `kartela.al`. Until the
domain arrives, everything runs on the free **sslip.io** addresses of DREAM's server (`2.28.204.105`). When the domain
is there, part C moves everything in one evening. Nothing in the code has to change for the move.

| What | Now (sslip.io) | After the domain |
|---|---|---|
| Website | `https://kartela.2.28.204.105.sslip.io` | `https://kartela.al` (+ `www`) |
| DREAM's CRM | `https://dentalcrm.2.28.204.105.sslip.io` | `https://dream.kartela.al` (old address kept for printed QR codes) |
| Coolify | `https://coolify.2.28.204.105.sslip.io` | optional `https://coolify.kartela.al` |
| Demo | — | `https://demo.kartela.al` |

---

## A. The website on the server — ✅ live 2026-12-13 (Coolify `kartela-website`, project dentalcrm-db)

The website is `website/index.html`; `website/Dockerfile` serves it with a tiny web server (nginx).

1. ✅ (2026-12-13) The footer shows **Denilda Turhani · NIPT M11524019A · Rruga e Kavajës, Tiranë** (`window.KARTELA`
   **2026-12-19 (owner): company name, NIPT and address taken off the website**; contact e-mail kartelamail@gmail.com.
   at the top of `website/index.html`); prices €39 / €79 a month **pa TVSH** (Kartela's invoices carry no VAT).
2. **Coolify** → your project → **+ New** → **Private Repository (with GitHub App)** → `chromyx/dentalcrm`,
   branch **main**.
3. **Build Pack: Dockerfile**. **Base Directory: `/website`**. **Ports Exposes: `80`**. Continue.
4. **Domains:** `https://kartela.2.28.204.105.sslip.io` → Save → **Deploy**. HTTPS comes by itself (like Coolify's own
   address). Optional: **Watch Paths** `website/**`, so the website rebuilds only when the website changes.
5. Open the address on the phone and the computer: the "Kërko një demo" form opens WhatsApp with the message written.

## B. Switch on the control page — ✅ 2026-12-13 (`KARTELA_OPERATOR=true` on dentalcrm-app) — PLAN_TO_SELL 5.2 / 5.3

From now on the paid-until date is set **on a page**, not in Coolify, and you see every clinic on one page.

1. Coolify → **DREAM's CRM** → Environment Variables: add `KARTELA_OPERATOR` = `true` (only on DREAM's copy: it holds
   the page). **Redeploy**.
2. DREAM's CRM → **Settings → Kartela clinics**: the first card is **This copy** (DREAM itself, no key needed): its
   health, last 4 weeks and "No paid-until date: never paused" (DREAM never pauses until you give it a date).
3. Every new clinic: `new_clinic` writes its own `KARTELA_CONTROL_KEY` into `clinics/<name>.env`; on this page press
   **Add a clinic** with its name, address and that key (its checklist, step 11, says so). **When a clinic pays:** this page → its date → **Set the date**. No Redeploy.
   `PAID_UNTIL` in Coolify still works as a fallback, but a date set on this page wins.

**Note (2026-12-13):** a Coolify variable reaches the program only if `docker-compose.prod.yml` lists it. Since
`ee296e6` it lists the optional ones too (`EMAIL_URL`, `DEVELOPER_*`, `PAID_UNTIL`, `PAID_GRACE_DAYS`, `KARTELA_*`,
`DEMO_*`); before that, those typed in Coolify were ignored. A new setting in `config/settings` must be added there.

## C. When kartela.al arrives (one evening)

1. **Cloudflare** (free plan) → Add a site → `kartela.al` → at the registrar (AKEP's registrar form) put Cloudflare's
   two name servers. Wait until Cloudflare says **Active**.
2. **DNS records** (all "DNS only", grey cloud):
   - `kartela.al` → A → `2.28.204.105` and `www` → CNAME → `kartela.al` (the website, on DREAM's server as in A)
   - `dream` → A → `2.28.204.105`
   - `coolify` → A → `2.28.204.105` (optional)
   - later, when the shared clinics server exists: `*` → A → its IP (`KARTELA_RUNDOWN.md` §2, §6)
3. **Website:** Coolify → the website → Domains: `https://kartela.al,https://www.kartela.al` (keep the sslip one too
   for a week) → Redeploy.
4. **DREAM's CRM:** `KARTELA_RUNDOWN.md` §3a, steps 2–7 (add `https://dream.kartela.al:8000` next to the old domain;
   add it to `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS`, keeping the old values; Redeploy; Google Calendar
   redirect; phones; UptimeRobot).
5. **Control page:** nothing to do (DREAM is "This copy"); other clinics already live at `<name>.kartela.al`.
6. **Coolify's own address** (optional): Coolify → Settings → Instance's Domain → `https://coolify.kartela.al`.
7. **E-mail** (optional, free): Cloudflare → Email Routing → `info@kartela.al` → your Gmail. Then put it in the
   website (`email` in `window.KARTELA`) and in `DEVELOPER_EMAIL` on each copy.
8. Tell Claude "the domain is live": the docs switch from sslip to kartela.al (`DEPLOY.md`, `CLAUDE.md`).

## D. With the company in place

- **Terms + data processing agreement:** drafts in `docs/legal/` (Albanian), Kartela's side filled (Denilda Turhani,
  NIPT M11524019A, pa TVSH). Still to fill: the building number on Rruga e Kavajës, IBAN and bank, the e-mail, then
  each clinic's own details; a lawyer reads them once. DREAM signs them first, as customer no. 1.
- **Invoices to clinics:** your accountant issues them (fiscal). When one is paid: the control page (B) → Set the date.
- **VAT:** Kartela's invoices carry no VAT (owner, 2026-12-13): "pa TVSH" on the website and in the terms, 2.1.
