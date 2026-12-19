# Kartela — Claude's build list until it can be sold (since 2026-12-12)

This is **only the work Claude builds** in the code. The owner's own jobs (setting up DREAM, the company, the
paperwork and **fiscal receipts, which the owner handles**, decision 2026-12-12) live in
`docs/OWNER_LIST.md`. How to sell it: `docs/HOW_TO_SELL.md`.

A "session" = one working session with Claude (about half a day). Tick a line when it is done and pushed.

**Rule:** DREAM uses every part for real first; only what works at DREAM gets sold.

**Hand-over (two Claude seats):** after each step, tick it here with the date and where it lives in the code, add a
Session log line in `CLAUDE.md`, push at once. The next seat does `git pull` and takes the first unticked step.

## Stage 1 — Finish the daily work

| # | What | Why | Size | Done |
|---|---|---|---|---|
| 1.1 | **"Done by" on the Visit edit page** (until now only in Klinika) | Doctors' money right for every visit | ½ | ✅ 2026-12-12 — `visits/forms.py` ItemRowForm.doctor + VisitForm.doctor, `templates/visits/_row.html` |
| 1.2 | **Doctor's monthly statement** (PDF: treatments, paid, owed, payouts) | Doctors trust the numbers | 1 | ✅ 2026-12-12 — `finance.services.doctor_statement`, `finance/pdf.statement_pdf`, URLs `finance:doctor_pdf` (Admin), `finance:mine_pdf` (after the code) |
| 1.3 | **Treatment plans from an accepted preventiv** (B6): the plan becomes visits step by step, ticked when done | Last piece of the dental record | 1–2 | ✅ 2026-12-12 — `visits.services.treatment_plan` / `plan_line_to_visit`, URL `visits:plan_line`, "Treatment plan" card on the Visits tab (`templates/visits/_tab.html`) |
| 1.4 | **Calendar:** drag to move, one column per doctor for a day, print the day | Reception uses it all day | 1 | ✅ 2026-12-12 — drag (`visits:appointment_move`, `services.move_appointment`, script in `calendar.html`), day view `?day=1&week=<date>` (`templates/visits/day.html`), print CSS at the end of `app.css`. Not done: dragging between doctor columns, changing the time by dragging |
| 1.5 | **Lab mailbox** (`PLAN_LAB_EMAIL.md`): scans open a patient file; the monthly lab bill becomes clinic costs | Owner's ask 2026-12-12 | 2 | ✅ 2026-12-12 — `apps/clinic/lab.py` (IMAP every 5 min, task `clinic.lab_mailbox`), models `LabMailbox`/`LabMessage` (clinic 0010), Settings → Lab mailbox (`clinic:lab`, Owner), "New from the lab" on Klinika; lab bill `apps/finance/lab_bill.py` + `finance:lab_bill` (check screen, then costs; `ClinicCost.document`, finance 0008). Waiting on the owner: lab address, a sample bill (to tune the generic reading), 3D files (STL/DICOM) not stored yet |
| 1.6 | **C2 rest:** travel bookings become expenses by themselves; the €3,000 "included services" setting | Finances complete | ½ | ✅ 2026-12-12 — travel bookings already *are* expense rows (decision D3, nothing to copy); Settings → "suggest included services above" now drives `quotations.services.suggested_texts` for Included-services texts without their own threshold |
| 1.7 | **Balances from DentalSoft** in the import (needs one real export file from the clinic) | A clinic can switch | 1 | ✅ 2026-12-12 — `apps/people/importer.py`: columns **balance** and **currency** (ALL default, EUR); a balance owed becomes one finished visit "Detyrim nga programi i mëparshëm" (`add_balance`, once per patient), a negative one a note. Generic columns: map DentalSoft's own names in `COLUMNS`/`read()` when the clinic sends an export |

## Stage 2 — Solid and safe

| # | What | Size | Done |
|---|---|---|---|
| 2.1 | **F3 hardening:** security review of the whole program, login limits, file checks, dependency updates | 1–2 | ✅ 2026-12-12 — `check --deploy` clean; Django 5.2.20, psycopg 3.3.10 + small fixes (`requirements.lock`; big jumps such as Django 6, cryptography 51, pypdf 7 left for a planned update). Fixed: the CSRF cookie is HttpOnly, so scripts now take the token from `<body data-csrf>` (calendar drag and the keep-alive ping failed without it); lab mail only from a checked sender (`clinic.lab.verified`: DMARC, or DKIM + SPF); lab bill size limit. Checked and fine: login lockout (axes 5/30 min), doctor codes, public tokens, upload type checks, `next_url`, no raw HTML or SQL from users |
| 2.2 | **E1 health page:** Meta, Google Calendar, WhatsApp, backups, last restore test in one place + e-mail to the owner when something breaks | 1 | ✅ 2026-12-12 — Settings → System check (`core:system_check`, Owner) now has **Connections**: `core.services.system_check.check_connections` (backups, restore test, Meta, Google, WhatsApp, lab mailbox, from what each job records); daily 08:00 job `core.health_alert` → `alert_owner` e-mails the Owner(s) once a day when something is red. Needs `EMAIL_URL` on the server (`.env.example`); no retry buttons yet (each connection's own page has them) |
| 2.3 | **G1 tests on phone and computer** (main paths clicked through automatically) | 1 | ✅ 2026-12-12 — `e2e/` (Playwright + Chromium in its own container, `e2e/Dockerfile`, compose profile `e2e`): every menu page, Klinika new patient → receipt → the six tabs, at 1280×800 and 390×844; fails on any JavaScript error or sideways scrolling on a phone. Run: `docker compose --profile e2e run --rm e2e` |
| 2.4 | **G2 acceptance:** go through `ACCEPTANCE.md` with the clinic, fix what fails | 1 | ✅ 2026-12-12 (Claude's part) — every item names its test or the decision that changed it; open: timing a full export live, and four checks with the clinic (listed at the end of ACCEPTANCE.md) |

## Stage 3 — Make it a product

| # | What | Size | Done |
|---|---|---|---|
| 3.1 | **New clinic in one hour:** a script that makes a new copy (`NEW_CLINIC.md` made automatic: keys, buckets, first admin) | 1–2 | ✅ 2026-12-12 — `manage.py new_clinic <name> --domain … --owner …` (`apps/core/management/commands/new_clinic.py`) writes `clinics/<name>.env` (new secret and backup keys, bucket names, FILL-IN for what Hetzner/Cloudflare/Backblaze give) and `clinics/<name>.md` (checklist with names); `clinics/` is git-ignored. Buckets and Coolify are still made by hand (their accounts) |
| 3.2 | **Clinic without the international part:** check every screen with it switched off | 1 | ✅ 2026-12-12 — with Clinic details → international part off: no leads on Today, no Flight/Hotel filter or buttons, no Meta card, no lead setting, no Lead and campaign on Details (unless the patient came as a lead) |
| 3.3 | **Help inside the program:** a short Albanian "?" on each page | 1 | ✅ 2026-12-12 — `core.navigation.HELP` (one text per menu section, EN/IT/SQ naming the real buttons), shown by `page_help` in `base.html` (`.page-help` in `app.css`) |
| 3.4 | **Demo site** with made-up Albanian patients (local version of `load_pitch_demo`), reset every night | ½ | ✅ 2026-12-12 — `manage.py load_local_demo [--reset]` (24 Albanian walk-in patients through `clinic.services.register`, all SAMPLE); `DEMO_SITE=true` schedules `core.demo_reset` at 03:00; `DEMO_PASSWORD` makes the login `demo` (Admin); `new_clinic --demo` prepares the copy. **2026-12-17:** like the real program: Pro package, own name and doctors, 22 patients + 4 leads, logins `pronari`/`recepsioni`/`doktori`, Albanian first; steps in `docs/DEMO.md` |
| 3.5 | **Kartela website**: what it does, price, "ask for a demo" form | 1 | ✅ 2026-12-12 — `website/index.html`, one static Albanian page (own Kartela look, not DREAM's), the form opens WhatsApp with the message written; prices and contacts at the top of the file. Hosting: OWNER_LIST B. **Restyled 2026-12-12** in the Kartela brand (`docs/brand/KARTELA.md`: navy + dusty rose, Inter, K mark, favicon) with a Klinika screen mock-up and receipt as the hero; preview artifact "Kartela website" |
| 3.6 | **Billing:** monthly invoice to each clinic, reminder, the copy paused after a grace period | 1 | ✅ 2026-12-12 (technical part) — `apps/core/subscription.py`: `PAID_UNTIL` + `PAID_GRACE_DAYS` (14) in Coolify; reminder to the Owner 7 days before, warning in the grace period, then `PausedMiddleware` refuses every save except login/logout (reading and exports stay open). The invoices themselves are fiscal: the owner's (OWNER_LIST B) |
| 3.7 | **Pitch video in Albanian** (today's is in English) + 5 short how-to videos | 1 || 🟨 2026-12-12 — scripts done: `docs/pitch/SCRIPT_SQ.md` (3½-min pitch for local clinics) and `docs/pitch/HOWTO_SQ.md` (5 how-tos), Albanian labels checked against the program. **Waiting on the owner:** who speaks (Kokoro has no Albanian voice), then still frames to approve, then the render |

## Stage 4 — Pilot support

While 1–2 pilot clinics use it: weekly fixes from their notes, their import, their questions turned into help texts.
The playbook (week 0 → end of the month) is `docs/PILOT.md`. What could be built before a pilot starts:

| # | What | Size | Done |
|---|---|---|---|
| 4.1 | **Note to Kartela** from any page: kept for the Owner and e-mailed to the developer | ½ | ✅ 2026-12-12 — `core.Feedback` (core 0019, audited), `apps/core/views_pilot.py` (`core:feedback`, `core:feedback_list`, `core:feedback_done`), `core.services.pilot.save_feedback` / `send_feedback` (task `core.send_feedback`, once per note, to `DEVELOPER["email"]`); link under the user's name in the menu; allowed on a paused copy |
| 4.2 | **Usage page** for the Owner: week by week new files, visits done, receipts, payments, logins; each user's last login | ½ | ✅ 2026-12-12 — `core.services.pilot.weekly_usage` (sample data left out), `core:usage`, Settings tile |
| 4.3 | **Import in Albanian:** Albanian column names and an empty Excel list to fill | ½ | ✅ 2026-12-12 — `people.importer.ALBANIAN` / `template()`, `people:patient_import_template` (link on the Import page) |
| 4.4 | **What's new** page for every user | ¼ | ✅ 2026-12-12 — `apps/core/whats_new.py` (one line per change a clinic notices), `core:whats_new`, link under the user's name and a Settings tile |
| 4.5 | **Pilot playbook** | ¼ | ✅ 2026-12-12 — `docs/PILOT.md` |
| 4.6 | **Weekly fixes** from the pilot's notes | ongoing | waits for a pilot clinic (OWNER_LIST D3) |

## Stage 5 — Run many clinics (proposed 2026-12-12, from `KARTELA_RUNDOWN.md`)

| # | What | Size | Done |
|---|---|---|---|
| 5.0 | **Clinic addresses** `<name>.kartela.al`: `new_clinic` uses it when no `--domain` is given | ¼ | ✅ 2026-12-12 — `KARTELA_DOMAIN` in `apps/core/management/commands/new_clinic.py` |
| 5.1 | **Terms of use + data processing agreement**, Albanian draft from what Kartela really does (a lawyer reads it once) | 1 | ✅ 2026-12-13 — `docs/legal/KUSHTET_E_PERDORIMIT.md` (terms: price, payment, pause, data are the clinic's, backups, support, liability, leaving) and `docs/legal/MARREVESHJA_PER_PERPUNIMIN.md` (DPA, law 124/2024 + GDPR art. 28: data, security measures as built, sub-processors, 48 h breach notice). [BRACKETS] to fill; a lawyer reads them once |
| 5.2 | **Paid-until without Coolify:** the date set from a page only the developer opens, no Redeploy (`PAID_UNTIL` stays as fallback) | ½ | ✅ 2026-12-13 — `core.Subscription` (core 0020) read by `apps/core/control.paid_until` → `subscription.status`; every copy answers `core:control_status` (GET) and `core:control_paid_until` (POST) only with `Authorization: Bearer <KARTELA_CONTROL_KEY>` (`views_control._keyed`, else 404; open when paused); `new_clinic` writes the key |
| 5.3 | **All clinics on one page** for the developer: each copy's health, usage and paid-until | 1 | ✅ 2026-12-13 — Settings → **Kartela clinics** (`core:clinics`, Owner, only with `KARTELA_OPERATOR=true` = DREAM's copy): `core.ManagedClinic` (address + key encrypted), `control.overview` asks every copy at once (8 s each): red connections, last 4 weeks, last login, open notes, paid-until with "Set the date" (`core:clinic_paid_until`). No patient data travels. Tests `apps/core/tests/test_control.py` |
| 5.4 | **Website on the server until kartela.al** | ¼ | ✅ 2026-12-13 — `website/Dockerfile` + `website/nginx.conf` (Coolify, Base Directory `/website`), company/NIPT/address in the footer from `window.KARTELA`; steps and the move to kartela.al in `docs/DOMAIN_AND_WEBSITE.md` |

**In all: about 20–25 sessions.** At ~3 sessions a week that is mid-February 2027 for Stages 1–3.

## Stage 6 — Pilot ready (Codex's remaining plan, built 2026-12-19 while Codex was down)

| # | Step | Status |
|---|---|---|
| 6.1 | Each device apart behind the proxy (login lock, reset limit) | ✅ `core.middleware.client_ip` |
| 6.2 | Support entry from the operator panel (one-use link, 60 min, History, minutes per clinic) | ✅ `core.support`, core 0033 |
| 6.3 | Clinic health on the panel (version, worker, backup, restore; "last known at") | ✅ `ManagedClinic.last_health`, core 0034 |
| 6.4 | Switches: lab mailbox, waiting list, quote follow-ups | ✅ Settings → Features (`modules.OWN`) |
| 6.5 | Doctor-pay check; a refund never shrinks the lab cost | ✅ `test_doctor_pay_check.py`, `agreements.py` |
| 6.6 | Import with opening debt and credit | ✅ `people/importer.py`, finance 0024 |
| 6.7 | Permissions per person (refunds, corrections, merge, exports, schedule) | ✅ `accounts.privileges`, accounts 0004 |
| 6.8 | Release rehearsal (update + rollback on made-up data) | ✅ `docs/kartela/RELEASE.md` |
| 6.9 | U1 design pass (approved look) | ✅ end of `static/css/app.css` |
| 6.10 | R1 pilot release: Redeploy every clinic, operator panel retag, live check | ✅ 2026-12-19 — all three on `51a169d` |
| 6.11 | Clinics pay Kartela by card or PayPal (owner, 2026-12-19) | ✅ 2026-12-19 — "Pay by card or PayPal" in `templates/partials/pay_window.html`; `core.context_processors._pay` picks the PayPal payment link of the clinic's price from `KARTELA_PAYPAL` ("39=<link> 79=<link>"; Owner/Admin only; no link for a price = no button); off until the variable is set |
