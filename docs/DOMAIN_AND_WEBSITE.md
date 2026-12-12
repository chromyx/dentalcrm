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

## A. The website on the server, today (15 minutes, once)

The website is `website/index.html`; `website/Dockerfile` serves it with a tiny web server (nginx).

1. **Your company in the footer:** in `website/index.html`, near the top, the line `window.KARTELA = {...}`: fill
   `company` (e.g. `"Kartela sh.p.k."`), `nipt` and `address` (or send them to Claude). A business website shows them.
   Check the prices in the page (€39 / €79) while you are there.
2. **Coolify** → your project → **+ New** → **Private Repository (with GitHub App)** → `chromyx/dentalcrm`,
   branch **main**.
3. **Build Pack: Dockerfile**. **Base Directory: `/website`**. **Ports Exposes: `80`**. Continue.
4. **Domains:** `https://kartela.2.28.204.105.sslip.io` → Save → **Deploy**. HTTPS comes by itself (like Coolify's own
   address). Optional: **Watch Paths** `website/**`, so the website rebuilds only when the website changes.
5. Open the address on the phone and the computer: the "Kërko një demo" form opens WhatsApp with the message written.

## B. Switch on the control page (10 minutes, once) — PLAN_TO_SELL 5.2 / 5.3

From now on the paid-until date is set **on a page**, not in Coolify, and you see every clinic on one page.

1. Make a long random key on your PC (any password manager can make one, 40+ characters, letters and digits).
2. Coolify → **DREAM's CRM** → Environment Variables: add `KARTELA_CONTROL_KEY` = that key, and
   `KARTELA_OPERATOR` = `true` (only on DREAM's copy: it holds the page). **Redeploy**.
3. DREAM's CRM → **Settings → Kartela clinics** → Add a clinic: `DREAM Dental`,
   `https://dentalcrm.2.28.204.105.sslip.io`, the key from step 1. You now see DREAM's health, last 4 weeks and
   "No paid-until date: never paused" (DREAM never pauses until you give it a date).
4. Every new clinic: `new_clinic` writes its own `KARTELA_CONTROL_KEY` into `clinics/<name>.env`; add it here the same
   way (its checklist, step 11, says so). **When a clinic pays:** this page → its date → **Set the date**. No Redeploy.
   `PAID_UNTIL` in Coolify still works as a fallback, but a date set on this page wins.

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
5. **Control page:** Settings → Kartela clinics → remove DREAM's old line and add it again with
   `https://dream.kartela.al` and the same key.
6. **Coolify's own address** (optional): Coolify → Settings → Instance's Domain → `https://coolify.kartela.al`.
7. **E-mail** (optional, free): Cloudflare → Email Routing → `info@kartela.al` → your Gmail. Then put it in the
   website (`email` in `window.KARTELA`) and in `DEVELOPER_EMAIL` on each copy.
8. Tell Claude "the domain is live": the docs switch from sslip to kartela.al (`DEPLOY.md`, `CLAUDE.md`).

## D. With the company in place

- **Terms + data processing agreement:** drafts in `docs/legal/` (Albanian). Fill the [BRACKETS] (company, NIPT,
  IBAN, the clinic) and have a lawyer read them once. DREAM signs them first, as customer no. 1.
- **Invoices to clinics:** your accountant issues them (fiscal). When one is paid: the control page (B) → Set the date.
- **VAT:** ask the accountant whether Kartela's invoices carry VAT (then add "+ TVSH" to the prices on the website and
  in the terms, 2.1).
