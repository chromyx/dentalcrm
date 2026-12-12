# CLAUDE.md — shared context for DREAM Dental Clinic CRM

This file is the **single source of project context**. The owner works from two PCs, a phone and Claude Code Cloud,
so nothing important may live only in a local Claude memory: write it here, in `docs/ROADMAP.md`, or in another
file under `docs/`, and push it.

## Session routine (every session, any device)

**Start:** `git pull` (on `develop`) → read this file and `docs/ROADMAP.md` → tell the owner in **3 lines** where we left off.

**End** (when the owner says stop / done / bye, or asks to wrap up): update **Current status** and add a
**Session log** entry (today's date, what was done) here, update `docs/ROADMAP.md` (tick steps, fix "Next" lines),
commit everything with a clear message, and push to `develop`.

Gemini (VS Code, owner's Google AI Plus plan) reads `GEMINI.md`, which sends it here: same routine and rules.

A repo hook (`.claude/hooks/session-reminder.js`, wired in `.claude/settings.json`) reminds about both at the start of
a session and when a prompt arrives after a break of 2+ hours.

## What the project is

The web CRM of **DREAM DENTAL CLINIC** (Albania; many Italian patients): leads and Meta campaigns, patients and their
file, preventivi (quotations) with PDFs, visits and appointments, travel, payments and expenses, patient document
folders, exports, backups. The owner is not a developer: explain in plain language, keep daily use non-technical.

- **Backend:** Python 3.13 (in Docker), Django 5.2 LTS, PostgreSQL 17 (psycopg 3).
- **Jobs:** Celery + Redis, celery-beat schedule in `config/settings/base.py` (`CELERY_BEAT_SCHEDULE`); every job is safe to run twice.
- **Frontend:** Django templates, **one plain stylesheet** `static/css/app.css` and small vanilla JS (`static/js/`), no build step.
  HTMX/Tailwind are **not** in use today (ARCHITECTURE.md: HTMX only when a screen needs partial updates; visual polish later in one pass).
- **PDF:** WeasyPrint. **Images:** Pillow + pillow-heif (iPhone HEIC). **Phones:** `phonenumbers` (E.164).
- **Login protection:** django-axes. **Secrets/OAuth tokens:** Fernet-encrypted (`cryptography`).
- **Files:** private storage (local in dev, S3-compatible private bucket via django-storages in prod).
- **Languages:** EN and IT for the UI and PDFs (`locale/it/`), per-patient preferred language for documents. Albanian
  (`locale/sq/`, since 2026-12-09; the whole program since 2026-12-11; "Leads" = "Leadet").
- **Everything runs in Docker Compose:** `web`, `worker`, `db`, `redis`. Production: Hetzner + Coolify, files on Cloudflare R2, backups on Backblaze B2 (DEPLOY.md).

### Code map
- `config/` — settings `base` / `dev` / `test` / `prod`, urls, celery.
- `apps/core` — ClinicSettings, exchange rates, money helpers (`money.py`), private storage (`storage.py`), navigation, settings pages, sample data purge.
- `apps/accounts` — custom `User` (from migration 1), Owner / Admin / Staff roles, `ensure_admin`.
- `apps/audit` — AuditLog and the automatic recorder (`recorder.py`).
- `apps/people` — Person, Lead, PatientProfile, contacts, follow-ups, stages, journey, auto-tags, access rules (`access.py`).
- `apps/quotations` — preventivi, versions, totals, PDF. `apps/catalogue` — price list, packages, text blocks.
- `apps/visits` — visits, appointments, visit PDFs. `apps/finance` — payments, expenses/travel rows, receipts, Finances page.
- `apps/documents` — patient folders, previews, before/after. `apps/marketing` — Meta leads, ad spend, campaigns, lead Excel.
- `apps/gcal` — one-way Google Calendar sync. `apps/backups` — encrypted backups and restore tests. `apps/testapp` — test-only models.
- Docs: `docs/ROADMAP.md` (status), `docs/spec/` (client spec §1–26), `ARCHITECTURE.md`, `DATA.md`, `PREVENTIV.md`, `PATIENT_FILE.md`, `DEPLOY.md`, `BACKUPS.md`, `PRIVACY.md`, `META.md`, `GOOGLE_CALENDAR.md`, `ACCEPTANCE.md`, `PLAN_2026-10-28.md`.

## Foundational decisions (from ROADMAP.md, short)
- **Preventiv live first** (2026-10-25): the clinic should use the CRM for real preventivi as early as possible; the spec's stage order was changed for that.
- **Lead and follow-up tracking before the preventiv**; working new leads matters as much as old contacts.
- **Function first, polish later:** solid structure and a clean base look now, one design pass later. **Keep it compact:** one place for each thing, nothing shown twice.
- **Patient file = 6 tabs** (Overview · Preventivs · Visits · Money · Documents · Details); notes panel always visible.
- **Menu:** Today, Leads, Patients, Preventivs, Finances, Calendar, Campaigns, Settings. Phones: bottom bar; computers: side menu. Leads: board on a computer, grouped list on a phone.
- **Appointments live inside visits** (D1); **travel bookings are expense rows** (D3); two stage lists: lead stages and the patient journey (B1).
- **Real patients only** in a version with login security, private storage, backups and a tested restore (spec §26) — hence A10/A11 in milestone A.
- **Roles** (2026-10-28): Owner (everything), Admin (everything except users, Meta settings, exports, backups, history), Staff.
- **No fake features:** anything blocked gets a clear label and a manual fallback.

## How to run it
From the project folder (PowerShell or the app's terminal), with Docker Desktop running and a `.env` (copy `.env.example`, fill in the values):

| What | Command |
|---|---|
| Start | `docker compose up -d --build` → <http://localhost:8000> |
| Stop | `docker compose down` (data kept) |
| Logs | `docker compose logs -f web worker` |
| Admin login (once) | `docker compose exec web python manage.py createsuperuser` |
| Sample data | `docker compose exec web python manage.py load_sample_data` (remove: `purge_sample_data --yes`) |
| New migrations | `docker compose exec web python manage.py makemigrations` |

If two clones of this repo sit in folders with the same name on one PC, set `COMPOSE_PROJECT_NAME` in `.env` so they don't share database volumes.

## How to run the tests
`docker compose exec web pytest`

- `pytest.ini` forces `--ds=config.settings.test`, which **needs PostgreSQL** (it reads `DATABASE_URL`; there is no SQLite fallback), so run the tests inside the `web` container with `db` up.
- Test settings: eager Celery, MD5 hashing, temp folders for private media and backups, `apps.testapp` added.
- Tests live in `apps/<app>/tests/test_*.py`. Baseline on 2026-12-11 (evening): **558 passed**; on `kartela/base` (2026-12-12, PC): **605 passed**.
- On Claude Code Cloud (no Docker): a PostgreSQL server must be available and `DATABASE_URL` set before `pytest` will run.

## Current status (2026-12-12)
`main` = `develop` up to `3fb8d9f` (backup fix pushed to main 2026-12-02; owner deploys in Coolify); work happens on `develop`. **The CRM is live** (Coolify on Hetzner, deployed 2026-11-20).

- **Milestone A done:** A1–A10b ✅ (Docker, secure login, layout + EN/IT + PWA, clinic settings, audit + archiving, patients and leads, patient file, price list, contact tracking, Today + lead board, preventiv builder + simpler page + PDF, visits, extra costs, backups + incremental photo backups).
- **A11 Security and go live 🟨:** live since 2026-11-20. Done 2026-11-21: Hetzner firewall `dentalcrm-web` (only 22/80/443 open), Coolify at https://coolify.2.28.204.105.sslip.io, SSH keys only (`/etc/ssh/sshd_config.d/00-keys-only.conf`; emergency access = Hetzner web console). Still open: the .al domain, clinic address/phone/website in Settings.
- **A9e Preventiv v2 ✅** (2026-11-18/21): save only with Save + leave warning, full price list page, 29 new treatments, warranty PDF on new installs.
- **A9f Preventiv PDF in the reference form ✅** (2026-11-26): page 1 laid out like the clinic's reference preventivo (title bar, logo + WhatsApp/website links, facts box, one table by arch with full unit prices and Gratis, subtotal/discount/total), terms in the same form ending with Garanzia + patient signature, then price list and warranty PDF; font Carlito (Calibri look-alike, in the Dockerfile). Ends with a "reviews and location on Google Maps" box (Settings → Clinic details → Google Maps link; filled by migration core 0013). Not yet: Facebook/Instagram links, 19% Italian tax line, booking/transfer/assistance texts (need the clinic's rules).
- **Also done:** B1 journey, B4 folders, B5 before/after, C1 payments, D1 calendar, D3 travel, D4 Google Calendar (one-way), E2 Meta leads (waiting on clinic's META.md steps 1–5), E3 ad spend + Campaigns, F1+F2 exports, PLAN_2026-10-28 items A–G (roles, Meta backfill + Old leads, lead Excel, €4/lead IT, follow-up rules), plus the export page and Owner-only privacy fixes of mid-November.
- **Partly done:** C2 expenses (still: €3,000 suggestion setting; automatic expenses from travel bookings).
- **Not started:** B2 conversion history, B3 custom fields, B8 global search + quick actions, B9 dashboard v1 (largely covered by Today), C3 financing (needs the partner), D2 follow-up rules (check against the 2026-10-28 decisions first), E1 integration health, E4 WhatsApp (decision needed), F3 hardening, G1 E2E/mobile, G2 acceptance.
- **Selling to other clinics (PLAN_2026-10-28 §H) 🟨:** recorded English sales pitch "Kartela" made 2026-12-01 (`docs/PLAN_SALES_PITCH.md`, `docs/pitch/`); demo data command `load_pitch_demo`. The §H work before a second clinic (setup wizard, Meta App Review, Google verification, terms/DPA, company) is still open.
- **Old paper files 🟨 live, all photos read (2026-12-01):** Settings → Old paper files (Owner only), plan steps 1–6 ✅, deployed. First folder (loose file #2, 495 photos): all approved (477 files approved live, 5 skipped). Second folder, uploaded 2026-12-01 as loose files **#484** (160 photos: Eda & Gelda cards, then x-ray envelopes) and **#485** (345 photos; its first 160 are new photos of the same cards as #484): all 505 photos read from a cloud session with the reader key (483 read files) and **approved by the owner with Approve all (2026-12-01)**; reader key now off (status answers 404). About 150 of them are the second photos of #484 cards (Unsure says "photographed twice"; approving joins the same patient); 4 are blurred cards with no name; most x-ray envelopes give only a name (and a date). PRIVACY.md line ✅.
  **Third folder** (2026-12-08, ~539 photos, uploaded twice by mistake as loose files **#969** and **#970**): #969 read in 4 batches
  from a cloud session (518 read files, no errors); **#970 is the duplicate, not read: the owner Skips it**. Read files
  await Approve all; a few dated payments beyond the first per card are in the notes to add by hand (list in the session log).

- **Klinika ✅ (2026-12-09/10):** new first menu item for local walk-in patients (`apps/clinic`): big "+ Pacient i ri"
  button, one screen (doctor, tooth chart, treatment + price, payment, photos, next appointment, 3/6/12-month check-up
  reminder), receipts K2026-0001 on the 80mm Xprinter, A4 invoice copy, QR page `/r/<token>/` without login,
  Settings → Doctors, staff land on Klinika, today's appointments and due reminders on Klinika, doctor picker in the
  calendar, Finances → "Balance: Meta and Klinika". **K1–K5 ✅ on `develop` and `main` (2026-12-10); live after the
  owner redeploys in Coolify.** K6 = Xprinter setup at the clinic. Details in `docs/PLAN_KLINIKA.md`.

- **Plan of 2026-12-11 (`docs/PLAN_2026-12-11.md`), Parts 1–3 ✅ on `develop` and `main` (live after the owner redeploys):** every
  patient is **Local or International** (Meta leads international, everyone else local; Admin changes it); **Staff see
  only local patients** and only Klinika, Patients, Preventivi, Calendar; Gledis no longer "arrives"; Klinika quantity box,
  lek price list (`Service.price_lek`), doctor required, "Ruaj dhe dil", rate warning, read-only price list; Finances tabs
  Klinika | Meta | All, **clinic costs** (water, electricity, implants…, shared ones split by a %); **local preventivi in
  Albanian and Lek**. **Part 3:** the whole program in Albanian, medical history (allergies in red on the file and in
  Klinika) + treatments by tooth, doctor logins (Settings → Doctors → Login), patient import from Excel/CSV (Settings →
  Data → Import patients), Getting started checklist on Settings, switch for the international part (Clinic details).
  Then: clinical note + doctor on each visit, consent forms (Settings → Preventiv texts,
  kind Consent form; printed from Documents → Consent forms), **B7 merge** (Details → Merge with another file).
  **Doctors' money:** Finances → Doctors (share % per doctor and "% for another doctor's patient" in Settings →
  Doctors; payouts; doctor owes doctor). Waiting: fiscal receipts once the company is registered
  (`docs/FISCALIZATION_BRIEF.md`); treatment plans from a preventiv (B6 rest).

- **Owner's changes, 2026-12-11 evening ✅ (on `develop` and `main`):** a patient is a patient: no Local/International
  label, filter or Finances tabs; Staff see every patient, leads (people who are only a lead) stay with Admin; the hidden
  `Person.international` only picks Italian/euro documents and "arrived" (Admin: Details → "preventivi in Italian and
  euro"). Meta patients are on Campaigns ("Patients from Meta"); Finances is everyday money (no advertising, no Meta/Klinika
  balance, clinic costs counted in full; `ClinicCost.part` and `klinika_share` removed). `VisitItem.doctor` ("Done by" on
  each Klinika row) and `finance.services.work_split`: a payment is split between doctors by the price of each one's
  treatments. `Doctor.code` (hashed, never in the history): Staff's Finances opens `finance:mine` (doctor's own money after
  their code; 15 min; 5 wrong tries = 15 min wait); the Login column on Settings → Doctors is gone (`Doctor.user` kept,
  unused in the form). Staff edit the price list (not archive); History open to Admin (Owner-only people hidden; Who
  filter). Calendar: + per day (`visits:book`), doctor colour/name, phones open on today. 80mm logo 290 px. Klinika: one
  save pair (side panel on computers, bottom bar on phones).

- **Kartela base, Stage A (started 2026-12-11 night, branch `kartela/base`, not on `develop`/`main`) 🟨:** KT1 rebrand ✅
  (Kartela logo/icons/Inter, login page, titles, support card, backups `KRTBK1` + old `DDCBK1` read, Google calendar
  "Kartela" reusing the old one, no-DREAM test), KT2 clean base ✅ (DREAM seeding migrations are no-ops, `seed_dream`,
  local defaults AL/lek/international off/prefix P, starter kit of ~40 treatments without prices + Albanian consent,
  `receipt_prefix`, tests run as DREAM via root `conftest.py`, `fresh_clinic` fixture), KT3 roles ✅ (`User.role`,
  `is_owner`/`is_admin`, Django admin for `is_superuser` platform people only), KT12 🟨 (navy #0F1D2E + rose #C4A3A3
  tokens, UI kit `/settings/ui-kit/`, "/" to search, Patients list 18 queries whatever its size via `finance.services.with_money`). 2026-12-12: Finances 52 → 19 queries, Today 36 → 31; before/after screenshots of 11 screens
  (PDF sent to the owner); KT13 part 1 ✅ (new clinic from zero on an empty database: forms, Klinika, receipt, preventiv,
  payment, backup + restore, no "dream" anywhere; lead cards and Meta hidden when the international part is off) and
  part 2 ✅ on a copy made by today's live code (counts, PDFs, receipts and each role's pages identical after the upgrade). KT0: starting line 558 tests; the tag `dream-single-clinic` could
  not be pushed from the cloud (owner pushes it from the PC, b2bf45e). Details: `docs/PLAN_KARTELA_BASE.md` → Status.
  **2026-12-12 (PC):** brand recorded (`docs/brand/README.md`; navy-only and all-white marks;
  `make_app_icons` draws the icons from `static/brand/kartela-mark.svg`; `icon-32.png` for the browser tab with a wider
  arm–stem gap); KT12 ✅ in code (cursor in the first field on computers, back links); new Stage A columns got database
  defaults so redeploying the old version still works (`test_way_back.py`); **KT13 part 3 = release checklist** in
  PLAN_KARTELA_BASE (waits for the owner's yes). **Stage B: KT4a spike ✅ = GO for django-tenants** (604/610 tests inside a
  clinic schema; result and KT4 to-do list in PLAN_KARTELA.md; spike branch `kartela/kt4a-spike`, not for merging).
- **Lab files and bills by e-mail (asked 2026-12-12) ⬜:** `docs/PLAN_LAB_EMAIL.md` (mailbox read by IMAP, lab scans →
  patient file in X-rays and scans, monthly lab bill PDF → check screen → clinic costs). Waits for the owner's answers
  (lab's address, how scans are sent, a sample bill).
- **Kartela, the product (decided 2026-12-11) 🟨:** the CRM is sold to other clinics as **Kartela** (not "Dream Dental
  CRM"): one shared system, each clinic in its own PostgreSQL schema (django-tenants, after a spike), DREAM = first clinic;
  prices by size; fiscalization ours, later; the owner sells personally. Plan `docs/PLAN_KARTELA.md` (Part 1 foundation
  KT0–KT11 before any paying clinic, Part 2 improvements KP1–KP21), server steps `docs/HETZNER_KARTELA.md`.
  `docs/NEW_CLINIC.md` (one copy per clinic) is now only for a dedicated-server extra.

**Next:** owner says **stop/go for KT4** (many clinics, django-tenants); answers the lab questions in PLAN_LAB_EMAIL;
the lead-board fix (`dbd9686`, on `develop`) goes to `main` with the owner's OK. Kartela Stage A: follow the release
checklist in PLAN_KARTELA_BASE (KT13 part 3); owner pushes the tag from the PC (`git fetch && git tag dream-single-clinic
b2bf45e && git push origin dream-single-clinic`), live Back up now + Test a restore now, Hetzner snapshot "before-kartela";
owner looks at the before/after PDF and says yes or what to change; a person reads the Albanian; KT13 part 2 once more on
DREAM's real newest backup (owner's PC: restore it into a test copy, `migrate` on `kartela/base`, compare), then with the
owner's yes `kartela/base` → `develop` → `main` and Redeploy.
Owner also does HETZNER_KARTELA.md section 1, the trademark search and domain, the NIPT with the accountant. Owner's changes of the evening: owner presses Redeploy, sets each doctor's code and share % in Settings → Doctors,
tries Finances with a doctor's code at reception. Plan 2026-12-11: owner presses Redeploy in Coolify (`main` = Parts 1–3 + dental record, merge, doctors' money) and tries it on the live site,
gives Admin to anyone who works with Italian leads, fills Klinika lek prices in Settings →
Price list, sets each doctor's share % and the % for another doctor's patient in Settings → Doctors, follows Settings → Getting started, links doctors to logins if wanted; Albanian texts were machine-made
from English: owner reads the screens and reports odd words. Klinika: owner presses Redeploy in Coolify (`main` = Klinika K1–K5), fills Settings → Clinic details (NIPT, address, phone) and Doctors, presses SQ on reception PCs, sets up the Xprinter (PLAN_KLINIKA K6) and tries it; later Albanian names in the price list; paper files: owner approves the 518 read files of #969 (Approve all; Demolli 969_202/203 are the same person: join them), Skips duplicate #970, adds the extra dated payments by hand, retakes or Skips the 3 no-name Golloshi envelopes (969_517/518/534) and the older 4 blurred cards, then turns the reader key off; owner deploys `main` (backup fix) in Coolify if not done; check the Test a restore now result; merge name-variant pairs if they are the same person (Tomin Prençi/Preçi, Drinias/Dhimis Babamusta, Suela/Xhuvane Xhabrahimi, Myslime/Shpëtime Dedolli: Details → Merge with another file, once on `main`); the clinic writes its consent texts (Settings → Preventiv texts, kind Consent form); close the A11 server items above; tidy live price list duplicates with the owner (Sbiancamento €90 vs sheet €120/seduta, "Pulizia dei denti" €36 vs "Pulizia dentale" €60, "Nano-ceramic crown" EN name vs "metallo-ceramica" IT); Then F3 hardening + E1 integration health, B3 custom fields, B6 treatment plans.

## Working rules
1. **Phase loop** (ROADMAP "How each step works"): **Explain** (what and which decision is needed) → **Build** (models, services, screens, EN + IT text) → **Test** (all tests pass, failures fixed) → **Owner tries it** (plain steps, desktop and phone) → **Lock in** (commit, docs updated, roadmap ticked).
2. **Tests before every commit:** `docker compose exec web pytest` must be green. New behaviour gets tests; tests must not depend on today's date.
3. **Never float money:** `Decimal` amounts with a `currency` (EUR or ALL); every payment/cost keeps its EUR value **frozen at the rate of its day**; currencies never mixed in one total; a quotation is never revenue.
4. **Private file storage only:** patient files go through `apps/core/storage.private_storage()`, are served only behind login (never a public or guessable URL), originals kept byte for byte; never in `static/`.
5. **Every change audited:** register models with `apps.audit.recorder.register(Model)` in the app's `ready()`. **Never** use `queryset.update()` or `bulk_create()` on audited models (they bypass the log). Work the CRM does by itself runs inside `with recorder.system():` and stays out of the history (decision 2026-10-28). No secrets in audit entries.
6. **Archive, don't delete**; sample data is labelled and removable; business rules live in `services.py`, inside transactions; views stay thin.
7. **Secrets** only from `.env` / hosting variables; never commit `.env`, never print secrets.
8. Every new string in EN and IT (see SETUP.md "Translations").

## Session log
- **2026-12-12 (PC, Kartela brand, KT12/KT13, KT4a spike, lead board)** — Lead board: cards in Arrived / Treatment
  ongoing / Completed no longer say "not contacted yet" or turn red (on `develop`; pushing to `main` was blocked, waits
  for the owner's OK). Owner asked about lab scans and lab bills by e-mail: plan and questions in
  `docs/PLAN_LAB_EMAIL.md`, nothing built. Kartela (merged `develop` into `kartela/base`): brand README, one-colour marks,
  icons drawn from the SVG (the old command still drew "DD"), 32 px tab icon checked at 16–48 px; KT12 closed in code;
  Albanian of menu/Klinika/receipt read through (open: Receipt and Invoice both "Fatura"); found that Stage A's new
  columns had no database default (the way back would have broken Klinika receipts), fixed; release checklist written.
  KT4a spike: django-tenants works with our stack, GO recommended, KT4 to-do list in PLAN_KARTELA. Tests green.
- **2026-12-12 (later, Claude Code Cloud)** — Owner asked for a logo for the test clinic "Klinika Dentare Shëndeti"
  (made: green tooth with a white leaf, Inter; PNGs + SVG sent, not in the repo) and to "fix the 80mm printer a little":
  one-item rows now print name and price on one line, 3mm space above the logo, 8mm before the cutter, QR 26mm, text a
  little larger, and a small script sets the printed page to the receipt's own length (no blank paper after it).
  On `kartela/base` only; 600 tests.
- **2026-12-12 (Claude Code Cloud: Kartela KT12 + KT13)** — Owner said "continue". Speed: Finances 52 → 19 queries
  (patients' money loaded at once, 12-month chart in 3 queries), Today 36 → 31 (one calendar week read, only that
  week's flights); `test_speed.py`. Before/after screenshots of 11 screens, computer and phone (`develop` on :8001 vs
  `kartela/base` on :8000), sent as one PDF. KT13 part 1: a new clinic from zero on an empty database, every form filled
  by a script through the real pages, receipt, preventiv, payment, backup + restore: all fine, no "dream" anywhere;
  fixed: lead tile/cards on Today and the Meta card in Settings now hidden without the international part. KT13 part 2
  on a copy built by `develop` then upgraded: counts, documents and each role's pages identical. 599 tests. Pushed to
  `kartela/base` and `claude/dreamy-volta-nvmga5`; `develop`/`main` untouched.
- **2026-12-11/12 (night, Claude Code Cloud: Kartela base)** — Owner said "start with KT0 and up" with the Kartela
  logo sheet (navy #0F1D2E, rose #C4A3A3, Inter). Merged the Kartela plan docs (branch festive-fermi) and worked on
  `kartela/base` (also pushed as `claude/dreamy-volta-nvmga5`). KT0: 558 tests passed at the start; tag push refused
  from the cloud. Built KT1 (rebrand), KT2 (clean base, `seed_dream`, starter kit, receipt prefix), KT3 (roles) and
  the first part of KT12 (colours, UI kit, "/" search); details in PLAN_KARTELA_BASE → Status. Tests green after each
  step; tried in the browser (login, Klinika, patients, patient file, UI kit; computer and phone). Not merged into
  `develop`/`main`: the live site is untouched until the owner approves Stage A (plan rule 5).
- **2026-12-11 (Kartela strategy)** — Owner asked for a product/SaaS/pricing analysis (no changes). Read the code for
  multi-clinic readiness (single clinic: `pk=1` settings, global unique fields, roles on `is_superuser`/`is_staff`, ~357
  unscoped queries, DREAM data in ~25 data migrations, one backup for all) and checked 9 competitors' own pages
  (DentaDiary €12/24/40, doktor.al 3,000–10,000 L with a Turizëm Dentar plan, DentalSoft on request; none claims
  certified fiscalization) and Hetzner's 2026 price rises. Owner approved everything: name Kartela, schema per clinic,
  prices by size, fiscalization ours later, sells personally. Wrote `docs/PLAN_KARTELA.md` and `docs/HETZNER_KARTELA.md`;
  ROADMAP and NEW_CLINIC updated. Docs only, no code. Researched after: a fiscal software producer must be a **company**
  (1 year, 3 certified staff, 14M lek income/yr, 4M-lek guarantee; registration free) → fastest route a joint venture
  with a certified producer (PLAN_KARTELA Part 4); Hetzner CPX22 is €19.49 for new orders/rescales (old servers keep
  ≈€7.99: don't rescale). Gave the owner ChatGPT prompts for the Kartela logo.
  Then wrote `docs/PLAN_KARTELA_BASE.md`: Stage A step by step (rebrand, clean base, roles, look and feel, new clinic
  from zero, release to DREAM), functions unchanged.
- **2026-12-11 (evening, owner's list)** — Removed Klinika's middle save pair; smaller receipt logo; doctor per
  treatment row and doctors' money by work done; doctor codes for their own Finances (Login column gone); staff change
  prices; History for Admin; Meta patients on Campaigns, Finances everyday money only; no local/international split
  (staff see all patients, not leads); calendar + booking, doctor colours, open on today. EN/IT/SQ texts. Tried in the
  browser as reception (Klinika two doctors, Gelda's code page, booking). Pushed to `develop` and `main`.
- **2026-12-11 (doctors' money)** — Owner asked for the "doctor owes another doctor" logic, finished, pushed. Built
  Finances → Doctors (`finance.services.doctors_money`, `DoctorPayout`, finance 0006; `Doctor.share_pct` clinic 0007;
  `ClinicSettings.referral_pct` core 0016): share % of what patients paid for the doctor's visits, the patient's own
  doctor = doctor of the first visit, referral % of the treating doctor's share owed to them, payments by the clinic or
  doctor to doctor, debts netted, each currency apart. The numbers are left to the clinic (Settings → Doctors, all
  empty/0 until filled). Fixed: the new % default made the history record a change on every save. 552 tests; tried
  in the browser. Pushed to `develop` and `main`.
- **2026-12-11 (dental record and merge)** — Owner said "continue work". Review items closed: the 4 Meta tests now use a
  lead from 5 days ago (no longer expire in Jan 2027); calendar feed link and receipt QR codes left out of the full ZIP
  (`exports.SKIP_FIELDS`); note/follow-up edit pages already use the patient access check. Built: the visit's internal
  note is now the **clinical note**, shown with the doctor on the Visits tab (Klinika already saved the doctor's note
  there); **consent forms** (`TextBlock.Kind.CONSENT`, Albanian title/text, English text optional for consent; PDF
  `documents:consent_pdf`, Albanian for local patients; never ticked on a preventiv); **B7 merge**
  (`people.services.merge`, `people:merge`, Admin/Owner). 546 tests; tried in the browser. Owner: no doctors' pay for
  now (D6 dropped, no reminders); update main. Pushed to `develop` and `main`.
- **2026-12-11 (Part 3, the product)** — Owner said "finish the plan and update main". Albanian everywhere (1,404 texts
  translated by 4 helpers, checked for placeholders; menu "Leads" now "Leadet"); medical history on Person (allergies,
  medicines, illnesses; allergies asked in Klinika for new patients and shown in red) and "Treatments by tooth" on the
  Visits tab; doctor logins (`Doctor.user`: home opens their calendar, Klinika preselects them, "Only my patients");
  patient import from Excel/CSV (`apps/people/importer.py`, Owner only, check first, safe twice, fills empty fields
  only); Getting started checklist on Settings; `ClinicSettings.international_part` hides Leads and Campaigns (menu
  only). 540 tests (`test_product_part3.py`); tried in the browser in Albanian. Pushed to `develop` and `main`. Note:
  `test_incremental_backup_and_restore_through_buckets` can fail once in a long while when random encrypted bytes
  happen to contain "Cloud" (rerun passes).
- **2026-12-11 (plan for the product, Parts 1–2)** — Owner asked to separate local and international patients, quantity,
  lek prices, a quick save, Finances by Meta/Klinika with clinic costs and doctors' split, staff without international
  patients, and a plan for selling the CRM with fiscal receipts. Wrote `docs/PLAN_2026-12-11.md` (problems, Parts 1–3,
  fiscalization research, questions D1–D8); owner answered (D6 doctors' pay later; D8 fiscalization ourselves once
  registered, today's receipt stays the provisional one). Built Part 1 (Person.international, one access rule for Staff,
  Klinika quantity, lek price list, doctor required, Ruaj dhe dil, rate warning, read-only price list) and Part 2
  (Finances tabs, clinic costs with shared %, local preventivi in Albanian and Lek). Old tests that model Italian
  patients now mark them international. 532 tests; pushed to `develop`. Then: Staff who reach an international
  patient or an Admin page (old link) see "Pyesni një administrator" instead of "not found" (Owner-only people stay
  hidden); saved the owner's fiscalization brief in `docs/FISCALIZATION_BRIEF.md` (not started, waits for registration).
- **2026-12-10 (live check after redeploy)** — Checked Klinika live in the owner's Chrome (read-only, as Staff `bergi`):
  doctors, Albanian buttons, tooth chart, receipt panel, calendar all work. Fixed: one button for the two cleanings
  that share the Albanian name, lek prices from the euro list rounded to 100 (4.922 → 4.900). 513 tests.
  First Xprinter print works (owner's photo): the right ~1 mm was cut, so the 80mm receipt is now 66mm wide; a line
  under the QR says what it opens. Clinic address/phone/NIPT print once filled in Settings → Clinic details.
  Owner asked for the logo on the receipt: `thermal_logo()` turns the clinic logo (white on pink) into a cropped
  black-on-white image for the thermal printer, shown instead of the name. 515 tests.
- **2026-12-10 (automatic WhatsApp reminders)** — Owner chose WhatsApp (~$0.02 a message). Built the daily 10:00 job
  (`clinic.whatsapp_reminders`): Klinika check-up and pay-the-rest reminders sent once each through Meta's WhatsApp
  Cloud API with two Albanian templates, failures retried 3 times, "✓ sent by WhatsApp" on Klinika, Owner-only
  Settings → WhatsApp (encrypted key, test send, last messages). Off until the owner does the setup in PLAN_KLINIKA
  (number, billing card, 2 templates, system-user token). 512 tests; pushed to `develop` and `main`. Then the owner
  asked to set it up with +355 69 876 7575: that number is in the WhatsApp app (registering it would lose its chats),
  so the owner chose to keep only the free WhatsApp button; automatic sending stays off, nothing created in Meta.
- **2026-12-10 (Klinika after the owner tried it)** — Albanian treatment names (`Service.name_sq`, catalogue 0008/0009,
  matched to the live list read from the owner's browser), doctors Eda Jemin + Bisera Hadroviq (clinic 0003),
  "radiografi", no fiscal/DentalSoft lines, "pays the rest by" date with reminder (clinic 0004), check-ups and payment
  reminders in the calendar, WhatsApp button with the Albanian message ready, next appointment and reminder split, and
  the new-patient screen reworked (tap buttons, one-tap treatments, quick dates, live receipt panel, last doctor
  remembered); Klinika scripts now carry the version tag so browsers fetch new ones. SMS/WhatsApp costs in
  PLAN_KLINIKA (owner to choose). 504 tests; pushed to `develop` and `main`.
- **2026-12-10 (Klinika K4–K5)** — Owner said "update main and finish all K": fast-forwarded `main` to the K1–K3 commit,
  then built K4 (next appointment as a booked visit with the doctor, printed on the receipt; coming back fills in that
  visit; 3/6/12-month check-up reminders as follow-ups; today's appointments and due reminders on Klinika; doctor picker
  in the calendar) and K5 (Finances balance: Meta patients vs Klinika patients vs others, all advertising on Meta). EN, IT
  and SQ texts; 12 new tests (499 in all); tried in the browser. Pushed to `develop` and `main`.
- **2026-12-10 (Klinika finished)** — Wrote the Albanian texts (`locale/sq/translations.py` reuses `run()` of the Italian
  filler; 0 missing on Klinika pages, menu, layout, login) and compiled the Italian ones. Added the QR page to the security
  test's list of public pages and a PRIVACY.md line. Tried it in the browser (PC and phone size): fixed the receipt time
  (now the time it was saved, not of printing) and made the first name required on the form. 487 tests pass; image builds
  with `segno`. Merged `claude/klinika` into `develop`; not deployed.
- **2026-12-09 (Klinika)** — Owner asked for a quick way for staff and doctors to register local patients (photos of
  DentalSoft as the model): asked 8 questions, decisions in `docs/PLAN_KLINIKA.md` (receipt + A4 copy, fiscal invoice stays in
  DentalSoft with its NIVF typed in; doctor list, no doctor logins; Albanian third language; Xprinter on USB; staff land on
  Klinika; QR opens the full receipt; Meta vs local balance by lead vs new button; menu name Klinika). Built K1–K3 on branch
  `claude/klinika` (21 of 22 new tests pass; the last waits for the Albanian texts). Owner stopped for the day before the
  Albanian texts, the full test run and trying it.
- **2026-12-08/09 (Claude Code Cloud, third paper folder)** — Owner uploaded ~539 photos, twice (#969 and #970; 1,078 waiting). Read only #969, one subagent per 150-photo batch (4 batches, one paused by the usage limit and resumed): 144 + 144 + 143 + 87 = **518 patient files marked Read, 0 errors**; #970 untouched (539 photos waiting; owner to Skip). 14 dated payments recorded; extra dated rows only in notes, to add by hand: Reshe Dyrmishi 10,000 ALL 24.02.2020 + 10,000 ALL 27.02.2020; Mirjana Basha 2,000 ALL 31.08.2021, 4,500 + 2,500 + 500 ALL 01.09.2021; Lorena Kallushi 2,000 + 3,500 ALL 10.08.2021; Elisabeta Mosku 6,000 ALL 04.04.2022; Fajar Çelo 2,000 ALL 08.02.2021 (Luli 969_444 "paguar 70,000", day cut off: note only). Owner: joined same-person pairs are fine; Demolli 969_202/203 = same person. New page types added to PATIENT_FILE.md reading rules (biodent card, more x-ray centres, stamps, prescription slip, diet sheet, several payments per card, duplicate uploads). No code changed.
- **2026-12-02 (Claude Code Cloud)** — Backups on the live site failed with `ClientError 403 … HeadObject: Forbidden`. Cause in the code: every new photo cost 3 HeadObject requests on the B2 backup bucket (our "already there?", django-storages' own "exists" before saving, the size re-check); ~1,000 new paper-file photos meant ~3,000, over B2's free 2,500 Class B requests a day. Fixed: the backup bucket may overwrite (copies are named by content), no per-photo checks, so a backup now makes 3 checks in all; a 403 shows a plain hint (Caps & Alerts or the key). BACKUPS.md has a "403 Forbidden" section. The Sunday restore test still downloads every photo (one Class B request each), so the owner should raise the B2 Class B cap. 467 tests passing. Owner then added a card in Backblaze (the Class B/C daily limits disappeared; spending alerts at $10/$11) and **Back up now = OK at 15:49 (3,147 files)**.
- **2026-12-01 (sales pitch)** — Owner asked for a recorded pitch to sell the CRM to 21 doctors, made entirely by Claude. Made up the decisions (name Kartela, founding offer €49/month, date 15 Jan 2027; no invented DREAM numbers or testimonials), wrote the English script and answer sheet, added `load_pitch_demo` (45 made-up leads, Marco Rossi's story; 4 tests, 464 passing), ran a separate demo copy on :8001, recorded Marco's story with Playwright, made the AI voice (Kokoro, local) and rendered the video and A4 handout in `Downloads/Dental CRM/Pitch/`.
- **2026-12-01 (Claude Code Cloud, second folder)** — Owner then pressed Approve all (same last names are fine as separate family members) and the reader key is off. Read all 505 new paper file photos (loose files #484 and #485) through the reader key in 9 batches: 483 patient files marked Read, 0 photos waiting, nothing approved. #485 repeats the first 160 photos of #484 (re-photographed cards, marked "photographed twice"). 24 files got a dated payment; undated amounts went into the note. Added x-ray envelope/form, Consenso and duplicate-upload notes to the page types in PATIENT_FILE.md; docs only.
- **2026-12-01 (Claude Code Cloud)** — Owner asked to accept all 306 read paper files. Added **Approve all read files** (Owner only, chunks of 15 from the page, owner's same-name/other-phone rule, files with problems stay Read and are listed); 457 tests; on `develop`.
- **2026-11-30 (Claude Code Cloud, batches 4–9)** — Read all 318 remaining paper file photos through the reader key (6 batches, 306 patients marked Read, 0 photos waiting); nothing approved yet. Payments recorded only from a dated 'paguar'/Pagesa row; undated amounts went into the note, unclear readings into Unsure.
- **2026-11-30 (Claude Code Cloud, reader key)** — Added the Owner-only reader key (status / next batch / results with `Authorization: Bearer`, nothing else; 453 tests) and deployed it (`main` = `88ccf58`). The network-secret form refuses the sslip.io address (it contains an IP), so the key is in the environment variable `PAPER_READER_KEY`; a new session picks it up.
- **2026-11-30 (Claude Code Cloud, later)** — Pulled develop (175 patients approved live, 318 photos left in loose file #2). The cloud session cannot open the live site (network policy blocks the host, and it needs the Owner login), so no batch was read here. Added the PRIVACY.md note on AI-assisted reading of paper files (plan step 8); docs only, on `develop`.
- **2026-11-30 (Claude Code Cloud)** — Checked Gemini's paper files steps 1–3 (sound; its Italian texts moved into `translations.py`). Fixed a real bug: login/logout listeners were weak references and could stop recording logins in the history. Built steps 4–6 of `PLAN_PAPER_FILES.md` (results upload via `apply_read_results`, one-by-one loose upload + sliced batches, review screen with Approve/Skip/Back to waiting, `import_row` with "other" photos, reading steps in `PATIENT_FILE.md`). 448 tests passing; pushed to `develop`, not deployed.
- **2026-11-30** — Old paper patient files: read the owner's samples (Eda & Gelda card, DREAM cartella + preventivo medico), built `import_paper_cards` (patients, photos into Documents, paid amounts as payments, Italian/Albanian phones, safe twice) and `crop_card_tops`, tested end to end on a throwaway database; tests green. Agreed plan in `docs/PLAN_PAPER_FILES.md`: Owner-only page, Claude Code reads in batches (no API), keep read vs approved fields; own model not now.
- **2026-11-26** — Preventiv PDF rebuilt in the reference form chosen by the owner (our data, our colours, Carlito font); tests updated, 412 passing; pushed.
- **2026-11-21** — Checked Hetzner (backups ok, no firewall, Coolify ports public, SSH password login on) and the live site (HTTPS, headers, login everywhere: ok; 29 new treatments arrived; PDF builds in ~2 s). Security review of 0c78eb7..a9c9362: no findings. Code-review fixes pushed (`572f829`): leave-without-saving question, "Not saved yet" after a failed save, real price per line only when standard prices are shown, price-list refresh only after using the link, dead autosave code removed, warranty seeding via `recorder.system()`.
- **2026-11-18** — Preventivi save only with Save; 29 further treatments + price-list page at the end of every PDF; warranty PDF on new installs; new PDF page 1 after the clinic's model (pushed `a9c9362`).
- **2026-11-18** — New local work environment: fresh clone, `.env` with new secrets (`COMPOSE_PROJECT_NAME=dentalcrm-dev` to keep it apart from the older clone), Docker stack built and running, 89 migrations applied, 399 tests passing. Switched to `develop`, read README, ROADMAP, spec §1–26 and the code; added this CLAUDE.md and the session-reminder hook.
