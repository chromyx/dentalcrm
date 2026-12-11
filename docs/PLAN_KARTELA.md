# Plan — Kartela, the product (2026-12-11)

**Kartela** is the name of the product we sell to dental clinics. Today's "Dream Dental CRM" becomes Kartela, and
**DREAM DENTAL CLINIC becomes its first clinic**. One program and one codebase serve every clinic, and each clinic
uses it under its own name and logo.

This plan comes from the analysis of 2026-12-11 (competitors, architecture, hosting, prices, roadmap). The owner
approved all of it the same day. Server tasks for the owner: [`HETZNER_KARTELA.md`](HETZNER_KARTELA.md).

**Order of work:**
- **Part 1: foundation.** The fixes that make a Kartela base app, safe for many clinics. Nothing is sold before it is done.
- **Part 2: improvements.** In waves, matching the clinics we gain.
- **Part 3: selling.**
- **Part 4: fiscalization.** Later, built by us.

---

## Decisions of 2026-12-11 (owner)

| # | Decision |
|---|---|
| 1 | **Name: Kartela.** Not "Dream Dental CRM". The trademark check and the domain are still to do (owner, see "What the owner does"). |
| 2 | **One shared system for every clinic**, with each clinic's data in **its own PostgreSQL schema**, on its own sub-address (`emri.kartela.al`). This replaces the decision of 2026-10-26 ("one copy per clinic", [`NEW_CLINIC.md`](NEW_CLINIC.md)). A dedicated server stays available as an extra for a large clinic. |
| 3 | **Fiscalization: we build it ourselves, later.** It is left out of the first version. Until then the fiscal invoice stays with the clinic's current fiscal system, and Kartela says so plainly. Licence costs are researched in Part 4. |
| 4 | **The owner sells Kartela personally.** To invoice clinics, the owner needs a NIPT; the accountant chooses the form (see "What the owner does"). |
| 5 | **Prices by clinic size** (table below). Every plan has every clinical feature. Dental tourism is an add-on. Reception and assistant logins are free. |
| 6 | **The pitch offer of 2026-12-01 is retired:** €49 → €99 a month, with a private server per clinic. Chapters 5 and 7 of the pitch video must be redone before it is shown (see Part 3). |

### Prices (decided 2026-12-11; exact amounts confirmed again before the first sale)

| Plan | For | ALL / month | ≈ € (90.10) |
|---|---|---|---|
| **Start** | 1–2 doctors | 2,490 | €27.6 |
| **Klinikë** | 3–5 doctors | 4,490 | €49.8 |
| **Grup** | 6+ doctors or 2+ locations | 7,990 | €88.7 |
| **Turizëm Dentar** (add-on to any plan) | Meta leads, preventivi IT/EN/ES, travel, campaign return | +9,990 | +€110.9 |

- **Free:** reception, assistant and doctor logins (no price per user).
- **Yearly payment:** 2 months free.
- **Trial:** 30 days, with the data import done for free.
- **Onboarding and data migration:** 15,000–30,000 ALL once. Waived for founding clinics and for yearly payment.
- **Premium support:** +2,000 ALL a month (phone/WhatsApp, a promised reply time).
- **Storage:** 50 GB included, then a price per GB.
- **SMS/WhatsApp messages:** cost + margin.
- **Founding clinics (the first 5):** their price stays the same for 24 months (proposal).
- **When fiscalization arrives:** prices go up 15–25% for **new** clinics.
- **VAT:** the accountant confirms whether these prices include VAT (clinics usually cannot reclaim it).

---

## Part 1 — Foundation: fixes and the Kartela base app (before any paying clinic)

### What the code is today (checked 2026-12-11)

These are why Part 1 exists:

- **No "clinic" in the database.** Five settings are single rows: `ClinicSettings`, Klinika settings, Meta, Google and the receipt counter (`pk=1`).
- **Some unique fields are unique across the whole database:**
  - preventiv reference;
  - receipt number `(year, seq)`;
  - names of doctors, tags and categories;
  - Meta `form_id`;
  - Google event key.
- **Roles are Django's `is_superuser` (Owner) and `is_staff` (Admin).** There is no role field on `User`. A superuser also opens Django's admin site.
- **About 357 database queries and 61 views** fetch records with no clinic filter.
- **Files** go into one bucket under flat folders (`documents/`, `people/photos/`).
- **Backups** are one dump of the whole database.
- **Background jobs** (Meta, Google, WhatsApp, exchange rate) run once for "the" clinic.
- **About 25 data migrations seed DREAM's own data:** doctors Eda/Bisera, the price list, warranty text and PDF, Google Maps link, campaign groups and €4 a lead, older leads, lead sources. With a schema per clinic, every new clinic would run them and receive DREAM's data.
- **"DREAM" / "Dream Dental" appears in about 15 places that are not migrations:**
  - default clinic name;
  - login page;
  - phone home-screen title;
  - Google calendar name;
  - export README;
  - error page;
  - system check;
  - Meta texts;
  - the backup file header `Not a DREAM DENTAL backup file` (`apps/backups/crypto.py`).
- **No e-mail sending is set up.** Invitations and password resets need it.

### The steps (in this order)

| Step | What | Done when |
|---|---|---|
| **KT0 Safety net** | All tests green. Back up DREAM and test the restore. Hetzner snapshot. Git tag `dream-single-clinic`. The work happens on a branch `kartela/foundation`, and DREAM keeps running on `main` until KT11. | Tag pushed; restore test OK |
| **KT1 Name and identity** | "Kartela" wherever the *program* speaks: page title, phone app name, login page, Google calendar name, export README, error pages, developer credit. The *clinic's* own name and logo stay on its own documents (PDFs, receipts). No "DREAM DENTAL CLINIC" default. **Backups keep reading old DREAM backup files** (the header check accepts both). | Searching the code for "Dream" finds only DREAM's own data and the old-backup check |
| **KT2 Clean base for a new clinic** | DREAM's seeded data leaves the migrations: data migrations become no-ops for new clinics, and one command `seed_dream` holds DREAM's own data. A new clinic starts with a neutral starter kit: journey stages, lead sources, an optional starter price list in SQ/EN/IT, empty doctors. DREAM-only habits become per-clinic settings, **off by default**: campaign groups with a fixed cost per lead (€4 IT), "spent before Kartela", Older leads, warranty PDF, the Italian/euro documents switch, the receipt series prefix. | A fresh clinic has no DREAM data; DREAM looks exactly as before |
| **KT3 Real roles** | A `role` field on each login: Owner / Admin / Staff (doctor codes as today). Every `is_superuser` / `is_staff` check moves to the role. `is_superuser` is kept only for **platform** people (us), and Django's admin site opens only on the platform address. | No clinic login reaches Django admin; role tests pass |
| **KT4a Spike (1–2 days)** | Try **django-tenants** on a copy with Django 5.2, psycopg 3, Celery, our audit recorder, private storage and WeasyPrint. **Stop/go:** if it fights us, the fallback is a `clinic` column on every table + PostgreSQL Row-Level Security. | Written result in this file; owner told |
| **KT4 One system, many clinics** | **Platform part** (public schema): Clinic, its sub-address, plan and trial dates, status (active / read-only / suspended), platform users, support-access log. **Clinic part** (one schema per clinic): every app of today, logins and history included. Login on the clinic's own address (`emri.kartela.al`), with cookies that never cross clinics. Cache keys and **background jobs per clinic** (the schedule loops over active clinics). **Files under `clinics/<id>/…`** (DREAM's existing files keep their paths). The receipt QR page and every PDF work inside the clinic's address. | Two clinics run side by side in tests and on a test server |
| **KT5 Isolation tests** | Automatic tests with two clinics. Every list, page, file download, export, PDF, QR page, search and background job is tried from clinic A with clinic B's ids, and must answer "not found". Part of every test run; nothing is released with one red. | Suite green; coverage list in this file |
| **KT6 Platform console (ours)** | **Clinic accounts:** create a clinic (name, sub-address, plan, trial end), invite its first Owner, read-only or suspend, a full clinic export (ZIP), deletion after notice. **Support access:** only when the clinic has turned on "allow support", with an end time. Every opening is recorded and **shown in the clinic's own History**. | A clinic can be opened from start to finish without a terminal |
| **KT7 Clinic onboarding** | The Settings → Getting started checklist becomes the first-day wizard: clinic details, logo, doctors (codes, shares), price list (starter or import), logins, patient import (exists). | A new clinic is ready in under 30 minutes |
| **KT8 Login security** | One login per person (no shared logins). Two-step login (authenticator app) **required for Owner and Admin**. Password reset and invitations by e-mail, through a transactional e-mail service (cost to choose). django-axes on every clinic address. | Tests pass; tried on a phone |
| **KT9 Backups and watching** | **Restore to any minute:** the database's change log (WAL) is copied to B2 continuously (WAL-G or pgBackRest), plus the nightly full copy. **Per-clinic copy every night** (`pg_dump` of its schema, encrypted). Weekly restore test of one clinic picked at random. **Sentry required; uptime checks** on the platform and a sample clinic address. **First load test (k6)** with realistic clinic days, to get a measured capacity instead of a guess. Replaces roadmap F3 and E1. | Restore of one clinic to a chosen minute tested; load-test numbers written here |
| **KT10 Legal and business (owner, in parallel)** | Terms of service, privacy policy and a data processing agreement (Albanian law 124/2024 on personal data, health data), our support-access rules. Simple Kartela page (kartela.al) with prices. Detail in "What the owner does". | Documents ready for the first contract |
| **KT11 DREAM moves onto Kartela** | On a quiet evening: freeze, final backup, Hetzner snapshot. DREAM's data moves into its own clinic schema. New address `dream.kartela.al` (the old address forwards). Checks, and a written way back (snapshot + backup). | DREAM works on Kartela; tests green; owner checks Klinika, preventivi, Finances |

**After KT11, the first outside clinic** can start its trial.

---

## Part 2 — Improvements (the product)

Ordered by customer value, effort and edge over competitors. **KP** = Kartela product step.

### Wave 1 — for the first 5 clinics

| Step | What | Why |
|---|---|---|
| KP1 Automatic reminders | Appointments and 3/6/12-month check-ups, sent by WhatsApp Cloud API with each clinic's **own** number (or SMS). The patient confirms or cancels from a link. Messages billed at cost + margin. The code from 2026-12-10 exists; it needs a number per clinic. | Fewer no-shows. DentaDiary, doktor.al and DentalSoft already have it |
| KP2 Full odontogram | FDI chart, adult and child, the state of each tooth over time (filled, crown, implant, missing…), linked to visits and "Treatments by tooth" | Every competitor shows one |
| KP3 Treatment plan from a preventiv | One tap from an accepted preventiv → plan with phases and progress (rest of B6) | Core for tourism and big cases |
| KP4 Import from DentalSoft / Excel | Patients, balances, appointments. Needs one real DentalSoft export to see its columns | Without it, a clinic does not switch |
| KP5 Search everywhere + Cmd+K | One box (or Ctrl/Cmd+K): patients, preventivi, receipts, actions ("+ Pacient i ri", "+ Takim") (B8) | Speed every minute of the day |
| KP6 "Dita ime" for doctors | The doctor's day: appointments, allergies in red, what is planned, who owes | What makes a doctor like opening it |

### Wave 2 — towards 25 clinics

| Step | What |
|---|---|
| KP7 Owner's reports | Income by doctor and by treatment, debts by age, no-shows, preventiv acceptance, new patients by source, month vs month |
| KP8 Laboratory | Lab orders: sent → back → late, lab, cost, linked to the patient and the visit |
| KP9 Preventiv link for the patient | A secret link like the receipt QR: the patient reads the preventiv, accepts it, sees the deposit and how to pay |
| KP10 Design pass | Look of Linear/Stripe: design tokens (type, spacing, colours), HTMX where a reload gets in the way (Calendar, Klinika, preventiv), empty pages that teach, Albanian written by people (today machine-made). Review every button with DREAM and remove what is unused |
| KP11 Self-signup trial and billing | A clinic opens its own trial on kartela.al. Plan, renewal date, reminders before the end, read-only after it. Invoices by the owner at first |

### Wave 3 — Turizëm Dentar add-on

| Step | What |
|---|---|
| KP12 Spanish and German documents | Preventiv, visit, receipt PDFs, terms and warranty. The interface stays SQ/EN/IT |
| KP13 Phased plan with travel dates | Visit 1 → healing 3–6 months → Visit 2, proposed dates for the trips |
| KP14 The patient's trip page | One secret page: dates, hotel, transfer, clinic address and map, contact, what to bring |
| KP15 Meta and Google for every clinic | Meta App Review and Business Verification (to read other clinics' lead forms); Google OAuth verification (Calendar). Needed before the first tourism clinic other than DREAM |
| KP16 WhatsApp inbox | Roadmap E4 (coexistence), through a partner or as a Meta Tech Provider; a cost per number |
| KP17 Conversion report | Campaign → lead → preventiv → deposit → arrival → paid, for each campaign |
| KP18 Card deposit online | Only after checking which provider serves Albanian sellers (Stripe probably does not; check bank e-commerce POS, Paysera) |

### Wave 4 — towards 100 clinics

| Step | What |
|---|---|
| KP19 AI help | Dictated clinical note, WhatsApp summary, preventiv translation. Off by default, turned on by each clinic, with an AI provider under a data processing agreement and no data retention. Never on by itself |
| KP20 Status page, promised response times, API | For larger clinics and partners (labs, suppliers) |
| KP21 Kosovo and North Macedonia | Fiscalization as a country module, EUR/MKD |

**Older roadmap steps that remain:**
- C2 rest (€3,000 suggestion, automatic expenses from travel)
- C3 financing (when a partner exists)
- D2 follow-up rules
- G1 E2E/mobile tests and G2 acceptance, before KT11

**Older roadmap steps that are dropped:** B3 custom fields (see "Not built").

---

## Part 3 — Selling (owner, with Claude's help)

1. **Founding clinics (first 3–5):** from the owner's own circle. Free migration, price locked for 24 months, a feedback call every week.
2. **Show the speed:** short videos with measured times ("receipt in 30 seconds", "Italian preventiv in 2 minutes").
3. **Partners:** 2–3 dental labs and dental depots (each sees dozens of clinics), and the dentists' order and its events.
4. **Tourism clinics** (Tirana, Durrës, Sarandë): the Turizëm Dentar add-on is where we differ most (closest rival: DenteX).
5. **Referral:** 1 free month for each clinic brought in.
6. **Pitch video:**
   - Chapter 5 becomes "your clinic's data in its own separated space, encrypted backups, every access recorded".
   - Chapter 7 gets the new prices.
   - "Dream Dental CRM" becomes "Kartela" on every screen once KT1 is done.

**Competitors (checked 2026-12-11, their own pages):**
- DentaDiary: €12/€24/€40, says it is *not* fiscal software.
- doktor.al: 3,000/4,000/5,000 L, Turizëm Dentar 10,000 L.
- DentalSoft: price on request, 243+ clinics.
- Comet: €25 a dentist.
- eKlinika: €9–27.
- DigiDent: €15/€35.
- CRMDent: €6–10 a user.
- DenPro: $19/$29.
- DentalDesk: price on request.
- DenteX: price on request, tourism.

None of them says on its pages that it issues certified fiscal invoices.

---

## Part 4 — Fiscalization (later; built by us)

**Not started.** The owner's brief is in [`FISCALIZATION_BRIEF.md`](FISCALIZATION_BRIEF.md).

**Order:**
1. The company/registration.
2. Registration as software producer and maintainer.
3. The tax office's test system.
4. DREAM live (replacing its current fiscal invoices).
5. Sale to other clinics as part of every plan.

**What the licence costs and what it takes:** see the research section below (filled 2026-12-11).

<!-- FISCAL-RESEARCH -->

---

## Not built (more work than value)

- Full stock/warehouse management.
- Accounting and payroll.
- Insurance claims.
- An X-ray viewer or X-ray processing: files are kept, not processed.
- Native phone apps: the installable web app is enough.
- Chat inside the program: clinics use WhatsApp.
- Marketing automation.
- Video consultations.
- A custom-fields builder (B3).
- **Changes made for one clinic only.** Everything is a setting for every clinic, or it is not built.

---

## What the owner does (checklist)

- [ ] **Hetzner:** the steps in [`HETZNER_KARTELA.md`](HETZNER_KARTELA.md), "Now".
- [ ] **Name:** trademark search for "Kartela" in Albania (DPPI, the industrial property office) and the EU (EUIPO / TMview), then register it in Albania (class 9 software, class 42 software as a service).
- [ ] **Domain:** buy `kartela.al` (and `kartela.com` if free) and put its DNS on Cloudflare (free), see HETZNER_KARTELA.md.
- [ ] **NIPT:** with the accountant, register so you can invoice clinics personally (self-employed / small business). Ask:
  - VAT on the subscription;
  - the turnover threshold;
  - whether fiscalization registration later needs a company (sh.p.k.).
- [ ] **Legal:** a lawyer reads the terms, privacy policy and data processing agreement that Claude drafts (KT10). Albanian law 124/2024; health data.
- [ ] **Founding clinics:** a list of 3–5 clinics to call when KT11 is done.
- [ ] **DentalSoft export:** one real export (or screenshots of its export screen) from DREAM, for KP4.

## Status

| Step | Status |
|---|---|
| Analysis and decisions | ✅ 2026-12-11 |
| Part 1 KT0–KT11 | ⬜ waiting for the owner's "start KT0" |
| Part 2 KP1–KP21 | ⬜ |
| Part 4 fiscalization | ⬜ later |
