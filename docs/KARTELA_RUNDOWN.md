# Kartela — the full rundown (written 2026-12-12)

Everything in one place for the owner: what Kartela is as a business, how a clinic gets it, how we charge, how a new
clinic is added, and what is still left. Plain words; the technical steps link to the files that have the details.

**Decisions taken here (owner: "use anything"):** DREAM Dental is the pilot and is treated like customer no. 1;
every clinic lives at `<name>.kartela.al`, DREAM at **dream.kartela.al**. Change any of them in `OWNER_LIST.md` D.

---

## 1. The picture in one minute

- **Kartela is one program; every clinic gets its own copy of it.** A copy = the program + its own database + its own
  photo storage + its own encrypted backups. One clinic's patients never sit next to another's (privacy law, and
  simpler to explain to a clinic).
- **Every copy has its own address:** `dream.kartela.al`, `smile.kartela.al`, … The website that sells it is
  `kartela.al`, the demo is `demo.kartela.al`.
- **You run all copies from one control panel (Coolify)**, on servers you rent at Hetzner (Germany, EU). One change in
  the code reaches every copy when you press Redeploy (or by itself with Auto Deploy).
- **A clinic pays you every month.** Each copy knows only one date: "paid until". Before it, everything works; 7 days
  before, the clinic's Owner sees a reminder; 14 days after, the copy becomes read-only until they pay (nothing is ever
  deleted).
- **DREAM is customer no. 1:** it moves to `dream.kartela.al`, is the pilot (playbook `PILOT.md`), and gets the same
  agreement and invoice as everyone else, so every step is tried on DREAM before a stranger sees it.

---

## 2. The addresses (domain)

| Address | What | Where it runs |
|---|---|---|
| `kartela.al` (and `www.kartela.al`) | The selling website (`website/index.html`) | Cloudflare Pages, free |
| `demo.kartela.al` | Demo copy with made-up patients, reset every night | Shared clinics server |
| `dream.kartela.al` | DREAM's copy | DREAM's current server |
| `<clinic>.kartela.al` | Each new clinic | Shared clinics server (or its own) |
| `coolify.kartela.al` | Your control panel (optional, nicer than today's sslip.io address) | DREAM's current server |

**How to get it (once, about 1 hour + waiting):**
1. **Check and buy `kartela.al`** from a registrar of `.al` domains (a yearly fee). If it is taken, pick another name
   now (e.g. `kartela.app`) and replace `kartela.al` everywhere below; `new_clinic` uses it as `KARTELA_DOMAIN`.
2. **Put the domain on Cloudflare** (free plan): add the site, then at the registrar change the name servers to the two
   Cloudflare gives you. Wait until Cloudflare says "Active" (minutes to a day).
3. **DNS records at Cloudflare** (all "DNS only", grey cloud, so the free HTTPS certificates work):
   - `dream` → A → DREAM's server IP (`2.28.204.105` today)
   - `*` → A → the clinics server IP (once it exists). The `*` (wildcard) means every new clinic's address works at once,
     with no DNS step per clinic.
   - `kartela.al` and `www` → set by Cloudflare Pages when you connect the website.
4. HTTPS needs nothing: Coolify gets a free certificate for each address by itself.

---

## 3. DREAM as customer no. 1

### 3a. Move DREAM to dream.kartela.al (30 minutes, evening)
1. DNS record `dream` → DREAM's server (section 2).
2. Coolify → DREAM's CRM → service **web** → Domains: add `https://dream.kartela.al:8000` **next to** today's address
   (comma between them). **Keep the old address working**: every receipt already printed has a QR code with it.
3. Coolify → Environment variables: add `dream.kartela.al` to `DJANGO_ALLOWED_HOSTS` and
   `https://dream.kartela.al` to `DJANGO_CSRF_TRUSTED_ORIGINS` (keep the old values too, comma-separated). Redeploy.
4. Open `https://dream.kartela.al`, log in, print one receipt: its QR now carries the new address.
5. **Google Calendar** (if connected): in Google Cloud add the redirect `https://dream.kartela.al/settings/google/callback/`;
   the phone calendar links keep working on the old address, re-subscribe when convenient.
6. Staff: add the new address to the phone home screen (open it, Share → Add to Home Screen).
7. UptimeRobot: watch `https://dream.kartela.al/health/`.

### 3b. DREAM as the pilot (the coming month)
Follow `PILOT.md` with DREAM: every Friday look at **Settings → Usage** and **Settings → Notes to Kartela**, send the
fix list to Claude, write the changes in What's new. Set `DEVELOPER_EMAIL` + `EMAIL_URL` on DREAM's copy so the notes
reach you by e-mail.

### 3c. DREAM signs like a customer (when the company exists)
DREAM signs the same terms + data processing agreement, gets a monthly invoice (at whatever price you agree with
DREAM, even €0 on paper) and a `PAID_UNTIL` date. That way the reminder, the grace period and the invoice routine are
tested on DREAM first. Until then DREAM has no `PAID_UNTIL` and never pauses.

---

## 4. How a clinic buys Kartela (the protocol)

| Step | Who | What | Result |
|---|---|---|---|
| 1. Contact | You | Call/WhatsApp, or the website form (opens your WhatsApp). Ask for 15 minutes, not a sale. | A demo date |
| 2. Demo | You | On `demo.kartela.al` (never DREAM's real patients), 15–20 min, they press the buttons (`HOW_TO_SELL.md` §4). | "We want to try it" |
| 3. Free month | You + Claude | New copy `<clinic>.kartela.al` (section 6), their patients imported, one training at the clinic. No `PAID_UNTIL` yet. | They work in it |
| 4. Weekly check | You | `PILOT.md`: Usage + Notes to Kartela every week; fixes go to Claude. | Problems solved during the month |
| 5. Agreement | Clinic signs | **Terms of use + data processing agreement** (they own their data; you process it for them; EU servers; backups; what happens when they leave). Price, start date, monthly or yearly. | Signed paper/PDF |
| 6. First invoice | You (company) | Setup fee (free for the first 10) + first month or year, paid in advance. | Invoice sent |
| 7. Paid | Clinic | Bank transfer to the company account. | Money in |
| 8. Switch on | You | DREAM's CRM → Settings → **Kartela clinics** → that clinic → Paid until = last day paid (e.g. `28.02.2027`) → Set the date (no Redeploy; `DOMAIN_AND_WEBSITE.md` B). | Copy runs until that date |
| 9. Every month | You | Section 5. | |

**The clinic needs from you:** the agreement, the invoice, the Owner login, the **backup key** (in their password
manager: without it their backups cannot be opened), your WhatsApp for support.
**You need from the clinic:** company name, NIPT, address, the person who signs, logo, price list, doctors, their
patient list (Excel, or an export of their old program), who uses which login.

---

## 5. How we charge

### The prices (the website's today; confirm them, `OWNER_LIST.md` D1)
| Package | Price | For |
|---|---|---|
| **Kartela Klinika** | €39 / month | Local clinic: patients, tooth chart, appointments, receipts, doctors' money, backups |
| **Kartela + International** | €79 / month | + Meta leads, preventivi in Italian and euro, travel, campaigns |
| Setup | €0 for the first 10 clinics, later €100–200 once | Their copy, import, training |
| Yearly | 10 × the monthly price (2 months free) | |

**Founding offer:** the first 10 clinics keep their price for 2 years.

### The money routine
- **Paid in advance**, monthly or yearly, by **bank transfer** to the company's account (the normal way between
  Albanian businesses), or **by card / PayPal** (since 2026-12-19: "Pay by card or PayPal" in the "How to pay"
  window opens the PayPal payment link of the clinic's monthly price, set by `KARTELA_PAYPAL`; fee 4.69% + €0.35
  from the EU, 3.4% + fixed fee from Albania, 536 lek per withdrawal to an Albanian bank). A PayPal payment still
  means setting the paid-until date by hand.
- **Every invoice comes from your company and must be fiscalized** like any Albanian business invoice. Your accountant
  or an invoicing program does this; it is not inside Kartela (decision 2026-12-12). Ask the accountant about VAT on
  software sold to clinics.
- **The 1st of each month:** send the invoices for the coming month (or year). Due within 14 days.
- **When a payment arrives:** Settings → Kartela clinics (on DREAM's copy) → that clinic → the last day now paid →
  Set the date (1 minute, no Redeploy). `PAID_UNTIL` in Coolify still works as a fallback.

### What the clinic sees if they do not pay (example: paid until 31 March)
| Date | What happens |
|---|---|
| until 24 March | Nothing, everything works |
| 24–31 March | The clinic's Owner sees "The Kartela subscription runs until 31.03: please renew it" on every page |
| 1–14 April (grace) | Owner and Admins see on every page: "on 14.04 this copy will be paused" |
| from 15 April | **Paused:** they can read and download everything, but not save. "Note to Kartela" still works. |
| They pay | You set the new date on Kartela clinics: everything works again at once |
| They leave | They download everything (Settings → Data and exports); after the period in the agreement you delete the copy, its buckets and backups |

### What one clinic costs you
| On its own server (CX23, 4 GB) | On a shared server (about 6 clinics on a CX33, 8 GB) |
|---|---|
| ≈ €7.20 / month | ≈ €1.80 / month each, + photos (cents) |

Example with 10 clinics on the Klinika price: income €390/month, servers ≈ €22–35/month (two CX33 + DREAM's server;
DREAM's CPX22 costs €24 today, €11 as a CX33). Real numbers and the measured memory: `COSTS.md` (2026-12-17).
Your real cost is support time: answer on WhatsApp within the working day.

---

## 6. Adding a new clinic (about an hour; details `NEW_CLINIC.md`, `DEPLOY.md`)

**Before the first clinic, once:** rent a second Hetzner server "kartela-1" (8 GB), add it to your Coolify as a
**server** (Coolify → Servers → Add), and point `*.kartela.al` to it (section 2). DREAM stays where it is.

**For each clinic** (example: Smile Dental, short name `smile`):
1. **On your PC**, in the project folder with Docker running:
   ```
   docker compose exec web python manage.py new_clinic smile --owner arben --name "Smile Dental"
   ```
   It writes `clinics/smile.env` (every setting with **new** secret and backup keys, address `smile.kartela.al`) and
   `clinics/smile.md` (this checklist with their names). Keep both out of chats; the keys go to your password manager.
2. **Storage:** Cloudflare R2 → new bucket `smile-private` + its own key; Backblaze → new bucket `smile-backups` + its
   own key. Paste the keys into `smile.env` where it says FILL-IN.
3. **Coolify** → New project "smile" on server kartela-1 → PostgreSQL + Redis → the CRM from GitHub (`chromyx/dentalcrm`,
   branch `main`), paste `smile.env` into Environment variables, domain `https://smile.kartela.al:8000` → Deploy.
4. **First login:** in Coolify → the CRM → Terminal (service web): `DJANGO_ADMIN_USERNAME=arben DJANGO_ADMIN_PASSWORD='a long passphrase' python manage.py ensure_admin` (`DEPLOY.md` Phase 4). Log in with it; Settings → **Getting started** shows what is
   left: clinic details, logo, doctors with codes, lek prices, users.
5. **Their patients:** Settings → Data → Import patients → "Download an empty Excel list" → they fill it (or send
   their old program's export) → Check the list → Import.
6. **Checks:** Settings → System check all green; Backups → "Test a restore now" OK; print one receipt.
7. **Hand over:** the Owner login and the backup key to the clinic owner; your WhatsApp for support.
8. Write the clinic in your pilot list (`PILOT.md`, bottom).

**Updates for all clinics:** Claude pushes to `main` → DREAM redeploys first → the others a day later.

---

## 7. Your routine once clinics pay

| When | What |
|---|---|
| Every day | WhatsApp/e-mail: notes from clinics; health e-mails at 08:00 if something is red |
| Every Friday (first 3 months of a clinic) | Settings → Usage and Notes to Kartela on their copy; fix list to Claude |
| 1st of the month | Invoices out; check who paid last month; on Kartela clinics, set the new date for those who paid |
| After each update | DREAM first, others the next day; one line in What's new |
| Every month | Backblaze/Hetzner/Cloudflare bills; one restore test per clinic (System check shows it) |

---

## 8. What is left, in order

### You (the owner) — `OWNER_LIST.md`
1. **The name and the domain:** check "Kartela" (trademark) and buy `kartela.al`; Cloudflare DNS (section 2).
2. **DREAM to dream.kartela.al** (section 3a), then the pilot month with DREAM (3b).
3. **Company (shpk) with NIPT and a bank account**, and an **accountant** (fiscal invoices, VAT). Without the company
   you cannot invoice, so pilots stay free until then.
4. **Prices confirmed** (section 5) and the website put online (Cloudflare Pages, drag the `website` folder).
5. **Terms + data processing agreement:** Claude drafts them in Albanian; a lawyer reads them once.
6. **Demo copy** `demo.kartela.al` (section 6 with `--demo`, then `load_local_demo`).
7. **Second server "kartela-1"** when the first outside clinic says yes.
8. Then: the first outside clinic through the protocol in section 4.

### Claude — `PLAN_TO_SELL.md` Stage 5 (5.1–5.4 ✅ 2026-12-13)
- ✅ Terms of use + data processing agreement drafts: `docs/legal/`.
- ✅ Paid-until and all clinics on one page: Settings → Kartela clinics (`DOMAIN_AND_WEBSITE.md` B).
- ✅ Website ready for the server until kartela.al (`DOMAIN_AND_WEBSITE.md` A).
- Next: the weekly fixes from DREAM's notes (4.6), the design pass, and the docs switch to kartela.al when it is live.

---

## 9. Words you will meet

| Word | Means |
|---|---|
| **Copy** | One clinic's own Kartela: program + database + storage + backups |
| **Hetzner** | The company whose computers (servers) you rent in Germany |
| **Coolify** | Your control panel on those servers: start, update, settings of every copy |
| **Redeploy** | Coolify button: restart a copy with the newest code and settings (1–2 minutes) |
| **Environment variable** | A setting of one copy, typed in Coolify (e.g. `PAID_UNTIL`, its address, its keys) |
| **DNS / A record** | The phone book of the internet: says which server answers `dream.kartela.al` |
| **Subdomain** | The part before the domain: `dream` in `dream.kartela.al` |
| **Cloudflare R2** | Where each clinic's photos and documents are stored (private) |
| **Backblaze B2** | Where each clinic's encrypted nightly backups are stored (another company, on purpose) |
| **Backup key** | The password that opens a clinic's backups. The clinic keeps it; lose it and the backups are useless |
| **Paid until** | The date a clinic has paid until (Settings → Kartela clinics; `PAID_UNTIL` in Coolify as a fallback); after it plus 14 days, the copy becomes read-only |
