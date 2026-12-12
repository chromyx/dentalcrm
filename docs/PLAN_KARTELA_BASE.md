# Plan — the Kartela base app, step by step (2026-12-11)

**Goal:** today's program becomes **Kartela**, a base that fits **any** dental clinic, not only DREAM.

- **Everything that works today keeps working**, the same way.
- **The look gets a little cleaner and easier.**
- After this, new work (PLAN_KARTELA Part 2) is built on the base, for every clinic at once.

This file details **Stage A** of [`PLAN_KARTELA.md`](PLAN_KARTELA.md) Part 1. Stage B is in that file.

| Stage | Steps | Result |
|---|---|---|
| **A. Kartela base** | KT0 → KT1 → KT2 → KT3 → KT12 → KT13 | Still one clinic per install, released to DREAM: DREAM works as today, under the Kartela name, with its own logo on its documents |
| **B. Many clinics** | KT4a → KT4 → KT5 → KT8 → KT9 → KT6 → KT7 → KT11 | One system for every clinic, each in its own schema |

Stage A comes first because it is lower risk, DREAM sees the result straight away, and Stage B is easier on a clean, generic base.

---

## Rules for the whole of Stage A

1. **Nothing is lost.**
   - Every screen, button and rule DREAM uses today stays.
   - Something is removed only with the owner's yes.
   - "A little better UI/UX" means cleaner, clearer and faster, **not** different flows.
2. **Two brands, never mixed.**
   - **Kartela**, the *program*: the menu, login page, page titles, the phone app, the help/support line.
   - **The clinic** (e.g. DREAM): its name, logo, colours, address and NIPT on **its** documents (preventivi, receipts, invoices, visit PDFs, consent forms).
   - Both already exist, in Settings → Clinic details.
3. **No DREAM-only code.** Whatever DREAM does differently becomes a **setting** for every clinic, off by default and on for DREAM. A test fails if "Dream"/"DREAM" appears in the program outside a short allowed list: DREAM's own setup command, reading old DREAM backup files, the history of old database changes.
4. **Tests green at every step.**
   - Today's 558 tests plus new ones.
   - Run in Docker (`docker compose exec web pytest`) or in a cloud session with a PostgreSQL server.
5. **DREAM's live site is untouched until the owner approves Stage A.**
   - The work happens on a branch `kartela/base`.
   - `main` (live) changes only at the end of KT13.
6. Each step ends with: **tests**, **screenshots for the owner** (computer and phone), **docs updated** (CLAUDE.md, ROADMAP, this file), **commit and push**.

Sizes: **S** = about one working session, **M** = 2–3, **L** = 4+.

---

## KT0 — Safety net (S)

| # | What I do | What you do |
|---|---|---|
| 1 | Pull `develop`, run every test, write the number down here (the starting line) | — |
| 2 | Tag today's `main` as `dream-single-clinic` (the way back) | — |
| 3 | Create the branch `kartela/base` from `develop` | — |
| 4 | — | Live site: Settings → Backups → **Back up now**, then **Test a restore now**: both green |
| 5 | — | Hetzner: **snapshot** "before-kartela" ([`HETZNER_KARTELA.md`](HETZNER_KARTELA.md) §3) |

**Done when:** tag and branch pushed, tests green, backup and snapshot taken.

---

## KT1 — Rebrand: the program is Kartela, the clinic keeps its own brand (M)

**What changes on screen:**

| Where | Today | After KT1 |
|---|---|---|
| **Login page** | "DREAM Dental clinic & Aesthetic" band | **Kartela** logo; under it the clinic's logo or name |
| **Side menu / phone bar** | Clinic name | Clinic logo/name at the top (as today); a small "Kartela" at the bottom |
| **Page titles** (browser tab) | Clinic name | "Page · Clinic · Kartela" |
| **Phone app** (installed from the browser) | Name "Dream Dental", clinic icon | Name = the clinic's name; icon = the clinic's app icon, or Kartela's when none |
| **Default clinic name** | "DREAM DENTAL CLINIC" | Empty: the first-day checklist asks for it |
| **Error pages** | "DREAM DENTAL CLINIC" | The clinic's name, or "Kartela" |
| **Google Calendar** | A calendar "Dream Dental CRM" | New connections create "Kartela". **DREAM's existing calendar is kept**: it is used by its saved id, and a reconnect also looks for the old name, so nothing is duplicated |
| **Exports** | "Dream Dental CRM export" | "Kartela export" |
| **Backup files** | Header "DREAM DENTAL" | New files say "KARTELA". **Old DREAM backups can still be restored** (both headers accepted; a test proves it) |
| **Footer credit** | Developer's name | "Kartela", with the support phone/e-mail (existing `DEVELOPER_*` variables) |
| **Texts** | About 28 EN/IT/SQ texts mention Dream Dental (Meta, Google, Older leads) | Reworded for any clinic ("your clinic's forms") |
| **PDFs, receipts, invoices** | DREAM's name, logo, colours | **Unchanged for DREAM:** they already come from Settings. Checked page by page with before/after PDFs |

**Also in KT1:**
- **Kartela logo:** from the ChatGPT sketch the owner picks, cleaned into SVG. App icons (192, 512, Apple) made with `make_app_icons`. Until then, a plain "Kartela" word mark.
- **The "no DREAM in the program" test** (rule 3).
- **Docs** speak of Kartela, with DREAM as its first clinic: README, SETUP, DEPLOY, CLAUDE.md, GEMINI.md.
- **The GitHub repository name** stays `dentalcrm` for now (renaming it means re-linking Coolify; done in Stage B).

**You check:**
- the login page and menu on a computer and a phone;
- install the app on a phone;
- one preventiv PDF, one Klinika receipt and one visit PDF look exactly as before.

---

## KT2 — Clean base: no DREAM data for a new clinic (M)

### 1. The database history

About 27 old data changes ("data migrations") put things into the database. They are sorted in two groups:

| Kind | Examples | What happens |
|---|---|---|
| **Good defaults for any clinic** | Lead sources, journey stages, follow-up defaults, plain letters in names, nationality from the phone | Stay: they are the start of every clinic |
| **DREAM's own data** | Doctors Eda/Bisera, DREAM's price list (Oct/Nov 2026) and its Albanian names, warranty text and PDF, Google Maps link, campaign groups (IT €4 a lead, €1,277 spent before), Older leads and forms, the split-payment default | On a **new, empty database they do nothing**. On DREAM's database they already ran long ago, so **DREAM keeps everything** |

- **New command `seed_dream`:** rebuilds DREAM's own setup on a test copy. Used for demos and tests, never on a new clinic.

### 2. A starter kit for a new clinic (part of the first-day checklist)

- Journey stages, lead sources, payment methods.
- One consent-form template in Albanian (the clinic edits it).
- **An optional starter price list:** about 40 common treatments with Albanian / English / Italian names and **no prices**. The clinic fills the prices, or imports its own list.

### 3. DREAM's habits become settings for every clinic

| Setting | New clinic | DREAM |
|---|---|---|
| International part (Leads, Campaigns, Italian/euro preventivi) | **Off** (a local clinic does not need it; it is the Turizëm Dentar add-on) | On |
| Interface and documents language | **Albanian**, currency **Lek** | As today (IT/EUR for international patients) |
| Campaign groups with a fixed cost per lead / "spent before Kartela" | None | IT €4, €1,277 |
| Warranty PDF at the end of preventivi | None (upload to turn on) | DREAM's PDF |
| Receipt number prefix (K2026-0001) | "K" (can be changed) | "K" |
| Preventiv reference prefix, validity, PDF colours | Neutral defaults | As today |

- **80mm receipt logo:** today the conversion assumes DREAM's white logo on pink. It will handle **any** logo (light or dark background).
- **Demo data** (`load_sample_data`, `load_pitch_demo`) becomes a "Kartela demo clinic" for sales demos, still marked SAMPLE and removable.

### 4. Test

- **"Fresh install":** an empty database gets every change. Then:
  - **no DREAM name, doctor, price or campaign appears**;
  - the starter kit is there;
  - every page opens.
- **"DREAM copy":** after the same changes, a copy of DREAM's data has **exactly the same** records as before.

**You check:** nothing; this step is invisible for DREAM. The proof is the two tests.

---

## KT3 — Real roles (S–M)

1. Each login gets a **role**: Owner / Admin / Staff.
   - Doctor codes stay as they are.
   - Today's logins are converted automatically: superuser → Owner, staff flag → Admin, others → Staff.
2. Every permission check in the program (32 places) reads the role instead of Django's `is_superuser` / `is_staff`.
3. Django's technical admin site opens only for **platform** people (us), not for a clinic's Owner.
4. **Test:** every current permission test still passes, plus tests that no clinic role opens the admin site.

**You check:** log in as Owner, as Admin and as reception. Each one sees exactly what it saw before.

---

## KT12 — Look and feel: a little cleaner, same functions (M–L)

**Not in this step:** new features (Cmd+K, HTMX rebuilds, new reports). They are Part 2 steps.

| # | What I do |
|---|---|
| 1 | **Kartela colours:** the interface takes the Kartela logo's colours (proposal: deep navy + teal) through the existing colour variables in `static/css/app.css`. The clinic's colours stay on **its documents** |
| 2 | **One interface font:** Inter (free, OFL licence), stored with the program, no Google link. One type scale and one spacing scale. PDFs keep Carlito |
| 3 | **One style for each building block:** buttons (main / second / danger, the same sizes), fields, tables, cards, tabs, badges, messages after saving. A hidden "UI kit" page (developers only) shows them all |
| 4 | **Screen-by-screen pass**, with before/after screenshots on a computer (1440 px) and a phone (390 px): login, Klinika, Today, Leads, Patients, patient file (6 tabs), preventiv, visit, Calendar, Finances, Campaigns, Settings, receipts. Fixed along the way: alignment, spacing, long names, empty lists that explain what to do, tap areas of at least 44 px, readable contrast |
| 5 | **Small conveniences that change no rules:** the cursor in the first field; one save-bar pattern everywhere (the Klinika one); clear "Saved" messages; "/" jumps to search; back links on every sub-page |
| 6 | **Speed:** measure the slowest pages and fix needless repeated database reads. Same results, faster |
| 7 | **Albanian texts:** the most visible screens (Klinika, menu, patient file, receipts) read by a person, not only by the machine translation; the owner marks odd words |

**You check:** the before/after screenshots in one folder; then try a normal day at reception (Klinika, receipt, appointment) on the test copy. Anything you dislike goes back to how it was.

---

## KT13 — A new clinic from zero, then release to DREAM (S–M)

### 1. New clinic from zero

On a test server or an empty database, a complete first day, written down with screenshots:
- `ensure_admin`, then the first-day checklist;
- clinic details and logo, two doctors, starter price list with prices;
- a new patient in Klinika, receipt;
- preventiv PDF, visit, payment;
- backup and restore test.

**No trace of DREAM anywhere.**

### 2. DREAM before/after

On a copy of DREAM's newest backup:
- record counts identical;
- preventiv, receipt and visit PDFs the same;
- every role sees the same pages.

### 3. Release

1. `kartela/base` → `develop` → `main`.
2. You press **Redeploy** in Coolify.
3. A 10-point check on the live site (login, Klinika, receipt print, preventiv PDF, calendar, Finances, a doctor's code, backups, phone app, Google Calendar).
4. **The way back:** Coolify → Deployments → redeploy the previous one. The database changes of Stage A are additive, so the old version still runs on them. The backup and snapshot from KT0 are the last resort.
5. Docs: NEW_CLINIC.md (how to install Kartela for a clinic until Stage B), CLAUDE.md, ROADMAP.

**Done when:** DREAM works on the Kartela base, and a new clinic can be installed from zero with no DREAM data.

### Release checklist (KT13 part 3, prepared 2026-12-12) — nothing is merged or deployed without the owner's yes

**A. Before (you, about 20 minutes)**

- [ ] 1. The way back, as a tag. In PowerShell in the project folder (`main` today is `b2bf45e` or the board fix
  `dbd9686`, whichever is live):
  `git fetch` → `git tag dream-single-clinic origin/main` → `git push origin dream-single-clinic`
- [ ] 2. Live site → Settings → Backups → **Back up now**, then **Test a restore now**: both green.
- [ ] 3. Hetzner → the server → Snapshots → **Take snapshot** named `before-kartela` ([`HETZNER_KARTELA.md`](HETZNER_KARTELA.md) §3).
- [ ] 4. Look at the before/after screenshots (PDF from 2026-12-12) and the new icons; say **yes** or what to change.
- [ ] 5. Decide one Albanian word: today **Receipt** (the 80mm Klinika slip) and **Invoice** (the A4 copy) both say
  "Fatura". The slip is not a fiscal invoice; "Dëftesë pagese" for the slip avoids confusion with the fiscal
  "Faturë". Keep both as "Fatura", or change the slip?

**B. DREAM's real data once more (me, with you on the PC)**

- [ ] 6. Download the newest backup (Settings → Backups), restore it into a **test copy** on the PC, run `migrate`
  with `kartela/base`, then the same check as part 2: record counts, the preventiv / receipt / visit PDFs, each role's
  pages. Any difference → stop and fix first.

**C. Release (me, only after your yes in the chat)**

- [ ] 7. All tests green on `kartela/base`; merge `kartela/base` → `develop` → `main`; push.
- [ ] 8. You: Coolify → the CRM → **Redeploy**; wait for the green "Running".

**D. 10-point check on the live site (you, 15 minutes; I follow along)**

- [ ] 1. Login page: Kartela on the left, DREAM's logo under it; log in.
- [ ] 2. Klinika: a test walk-in patient → Save and show the receipt → **print on the Xprinter** (logo, K-number, QR).
- [ ] 3. A preventiv PDF in Italian and euro: looks as before (logo, table, terms, price list, warranty PDF).
- [ ] 4. Calendar: today's appointments, doctor colours, + to book.
- [ ] 5. Finances: the month's numbers match yesterday's.
- [ ] 6. A doctor's code at reception opens their own money.
- [ ] 7. Settings → Backups → **Back up now**: green.
- [ ] 8. Phone: the app icon is the Kartela K (an installed app may keep the old icon until it is removed and added again).
- [ ] 9. Google Calendar: a new appointment appears in the same calendar as before ("Dream Dental CRM").
- [ ] 10. Settings → History: your test steps are there; Settings → Users: you are **Owner**, reception is **Staff**.

Then archive the test patient (Details → Archive).

**E. The way back, if something is wrong**

1. Coolify → Deployments → the previous deployment → **Redeploy** (1–2 minutes). Stage A's database changes only
   **add** columns, and each new column has a default inside the database (test `test_way_back.py`), so the old version
   keeps working on the new database: receipts, logins and everything else.
2. Only if the data itself is damaged: restore the backup from step A2, or the Hetzner snapshot from A3.

---

## After Stage A: how we keep building

- **Stage B** (many clinics in one system) follows the steps in PLAN_KARTELA Part 1, starting with the KT4a spike.
- **New features** (PLAN_KARTELA Part 2: reminders, odontogram, treatment plans, import, Cmd+K, reports…) are built on the base, for every clinic at once, each behind a setting when not every clinic wants it.
- **The rules stay:**
  - no DREAM-only code;
  - tests green;
  - EN/IT/SQ texts;
  - every change in the history;
  - money in Decimal with its currency;
  - private files behind the login.

## Status

| Step | Status |
|---|---|
| KT0 Safety net | 🟨 2026-12-11: starting line **558 tests passed** (594 after KT1–KT3 + KT12 part 1); branch `kartela/base` pushed (from `develop` = `main` = `b2bf45e`). **Owner:** the tag could not be pushed from the cloud session (refused), so on the PC: `git fetch && git tag dream-single-clinic b2bf45e && git push origin dream-single-clinic`; live site Back up now + Test a restore now; Hetzner snapshot "before-kartela" |
| KT1 Rebrand | ✅ 2026-12-11 (code; owner checks screens) |
| KT2 Clean base | ✅ 2026-12-11 (code) |
| KT3 Real roles | ✅ 2026-12-11 (code; owner logs in as Owner, Admin, reception) |
| KT12 Look and feel | ✅ code 2026-12-12: colours, Inter, logo, UI kit, "/" to search, support card in the phone menu, speed (Patients, Finances, Today), before/after screenshots of 11 screens (PDF to the owner); last small things: cursor in the first field (computers), back links everywhere, brand README + one-colour marks + a sharper 32 px tab icon; Albanian of menu, Klinika and receipt read through (one open word: Receipt/Invoice both "Fatura", checklist A5). Owner: looks at the screenshots, marks odd words |
| KT13 New clinic from zero + release | 🟨 2026-12-12: **1 ✅** new clinic from zero on an empty database; **2 ✅ on a copy made by today's live code** (not yet on DREAM's real newest backup: needs the owner's PC or the server); **3 ⬜** checklist ready (below, "Release checklist"); the release waits for the owner's yes. Found and fixed before it: the new columns had no database default, so going back to the old version would have broken receipts |

### What was built (2026-12-11, cloud session)

**KT1 — the program is Kartela, the clinic keeps its brand**
- Kartela monogram from the owner's logo sheet, as SVG (`templates/partials/kartela_mark.html`, `static/brand/`),
  app icons (navy, white K, rose arm), Inter font stored with the program (`static/fonts`, OFL licence).
- Login: Kartela on a navy panel, under it the clinic's logo on a card in the logo's own colour (or its name).
- Page titles "Page · Clinic · Kartela"; the phone app takes the clinic's name (`app_short_name`: whole words up to
  12 letters); a small Kartela mark at the foot of the side menu; the support card says Kartela (phone/e-mail from
  `DEVELOPER_*`; on phones it sits in the menu, not over buttons).
- `ClinicSettings.name` has no default: Getting started asks for it (and the details form requires it).
- Backups: new files start with `KRTBK1`; files with the old `DDCBK1` header still restore (test).
- Google Calendar: new connections make "Kartela"; a reconnect reuses "Dream Dental CRM" (test).
- Export README, error pages, system check, Meta/Google texts (EN/IT/SQ) no longer name DREAM.
- **Test** `test_no_dream_in_the_program`: "dream" may appear only in migrations, tests, `seed_dream` and the old
  calendar name.

**KT2 — a new clinic starts clean**
- The data migrations that seeded DREAM's doctors, price list, texts, warranty PDF, Google Maps link and Meta groups
  now do nothing (DREAM's database ran them long ago and keeps everything). `ClinicSettings.get()` no longer adds
  the warranty PDF.
- `python manage.py seed_dream` rebuilds DREAM's setup on an empty copy by running those migrations' own functions
  in order, plus DREAM's settings (only while the clinic has no name). Safe twice.
- New clinic defaults: phone country AL, currency lek, international part off, preventiv prefix `P`, neutral PDF
  colours. DREAM keeps its own values (they are stored in its row).
- **Starter kit** (`apps/catalogue/starter.py`): on an empty price list, "Start with a list of common treatments"
  adds ~40 treatments in SQ/EN/IT without prices and an Albanian consent template. Admin/Owner only; safe twice.
- `ClinicSettings.receipt_prefix` (default K, Settings → Preventiv defaults); each receipt keeps the prefix it was
  made with (`Receipt.prefix`).
- The 80mm logo conversion already handled any logo; a test now proves light and dark logos.
- `load_pitch_demo` turns an empty copy into "Kartela Demo Clinic".
- **Tests:** the suite runs as DREAM (`conftest.py` seeds once per session); `fresh_clinic` fixture gives a new
  clinic inside a test; `test_clean_base.py` checks what the migrations alone give, that every main page opens for
  a new clinic with no "dream" in it, the starter kit, the receipt prefix.

**KT3 — real roles**
- `User.role` (Owner / Admin / Staff), filled from today's flags by accounts 0002. `user.is_owner` /
  `user.is_admin` everywhere a check read `is_superuser` / `is_staff` (views and templates).
- Settings → Users sets only the role; Django's admin site opens only for platform people (`is_superuser`).
- A login made the old way (createsuperuser, ensure_admin, a staff flag) gets the matching role once.

**KT12 speed, measured 2026-12-12** (sample data, queries per page): Today 36, Klinika 14, Leads 16, Patients 24 + 3
per patient on the page (`finance.services.money` per row; bounded by the page size), patient file 33, Preventivi 11,
Calendar 16, Finances 52, Campaigns 32, Settings 21. **Fixed:** sorting Patients by "Still to pay" computed the money
of *every* patient (~3 queries each: ~4,500 with DREAM's ~1,500 patients). `finance.services.with_money()` now loads
payments, visits and accepted preventivi for the whole list in four queries; the list is 18 queries whatever its size
(test `test_patient_list_queries_do_not_grow_with_patients`). Same results: `money()` is unchanged, it only reads
what was loaded. **2026-12-12:** Finances 52 → 19 (patients' money with `with_money`, the 12-month chart in 3
queries instead of 36), Today 36 → 31 (today's and tomorrow's schedule from one calendar week; the calendar reads
only the week's flights). Test `apps/core/tests/test_speed.py`: Finances and Today ask the same number of questions
with 2 or 12 busy patients, and the chart still puts each payment and cost in its month.

**KT13 part 1, new clinic from zero (2026-12-12, cloud session).** Empty database, `migrate`, `ensure_admin`, then a
script filled the real forms like a person: clinic details ("Klinika Dentare Shëndeti", NIPT, address, phone), logo,
rate 100 lek/€, two doctors with codes and shares, the starter price list (40 treatments) and prices on 10, a Klinika
patient (two treatments by two doctors, 4,000 of 6,000 lek paid, next appointment, 6-month check-up) → receipt
K2026-0001, a preventiv in Albanian and lek (P1226-ED) sent and accepted, a payment, Backup now ✅ and Test a restore
now ✅. 24 pages, the login page and 5 PDFs (preventiv, A4 invoice, payment receipt, 2 visit PDFs) opened: **no
"dream" anywhere**; documents carry the new clinic's name, logo, NIPT and address. Found and fixed: a clinic without
the international part still saw the "New leads" tile and the two lead cards on Today and the Meta card in Settings;
now hidden when Settings → Clinic details → international part is off (DREAM: on, unchanged; test
`test_a_clinic_without_leads_sees_no_lead_cards`).

**KT13 part 2, DREAM before/after (2026-12-12, on a copy made by today's live code).** A database built by `develop`
(its migrations seed DREAM as on the live site), sample data, a Klinika patient with receipt, two preventivi (Italian
in euro, accepted; local in lek): counted every table and kept the text of every document; then upgraded to
`kartela/base` (7 new migrations) and did the same. **Counts identical** (54 tables; the only extra row is the
check's own login in the history); **preventivi, visit PDF, A4 invoice and 80mm receipt identical**; DREAM keeps IT
phones, euro, the international part, prefix DDC, receipts K; its superuser became Owner. **Each role** (Owner, Admin,
Staff) opened 28 pages with both versions: same answers. Still to do on DREAM's real newest backup (owner's PC:
restore the backup into a test copy, then `migrate` on `kartela/base`) before the release.

**KT12 (first part)** — Kartela colours through the existing tokens (navy menu and buttons, rose details), Inter,
hidden UI kit page `/settings/ui-kit/` (Owner; developers), "/" jumps to search, no warm-grey leftovers; Calendar's ← This week → stay on one line on phones.
