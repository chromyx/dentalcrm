# CLAUDE.md — shared context for DREAM Dental Clinic CRM

This file is the **single source of project context**. The owner works from two PCs, a phone and Claude Code Cloud,
so nothing important may live only in a local Claude memory: write it here, in `docs/ROADMAP.md`, or in another
file under `docs/`, and push it.

## Session routine (every session, any device)

**Start:** `git pull` (on `develop`) → read this file and `docs/ROADMAP.md` → tell the owner in **3 lines** where we left off.
**Cloud sessions (Claude Code online):** after that, take the next item in `docs/MASTERPLAN.md` (the ordered queue).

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
- Tests live in `apps/<app>/tests/test_*.py`. Baseline on 2026-12-12: **589 passed**.
- On Claude Code Cloud (no Docker): a PostgreSQL server must be available and `DATABASE_URL` set before `pytest` will run.

## Current status (2026-12-19)
**R1 pilot release live 2026-12-19:** DREAM, duka and the operator panel all on `51a169d` (pilot prep + the
Kartela look; `docs/PLAN_TO_SELL.md` Stage 6). Then the owner set `KARTELA_PAYPAL` on DREAM and duka and redeployed
(`f52cdcc`, PayPal card button). **Plan and queue: `docs/MASTERPLAN.md`; Claude works alone on `develop` → `main`.**
Earlier history below.

### Status of 2026-12-17
**Kartela launch ✅ 2026-12-17:** `main` = production = **`f4a6a35`** (released from `codex/kartela-launch`). `develop`
was reconciled the same day: it holds `main`'s code exactly plus these notes (the release had already taken `d8a4254`
file by file: A9 brought in, A10–A12 already there, A5–A7 replaced by L2, L1b and N1; `docs/kartela/DOREZIMI.md`,
"Bashkimi me d8a4254"). Owner deploys in Coolify: pushing `main` does **not** start a deploy (the GitHub webhook never
fires), press Redeploy. **Later on 2026-12-17 `main` = `develop` = `35037f4`, live:** the owner merged password recovery (PR #3), Claude
merged the clinics-page Payment box into it, the owner redeployed DREAM (healthy on `35037f4`) and Claude switched the
operator panel to `kartela-operator:35037f4` (retagged from Coolify's web image; `accounts 0003` applied; dump
`/opt/kartela-operator/operator-before-35037f4.dump`, old compose `compose.yaml.f4a6a35`). **To update the operator
panel after a DREAM Redeploy:** dump its db, `docker tag <coolify web image>:<sha> kartela-operator:<short>`, change
`image:` and `SOURCE_COMMIT` in `/opt/kartela-operator/compose.yaml`, `docker compose up -d panel` (it migrates).

- **DREAM = clinic #001 ✅ (2026-12-17):** the separate operator panel (https://operator.2.28.204.105.sslip.io,
  `/opt/kartela-operator` on the server, image `kartela-operator:f4a6a35` retagged from Coolify's web image, login
  `bergi`) holds DREAM with installation `996c9ada…` confirmed, provisioned, **free pilot** (no review date yet) and
  **Pro package v1** delivered; DREAM reports plan pro, billing `pilot` (never paused), 6/6 modules on.
  `KARTELA_CONTROL_KEY` is set in Coolify; its copy `/root/kartela-001.key` goes to the owner's password manager, then
  is deleted. Paddle waits for the domain; the website (`kartela-website`) is on `26cb40c` since 2026-12-17 20:17 UTC (new design with the demo).
- Before the Kartela launch: `main` = `develop` up to `3fb8d9f` (backup fix pushed to main 2026-12-02; owner deploys in Coolify); work happens on `develop`. **The CRM is live** (Coolify on Hetzner, deployed 2026-11-20).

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
  **Doctors' money:** Finances → Doctors (since 2026-12-12 no share %: a doctor earns what patients paid for the
  treatments they did; "% for the patient's own doctor" is set on each patient, Details → Edit; payouts; doctor owes doctor). Waiting: fiscal receipts once the company is registered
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

**Business rundown for the owner: `docs/KARTELA_RUNDOWN.md`** (DREAM = pilot and customer no. 1 at dream.kartela.al,
clinics at `<name>.kartela.al`, monthly invoice + paid-until date). **Stage 5 ✅ (2026-12-13):** terms + DPA drafts
(`docs/legal/`), Settings → **Kartela clinics** (`core:clinics`, only with `KARTELA_OPERATOR=true`; each copy answers
with its `KARTELA_CONTROL_KEY`), website container (`website/Dockerfile`). **The owner has a company (NIPT), bank
account and accountant; `kartela.al` asked from AKEP.** Until the domain: website at `kartela.2.28.204.105.sslip.io`,
then the move in `docs/DOMAIN_AND_WEBSITE.md` C. Website live at `kartela.2.28.204.105.sslip.io` and Settings → Kartela clinics on (2026-12-13).
**Next:** owner: `EMAIL_URL` (Gmail app password), delete the temporary Coolify token, the kartela.al move when AKEP
answers; Claude: building number/IBAN/e-mail into `docs/legal/` when sent, 4.6
weekly fixes from DREAM's notes (Settings → Notes to Kartela), the design pass (Kartela look in the app); 3.7 videos wait
for the owner's voice choice. The owner's
jobs (DREAM setup, company, paperwork, **fiscal receipts = the owner's own project, never on Claude's list**) are in
`docs/OWNER_LIST.md`; selling: `docs/HOW_TO_SELL.md`.

## Joint plan with Codex (owner, 2026-12-12)
One product, DREAM = pilot 001. The shared plan, acceptance tests and the independent check log live in
`docs/kartela/` (ROADMAP.md, PROVAT.md, KONTROLLI.md); **who holds the pen is in `docs/kartela/DOREZIMI.md`**.
Only one AI writes to the repo at a time; the other reads, reproduces and verifies. Codex works on `chatgpt/*` branches
and opens PRs that Claude reviews and merges. Codex leads P1, L1, F2, N1, Q1, U1; Claude leads K0, P2, F1, F3, K1, L2,
R1. No direct change to production.
**Since 2026-12-19 (owner): Codex has no usage, Claude works alone, one branch: `develop`, then `main`** (no seats,
no side branches; full `pytest` green before each push). The one plan and queue: `docs/MASTERPLAN.md`. The two-seat
period of 18–19 Dec is history at the top of `docs/kartela/DOREZIMI.md`.

## Working rules
0. **Every update goes to every clinic** (owner, 2026-12-18): all copies (DREAM `dentalcrm-app`, duka `duka-app`,
   the operator panel, any new clinic) run the same code and features, unless the owner says a feature is for one
   clinic only. After pushing `main`: the owner Redeploys **every** clinic resource in Coolify, Claude updates the
   operator panel (retag, Current status), then checks that each copy runs the same commit.
1. **Phase loop** (ROADMAP "How each step works"): **Explain** (what and which decision is needed) → **Build** (models, services, screens, EN + IT text) → **Test** (all tests pass, failures fixed) → **Owner tries it** (plain steps, desktop and phone) → **Lock in** (commit, docs updated, roadmap ticked).
2. **Tests before every commit:** `docker compose exec web pytest` must be green. New behaviour gets tests; tests must not depend on today's date.
3. **Never float money:** `Decimal` amounts with a `currency` (EUR or ALL); every payment/cost keeps its EUR value **frozen at the rate of its day**; currencies never mixed in one total; a quotation is never revenue.
4. **Private file storage only:** patient files go through `apps/core/storage.private_storage()`, are served only behind login (never a public or guessable URL), originals kept byte for byte; never in `static/`.
5. **Every change audited:** register models with `apps.audit.recorder.register(Model)` in the app's `ready()`. **Never** use `queryset.update()` or `bulk_create()` on audited models (they bypass the log). Work the CRM does by itself runs inside `with recorder.system():` and stays out of the history (decision 2026-10-28). No secrets in audit entries.
6. **Archive, don't delete**; sample data is labelled and removable; business rules live in `services.py`, inside transactions; views stay thin.
7. **Secrets** only from `.env` / hosting variables; never commit `.env`, never print secrets.
8. Every new string in EN and IT (see SETUP.md "Translations"), and SQ.
9. **Hand-over after every built step** (owner, 2026-12-12: two Claude seats work on this repo, one at a time):
   tick the step in `docs/PLAN_TO_SELL.md` with the date and where it lives in the code (files, URL names), add a
   Session log line here, fix **Next**, then commit and push to `develop` (and `main` when tests are green) **right
   away**, before starting the next step. The other seat starts with `git pull` and must find everything it needs in
   these files.

## Session log

- **2026-12-19 · One list, problems first (Claude).** Owner: one clean list of what is done and what to do, problems
  first, numbered to pick one at a time; website prices shown; PayPal: one fixed link per plan with its description
  (the owner makes the links). `docs/MASTERPLAN.md` rewritten: where the repo is, done in three groups (works live /
  passes Claude's tests only / the owner's 10 tests), the one list #1–#25 (#1–#14 the open review problems, each
  checked still in the code; #15 plans + PayPal links; then Codex's IDs), prices, owner jobs. PayPal has no lek: the
  Solo/Klinika links must be in euro (lek ÷ 91, owner rounds). Full suite on `fb927ba`: **1,390 passed, 0 failed**.
  Page for the owner updated: https://claude.ai/artifact/SAXZQ9YK3hs8w5UscoEPSp. Next: the owner picks #N (#1 first).
- **2026-12-19 · Website: Codex's prices, 14-day trial, Kartela e-mail (Claude).** Owner's answers: Codex's catalogue on
  the site (Solo 1.290 L / 990 L, Klinika 2.490 L / 1.900 L, Dental Tourism €69 / €49; founding price 12 months),
  14 days free, contact kartelamail@gmail.com, company name and NIPT off the site. `website/index.html`: three plans,
  "Provo falas 14 ditë" on every button, the WhatsApp request asks for the trial. Checked at 1280/390 px, no errors.
  Live only after Redeploy of `kartela-website`. Open: panel packages and PayPal links still €39/€79 (owner's OK).
- **2026-12-19 · Master plan on Codex's IDs + full suite (Claude).** Owner: the plan must follow Codex's IDs with
  what is done, what works (PayPal, the lab scanner by e-mail…), what is not, and the problems; the marketing website
  first. `docs/MASTERPLAN.md` rewritten that way (ID1–ID8, ID13, A01–A21, what works today, WEB12 steps + the owner's
  decisions, problems). Full suite on `develop` `5c7cecb` in the cloud: **1,390 passed, 0 failed** (e2e not run).
  Page for the owner: https://claude.ai/artifact/SAXZQ9YK3hs8w5UscoEPSp. Next: WEB12 after the owner's 4 answers.
- **2026-12-19 · One master plan, one branch (Claude).** Owner: Codex has no usage, Claude works alone, everyone on
  `develop` then `main`; post the master plan so the owner sees what is done. `docs/MASTERPLAN.md` rewritten as the one
  plan: how we work, what is built (table), the queue (review bugs, money in, what is open from Codex's
  `docs/kartela/MASTERPLAN.md` (OP01/OP02 were never pushed), product steps, owner items). Codex's plan marked
  reference only; DOREZIMI's two-seat rule marked history. Owner set `KARTELA_PAYPAL` on DREAM and duka and
  redeployed (Coolify lists a variable only once the deployed compose file has it: first Redeploy, then the value,
  then Redeploy). DREAM, duka and the operator panel answer `/health/` ok. Master plan page for the owner (artifact).
- **2026-12-19 · Master plan for cloud sessions (Claude).** Owner: "push a masterplan so Claude can work online".
  `docs/MASTERPLAN.md`: start routine without Docker, what a cloud session cannot do, the ordered queue (review bugs,
  PayPal paid-until by itself, product steps, owner-waiting items), end-of-step routine. Linked from the start routine.
- **2026-12-19 · Clinics pay Kartela with PayPal (Claude).** Checked in the owner's Chrome (read only): the PayPal
  business account already exists; PayPal's Albania fee page says an AL account receives (4.69% + €0.35 from the
  EU) and withdraws to an Albanian bank (536 lek). Owner chose "clinics pay Kartela" and "people must enter a card"
  (PayPal.me needs a PayPal login, so not that). With the owner's yes Claude made two PayPal payment links in the
  owner's account (€39 Klinika, €79 Pro; PayPal + Debit/Credit card; "PayPal account optional" is not offered on this
  account, but logged out the link shows "or pay with card"). The "How to pay" window has **Pay by card or PayPal**
  for Owner/Admin: `_pay` picks the link of the clinic's monthly price from `KARTELA_PAYPAL` ("39=<link> 79=<link>",
  in `docker-compose.prod.yml`; values in OWNER_LIST). Checked at 1280/375 px; full suite green. Paid-until still by
  hand. Open (OWNER_LIST): the variable on every clinic + Redeploy, one real Albanian-card test, the accountant on
  whose account it is. Docker here had no free networks: tests ran in a one-off container on `dreamdentalcrm_default`.
- **2026-12-19 · Release R1 live (Claude).** Owner redeployed: DREAM and duka on `51a169d` (healthy, 0 pending
  migrations, both free pilot); operator panel moved to `kartela-operator:51a169d` (dump `operator-before-51a169d.dump`,
  old compose `compose.yaml.5bda2e9`; accounts 0004, core 0033/0034, finance 0024 applied). Each clinic's Admin kept
  merge/refunds/schedule. The panel reads both copies' health (worker 19 s, backups and restore tests OK; duka's one
  failed backup is the 17 Dec first try). Open: the version shows empty because Coolify passes `SOURCE_COMMIT` empty
  (owner: turn on Coolify's "Include Source Commit in Build" per resource); the device fix waits for the first real
  logins to confirm live.
- **2026-12-19 · U1 design pass (Claude).** Owner approved the look on the canvas "Kartela look · design pass"
  (https://claude.ai/artifact/RQ6pXERvG4mTXS2UTZ4FUP) and asked it for every clinic. One block at the end of
  `static/css/app.css` (delete it to go back): softer cards, light pill + rose dot for the open menu item, card-tab
  tabs with a rose stripe, pill tabs on the front desk, soft number boxes, 44 px buttons; button labels never break
  mid-word on phones. Checked at 1280 and 375 px (10 main pages, none wider than the phone). 1389 tests pass.
- **2026-12-19 · Pilot prep built (Claude; three builder agents, each branch reviewed and merged here).** On
  `develop`/`main` `61f3951`, not live until Redeploy: login lock per device (`core.middleware.client_ip`); support
  entry from the operator panel (`core.support`, one-use 2-minute link, `kartela-support` Admin 60 min, History,
  minutes per clinic; core 0033); clinic health on the panel (`ManagedClinic.last_health`, core 0034); switches for lab
  mailbox, waiting list, quote follow-ups (Settings → Features); per-person permissions (refunds, corrections, merge,
  exports, schedule; `accounts.privileges`, accounts 0004; Admins keep merge/refunds/schedule); import with opening
  debt and credit (`Payment.Status.OPENING`, finance 0024; never money received); doctor-pay check (no bugs) and the
  owner's rule: **a refund never shrinks the lab cost**; paid old debt = received that day; no double bookings.
  Release rehearsed on made-up data both ways (`docs/kartela/RELEASE.md`). 1389 tests pass. Next: design pass (U1).
- **2026-12-19 · Seat 1: production check, each device apart (Claude).** Read-only check (KONTROLLI.md "Seat 1 ·
  production check"): DREAM and duka on `5bda2e9`, both free pilot (DREAM's package Pro v2 at €39, asked), nightly
  backups OK, restore tests OK 17 Dec, duka has no `EMAIL_URL`. Found: behind the proxy every device looked like one, so
  5 wrong passwords locked a user out everywhere; fix `apps.core.middleware.client_ip` on branch
  `claude/real-client-ip` (1363 tests pass), waiting for Seat 2's review. Operator panel moved to
  `kartela-operator:5bda2e9` (dump `operator-before-5bda2e9.dump`, old compose `compose.yaml.6735ecf`): all three
  copies on the same commit.
- **2026-12-18 · Chairs, parked desk tabs, whole-app review (Claude).** Owner: "add chairs". Chairs already existed
  (Settings → Clinic → Chairs, K1b, picked on the calendar's "+" and on an appointment); now Klinika's next
  appointment has a chair box (only when the clinic has chairs; `RegisterForm.next_chair`, `record_visit(next_chair=)`)
  and the calendar shows the chair (💺, week and day view). Owner: hide "WhatsApp replies", "Messages" and "Requests to
  doctors" for now: `apps/clinic/desk.py` `PARKED` (pages still open by address; ROADMAP "Parked"). Whole-app review in
  `docs/REVIEW_2026-12-18.md`; fixed from it: an Admin taking a payment wiped the visit's discount (and refunds' price
  cuts); "10.000" typed as a price or payment saved 10 (`core.money.plain_amount` / `AmountField`); the duplicate
  warning showed Staff hidden people's contacts. Tests added; full suite green.
- **2026-12-18 · Pay by IBAN on a paused copy; two Claude seats instead of Codex (Claude).** Owner: a paused clinic
  must see how to pay by IBAN (not in Codex's plan, so built now). `templates/partials/pay_window.html` opens by itself
  on every page of a paused copy (Close; "How to pay" on the red bar opens it again; the "subscription has ended"
  warning has the same button): payee, bank, IBAN with Copy, the amount (Owner/Admin only, from the package), the
  description "Kartela <clinic>", and a WhatsApp button with the message already written. Details from
  `settings.KARTELA_BANK` (`KARTELA_PAYEE` = Denilda Turhani, `KARTELA_IBAN`, `KARTELA_BANK`; listed in
  `docker-compose.prod.yml`). **No IBAN yet**: until the owner sends it, the window asks for the bank details on
  WhatsApp. Context: `core.context_processors._pay`. Tests `apps/core/tests/test_pay_window.py`; checked at 375 and
  1280 px in SQ. Codex is down: its remaining plan is split between two seats working at the same time, each reviewing
  the other (top of `docs/kartela/DOREZIMI.md`). The owner's screenshot showed DREAM live with "Kartela is paused".

- **2026-12-18 · Lab scans by WeTransfer, by themselves (Claude; Codex's unfinished attempt left nothing on disk).**
  Owner: Kartela makes the patient and keeps the scan, nobody by hand. `scans.transfer` reads WeTransfer's notice
  ("lab@example.com sent you arta hoxha via WeTransfer", straight or "Fwd:"), filed only when the sender and
  the "sent you" address are both Lab mailbox addresses; the title is the name (small letters fine), nobody with it →
  new patient + follow-up. Only the transfer's own link is kept (not WeTransfer's help/legal links, no tracking part).
  `scans.fetch_transfer` / task `clinic.fetch_transfer` downloads the transfer (one ZIP, ≤1 GB, streamed, byte for
  byte) next to the link, 5 retries, then the link stays. Documents shows ZIP files. Tests in `test_l2_scans.py`; the
  real 572 MB transfer went through end to end in a throwaway test DB (30 s). Also: every patient name on Klinika's
  home opens the file. Second real format (a doctor forwarding "besa kodra", a Gmail with a transfer link):
  a lower-case subject name counts when the e-mail carries a transfer link. The mailbox now asks IMAP only for unread
  mail FROM the lab/bill addresses, so Kartela's own Google mail in kartelamail@gmail.com stays unread.
  Then: Gmail opened by a person marked the scan read and Kartela skipped it, so the mailbox now reads the lab's mail of
  the last 14 days, opened or not, skipping handled Message-IDs (`lab._known`). Operator panel moved to
  `kartela-operator:6735ecf` (dump `operator-before-6735ecf.dump`, old compose `compose.yaml.35037f4`). Owner's rule:
  every update to every clinic (Working rule 0). Duka is on the Klinika package, DREAM on Pro: asked the owner.
  **Live test on DREAM (327389b, mailbox on, 18 Dec evening):** a doctor's forwarded scan e-mail (already opened in
  Gmail) was filed on the existing patient with its 574 MB ZIP; a forwarded WeTransfer notice for a patient not yet in
  Kartela made the file + follow-up and its 572 MB ZIP (25 s) on R2. DREAM's lab addresses: WeTransfer's sender, the
  lab, one scan sender and two clinic forwarders (Settings → Lab mailbox). Then the owner's phone screenshots: a web
  address pasted as a patient's name pushed every page wider than the phone. Fixed: `.content { overflow-wrap:
  anywhere }`, phone rules for page-head buttons, the calendar's doctor picker, Finances periods/dates (20 pages
  checked at 375 px, none wider); name boxes refuse web addresses (`people.forms.no_link`, IT/SQ). Owner's question
  about two patients the owner could not find: every search finds both; one payment shows as credit (no visit yet), the
  other patient never had a payment saved.
  Then the owner: an Owner-only way to change and remove payments, on every clinic. A saved payment's page shows
  "Change or remove (Owner only)" (`finance:payment_correct`, link on the Money tab): new amount / method + a reason;
  it goes through `ledger.correct` (a reversal, plus the new amount posted again), so the row is never edited and
  closed days, receipts and reports stay right. Admin/Staff get 403. Tests `apps/finance/tests/test_owner_correct.py`.
- **2026-12-18 · False "Background worker: no answer (RuntimeError)" alert e-mail (Claude).** Now that e-mail works,
  the 08:00 alert reached the Owner (bergishkembi7@gmail.com). Cause: `system_check.alert_owner` runs as a worker task
  and pinged the worker, and Celery forbids waiting on a task inside a task. The worker was fine; backups were green
  (not in the e-mail). Fix: the alert skips the worker ping, and the subject and body name the clinic
  (`ClinicSettings.name`). Test in `apps/core/tests/test_health.py`; full suite green. Live after the owner's Redeploy.
- **2026-12-17 · Website redesign with a working demo (Claude, branch `claude/gracious-kowalevski-1658bb`).** Owner: make
  kartela…sslip.io simple, show what Kartela does, a demo that works after the clinic enters its data, prices edited
  later. `website/index.html` rebuilt: the hero is a mini-Kartela in the browser (nothing saved or sent): the clinic's
  name on a folder tab, steps 1 Klinika juaj (name, doctors, logo, price list that may stay empty) → 2 Pacient i ri
  (doctor, tooth chart, one-tap treatments, "Pret çmimin") → 3 Llogarit totalin (missing price, pay all/part/later,
  80mm receipt prints with the clinic's name/logo) → 4 Takimi (week calendar in doctor colours, check-up reminder,
  WhatsApp text) + Financat; features by person (Recepsioni / Doktori / Pronari); Si fillohet, Çmimi (€39/€79 as
  before) and the WhatsApp form kept. Checked at 1440, 1024 and 390 px, no console errors. Owner: "send it":
  pushed to `develop` and `main` (`26cb40c`). The owner's first Redeploy went to `duka-app` (project duka, now
  on `26cb40c`); Claude then pressed Redeploy on `kartela-website` (dentalcrm-db → production; branch main, commit HEAD):
  live 20:17 UTC. A website change needs that resource's own Redeploy.
- **2026-12-17 (evening) · Everything pushed (Claude).** Owner: "push once and for all". Every session of the day was
  already on `develop` and `main` except the demo (`claude/busy-lumiere-e189ea`: 2 commits + its last notes), now merged;
  a stray `junit.xml` it had committed under a broken `C:` path removed. Then the owner: "merge it": `claude/doctor-pay-models` merged
  too (translations rebuilt; finance 0023; 1,329 tests pass). Left out: only the throwaway `kartela/kt4a-spike`. Live stays on the last Redeploy until the owner presses Redeploy in Coolify.
- **2026-12-17 · Demo copy like the real Kartela (Claude, branch `claude/busy-lumiere-e189ea`).** `load_local_demo`
  rewritten: "Klinika Dentare Demo" on the Pro package (`ClinicPackage` pro v1, no "plan changed" window), DREAM's
  seeded doctors and campaign groups removed (names from core 0029), 3 made-up doctors, 22 patients (17 lek walk-ins,
  5 still owing; 1 awaiting pricing; 2 check-ups due; 2 Italians in euro, one from a Meta lead with an X-ray), 4
  appointments today and more this week, a clinical note on every visit, 4 leads + a sent preventiv + a month of ad
  spend. Logins `pronari` / `recepsioni` / `doktori` (Staff linked to Dr. Arta Leka): `DEMO_PASSWORD` when set (the
  reset puts it back), else random, printed once; the doctor's code printed once; axes locks cleared. Refused on a
  live clinic and on a local copy with real patients; with `DEMO_SITE` the reset also removes what visitors typed in.
  `DEMO_SITE` opens the pages in Albanian whatever the browser (`core.middleware.demo_language`, `LANGUAGE_CODE=sq`).
  `purge_sample_data` now removes sample visits' receipts first (they blocked it). Two visits carry a note on each
  treatment (`VisitItem.note`) and one an orthodontic chart row. The owner's forwarded WeTransfer e-mail answered
  PLAN_LAB_EMAIL question 2: Piece 4 there (download the transfer's files, keep 3D/ZIP, upload by hand when it fails). Owner: Genti's hotmail is the lab, ~600 MB a transfer (limit 1 GB), download from WeTransfer: decided, not built. Steps for the owner: `docs/DEMO.md`. Tests
  `apps/core/tests/test_local_demo.py` (every menu page + every patient file 200 for each role); 1,319 tests pass; checked at 1280/390.
- **2026-12-17 · A note on each treatment (Claude).** Owner: "DR can add a note on each thing he did" (Mbushje –
  price – note). `VisitItem.note` (visits 0012); Klinika's visit page has a Note box under every treatment row
  (`row_note`, `clinic.forms.posted`/`treatment_rows`, saved by `visits.services.save_visit` only when posted, so the
  old visit form keeps it). Shown on the patient file's Visits tab and on Calculate the total; never on the receipt.
  Test `test_doctor_writes_a_note_on_each_treatment`. **Orthodontic chart** (owner: "kartela ortodontike"): a
  "🦷 Orthodontic visit" tick on the same page opens appliance / upper wire / lower wire / elastics / next step
  (`visits.OrthoNote`, one per visit, audited, visits 0013; `RegisterForm.ortho_note`, `record_visit(ortho=)`); the
  rows show as "Orthodontic chart" on the Visits tab. **Page loader:** a bar on top of every screen while the next
  page loads after a click or a save (`static/js/app.js`, `.page-loader`). Tried in the browser (SQ). A separate
  session makes the better demo. Pushed `ca4d880` to `develop` and `main`.
  Then **lab scans by the patient's name** (owner: "the labs won't write codes"; L2 changed): a scan e-mail without a
  code goes to the one patient named in the subject/file names (`scans.patients_named`, accents ignored), a new
  patient file + follow-up when nobody has the name and the subject clearly holds one (`scans.name_in`), waits when
  two have it ("names") or there is none ("noname"); Lab scans → Link takes a patient's name too; WeTransfer links
  kept as link documents (`scans.links`); `ScanOrder.visit` may be empty and the code prefix is optional (clinic
  0025; "Order a scan" shows only with a prefix). Setup per clinic: `docs/LAB_SCANS_SETUP.md`. Not stored yet: STL /
  ZIP files. Waiting for the owner: what "received by the clinic" means on the operator's Payment box.
  Not live until the owner presses Redeploy.
- **2026-12-17 · Doctor pay: own work minus its costs, or a wage (Claude, branch `claude/doctor-pay-models` from
  `main` ea66d21; merged the same evening, not deployed).** Owner's rule of 16 Dec. `DoctorAgreement.Method.WORK` + `SALARY` are
  the only methods offered or counted (`finance/agreements.py` `APPROVED`); old percentage rows stay, listed to review.
  Costs on the visit (`agreements._costs`) go to the doctor they name or the visit's only doctor, else listed to
  review; another currency is never converted. Finances → Doctors shows "Pay under the agreements"
  (`agreements.period_pay`); a month close keeps the month's pay (`DayClose.doctor_pay`, finance 0023), later changes
  go to the first open month. Worked example and owner's decisions: `docs/kartela/DOCTOR_PAY.md`.
- **2026-12-17 · Owner's list: front desk, Klinika payment, Settings, patients filters, clinics page (Claude, branch
  `claude/gifted-kapitsa-d420c4` = `main` 749955f + `develop` 31b722e merged).** Klinika desk pages share one tab row
  (`{% desk "<key>" %}`, `apps/clinic/desk.py`, `templates/clinic/_desk.html`: Klinika · Reception queue · Waiting list ·
  Quotation follow-ups · WhatsApp replies · Messages · Requests to doctors, with counts); reception queue and waiting
  list redesigned with WhatsApp quick links that open with the message written (`clinic_tags.wa_message`).
  Calculate the total: no "final total" box, other costs only for preventiv patients (or a visit that has them), one
  button and one press saves the payment (`views._checked_payment`: the check page only for a look-alike payment of the
  last 10 minutes), the button stays grey until every treatment has a price. Visit page: name once, "Doctor" step,
  receipt panel empty state. Settings: one "clinic at a glance" panel (details, logo, app icon, warranty, preventiv
  defaults, exchange rate) + grouped tiles; exchange rate: Bank of Albania (automatic) or Iliria'98 typed by hand
  (iliria98.com has a bot check: never read by the server), an Iliria rate stays until "Use the Bank of Albania again"
  (`exchange.from_iliria`, `update(force=True)`). "?" and K open on hover. Patient file: journey only for international
  patients; follow-ups empty state with +1 week/month/3 months. Patients: quick filters Not paid / Awaiting pricing /
  Visit planned; "Still to pay" per currency from `ledger.owing` (same as the file). E-mail: sender = the SMTP login
  when `DEFAULT_FROM_EMAIL` is empty; a test copy says the link instead of "sent". Clinics page: no "v2" (plan name
  only), the clinic's Owner/Admin sees a "your plan is now Pro" window once per new package (`ClinicPackage.
  announced_version`, core 0032, `core:package_seen`), "Must pay now" with chosen grace days (none = read-only today),
  Add a clinic with the name only (`KARTELA_DOMAIN`, new env, in docker-compose.prod.yml). Owner: "merge to main":
  `main` = `develop` = `706ed34` (with PR #4). **Not live until the owner presses Redeploy** (DREAM, then the operator
  panel as in Current status); after it set `KARTELA_DOMAIN=2.28.204.105.sslip.io` on the operator panel and `EMAIL_URL`
  on DREAM (the owner types the Gmail app password; Claude never enters it).
- **2026-12-17 · Clinics page: one "free", must pay now, owner check (Claude, by the owner's ask).** Owner: "trial is
  the same as pilot", a button so a clinic must pay without waiting for midnight, a cleaner Kartela clinics page, and
  the Steps fix. Panel: one Payment box per clinic (`core:clinic_billing` replaces `clinic_paid_until`/`clinic_pilot`):
  free with no end date (pilot, retried by itself), free until a date (trial), paid until a date, or **must pay now**
  (paid until yesterday: grace starts today; tick required). Each of the last three clears the pilot and any old
  trial date in one call (`plans.end_pilot`), only while the copy answers. New clinic form: "Free" + optional "Free
  until" (no more trial days / review date). Steps: hand steps tick themselves from the live answer and fold away
  when done; a clinic with no owner name on the panel (DREAM) counts any Owner login (`control.fetch`). No migration;
  the copy's control API is unchanged (only the operator copy needs a Redeploy). Tests in `test_free_pilot.py`,
  `test_s1_onboarding.py`, e2e `test_free_pilot.py`. Details in docs/kartela/DOREZIMI.md.
- **2026-12-17 (Kartela launch, Claude, sole writer by the owner's hand-over)** — Checked `codex/kartela-launch`
  `f4a6a35`: fast-forward from `main` `8e0714f`, 45 new migrations, no Paddle code; `core 0029` clears seed data only on
  an empty non-DREAM copy. Manual backup #61 and its restore test passed (RestoreTest #10: 66 tables, 5,335 files); #59
  is an abandoned "running" row. **Window 07:53–08:17 UTC (24 min):** proxy freeze (Traefik file, 503 for all but the
  owner's IP; kept off as `/root/launch/kartela-maintenance.yaml.off`), worker stopped, counts + migration list +
  `pg_dump` in `/root/launch/`, final backup #62 OK, `main` fast-forwarded, Coolify Redeploy by hand. **Checks:** 177
  migrations, 0 pending; every old table, money by currency, visit balances and file count identical (only the backup
  tables grew, from #62); 7 public QR receipts 200; documents 302 to login; R2 `ddc-private` signed links only (60/60
  sampled files present, unsigned 400); worker, one beat and heartbeat; 50 Owner pages 200 in a rolled-back
  transaction (quote follow-ups 404 by design until Pro + its setting). Then the operator panel `5402940` → `f4a6a35`
  (panel database dumped first) and DREAM registered as #001 (Current status). The owner reset the operator password
  (`changepassword bergi`); DREAM logins were unchanged (sessions had only idled out). Owner's founder checklist:
  https://claude.ai/artifact/GH9e3RNDEChvvYFQXFuSDy. Password reset by an admin + e-mail verification built in its own
  Claude session: PR #3 against `main` (1,300 tests passed there), not merged. Then `develop` reconciled: a merge of
  `main` that keeps `main`'s tree (the only develop-only file, `templates/clinic/lab_file.html`, A5's page, had no route
  in the release). **Open:** `EMAIL_URL`; store and delete `/root/kartela-001.key`; delete the `/root/launch/` dump after
  the 5-day pilot check.

- **2026-12-17 · Password recovery (Claude, branch `claude/password-recovery` from `main` f4a6a35).** Owner's answers: Owner-only reset,
  an unconfirmed e-mail only blocks reset e-mails, “Forgot password?” for everyone. Settings → Users: the Owner sets a new password for
  Admin/Staff, never an Owner's; recorded in the history without the password; lifts the axes lock. Login → “Forgot password?”
  (`accounts:password_reset`, `apps/accounts/recovery.py`): one-time link for 1 hour, confirmed e-mail only, sent by the worker
  (`accounts.send_reset_mail`), 3/hour per address, 10/hour per device. E-mail confirmation: `User.email_confirmed` (accounts 0003),
  signed link for 3 days (`accounts:email_confirm`), status on Users. Without `EMAIL_URL` nothing is sent and the pages send people to
  the Owner. Operator panel and paused copies let these pages through. 1300 tests pass. Not deployed.
- **2026-12-16 · Clinic feature switches (step 02, Claude, pen back to Codex).** Settings → Features (`core:features`, Owner only): the clinic switches off quotations, leads, campaigns, Meta or travel inside what its package allows. `ClinicModules` (core 0031) is the Owner's choice, `ClinicPackage` the operator's limit; `modules.enabled()` joins them. Local only, on `codex/kartela-q1`. Tests, gaps and rollback: last section of docs/kartela/DOREZIMI.md.
- **2026-12-16 · QR merge.** Main 8e0714f includes the 15 December QR decision. A4 invoices keep the selected-language QR. Visits PDFs have none. Preventivi use QUOTE_QR, off by default. Turning it off closes printed quotation links. Preserve the pilot's multilingual PDF handling. See docs/kartela/DOREZIMI.md for the owner's pilot decisions.
- **2026-12-13 (P2f + F1a, Claude; Codex reviews)** — Owner's decisions recorded (docs/kartela/F1.md §4a, F2 rule).
  P2f: automatic package/trial delivery with waits (`plans.retry_pending`, task `core.package_retry`), red warning
  after 60 min, clinic made from the panel (`core:clinic_new`, `core:clinic_steps`, safe to press twice), billing
  states trial/paid/due/grace/paused/open, own plan card on Settings, Google keeps trips when Travel is off, lead cost
  only on Campaigns, international switch = menu only, Meta gap leads flagged, `kartela_snapshot` (core 0024).
  F1a: `apps/finance/ledger.py` (per-currency balances, USD on payments, frozen cross-currency amounts, credit +
  "Use credit", duplicate warning, credit returns, immutable day close; finance 0010, core 0025). Tests
  `test_p2f.py`, `test_ledger.py`. Nothing run or committed; F1b listed in F1.md §9.
- **2026-12-12 (P2e, Claude, pen back to Codex)** — Owner gave the pen while Codex was rate-limited. Without
  Preventiva the old visit form sends to Klinika's visit and `visits:plan` is blocked; test for the Meta health check
  with Meta off; F1 step 1 built read-only: `apps/finance/reconcile.py` + `manage.py finance_reconcile` (per patient,
  payments the visits don't count: deposit without visit, other currency, paid before price, paid on free visit; money
  received per currency/month/doctor; numbers only, no names). Tests `apps/finance/tests/test_reconcile.py`. F1
  steps 2–6 wait for the owner's V1–V8. Nothing run or committed.
- **2026-12-12 (P2d + F1 plan, Claude, pen back to Codex)** — Finished P2 access: sent preventiv PDFs stay readable
  (GET only) with Preventiva off; `visits:plan_line` joins Preventiva; links to blocked pages hidden (visits tab,
  visit form, timeline, Today's Meta warning, Data → Leads Excel); Google Calendar/ICS travel events, travel and
  preventiv auto-tags and the Meta health check follow the plan; the Owner's full ZIP stays complete. Tests
  `apps/core/tests/test_modules_p2.py` and `e2e/test_plans.py`; F1 finance reconciliation planned in
  `docs/kartela/F1.md` (decisions V1–V8 wait for the owner). Nothing run or committed. Gaps in DOREZIMI P2d.
- **2026-12-12 (P2c, Claude, pen back to Codex)** — Module access, in part: `apps/core/modules.py` (`enabled()` from
  `plans.held` + `plans.effective`; no plan = legacy copy, everything on) with `ModuleMiddleware` (pages of a module
  that is off answer 403 "Not in this clinic's plan": preventivi + PDFs, leads + Excel, campaigns, Meta), lead-only
  people hidden and blocked while Leads is off, menu/Today/patient tabs/travel categories/calendar travel/search
  follow the plan, Meta and expire jobs do nothing while off. Nothing deleted. Tests
  `apps/core/tests/test_modules.py`; nothing run or committed. Gaps listed in `docs/kartela/DOREZIMI.md` P2c.
- **2026-12-12 (P2b, Claude, pen back to Codex)** — The clinic's copy receives a versioned package
  (`core.ClinicPackage`, core 0023; `core:control_package` with the key; newer stored, same = "unchanged", older or
  different = 409, invalid = 400; paid-until untouched) and the operator sends it with "Send the package"
  (`core:clinic_package_sync`, `plans.sync`), recording `ManagedClinic.acknowledged_version` only on an answer that
  matches field by field; offline stays pending. Receipt only, no module gating yet. Tests
  `apps/core/tests/test_package_sync.py` and `test_package_concurrency.py`. Codex verified 33 focused tests. Details in
  `docs/kartela/DOREZIMI.md` P2b.
- **2026-12-12 (owner's Klinika notes)** — Klinika: new step **3 Other costs** before Pagesa (Taxi / Food / Hotel /
  Other buttons, own price; `VisitItem.is_extra`, visits 0006; `clinic.forms.extra_rows`): counted in the total and
  printed on the receipt, but never a doctor's work (`finance.services.work_split` leaves their part with the clinic,
  `doctor_work` skips them). Pagesa has **Final total**: a lower number becomes the visit's discount (5.500 → 4.999 =
  −501 on the receipt; higher is refused). The receipt panel on the right was messy because `.form ul` made its lines
  flex: now name left, amount right, subtotal/discount/total. Patient file: "+ Video call" button removed (log contact
  and notes stay). Owner: e-mail alerts later; IBAN, bank and e-mail address when the domain arrives (OWNER_LIST B).
  `docs/CHATGPT.md`: how ChatGPT Pro re-checks the work and cleans the website on its own branch. EN/IT/SQ texts.
  Then ChatGPT's review of 7560d2f (7 points, all checked and fixed): paid above the total refused; prices with more
  than 2 decimals (and "nan") refused (`clinic.forms.money_ok`); Lek final total must be whole; the page rounds to
  cents, ignores a negative final total and clears it on a currency switch (typed prices stay as typed, like before).
  Calendar: "patient of <doctor>" under an appointment when the patient's own doctor (first visit) is another one,
  week and day view, plus a colour key of the doctors at the bottom. 605 tests.
  Then the owner: "Kartela must be the product, DREAM the pilot". **The program now wears Kartela:** navy side menu
  with the K mark and "kartela", the clinic (logo + name) as a tag under it, Kartela colours in `app.css` tokens,
  tab titles "… · Kartela", login page (Kartela panel, clinic logo and name above the form), phone/app icons with the
  K (`static/icons/`, made from `docs/brand/kartela-icon.svg`; a clinic's own uploaded app icon still wins), manifest
  "Kartela", help card "Kartela help" (WhatsApp). Receipts and PDFs keep the clinic's own look. Font: Inter when the
  device has it, else the system font (Inter files not added). ChatGPT's Klinika v2 brief (record work now, price
  later) answered with a proposal in `docs/PLAN_KLINIKA_V2.md`: **waits for the owner's answers, nothing built.**
  Owner then **accepted the 5 Klinika v2 proposals** (build next, steps 1–6 of `PLAN_KLINIKA_V2.md`). Login polished
  (Kartela centred, the K symbol as the first letter of "Kartela", the clinic's own logo centred above the form, no
  tagline/divider/extra text; checked at 390 and 1280). Merged ChatGPT's website PR #1 (`chatgpt/website`, only
  `website/index.html`; 605 tests). Doctors' obligations ("Detyrimet") proposed in `docs/PLAN_DETYRIMET.md`:
  **waits for the owner's answers**, built after Klinika v2 steps 1–3.
  **Klinika v2 step 1 ✅:** `Visit.pricing` (awaiting / confirmed / free), `Visit.agreed_total`, `Visit.priced_at`,
  `VisitItem.unit_price` may be empty (None ≠ 0), `VisitDoctorShare` (an agreed total shared between doctors), visits
  0007 (every old visit confirmed, zero totals too); `finance.services.visit_money` / `paid_on`; awaiting visits never
  count in `price(person)`; `save_visit(fill_prices=False)` keeps a missing price empty; `work_split` handles agreed
  totals. **Steps 2–3 ✅:** Klinika → New patient (`clinic:register`, name only; Save the patient / Save and start the
  visit) → the visit (`clinic:register_for` = `views.visit_new`: prices optional, the price list only a grey
  suggestion, typed prices cleared on a currency switch; Save the visit = awaiting, or confirmed + receipt when every
  row has a price; Save and take payment) → **Calculate the total** (`clinic:price`, `services.price_and_pay`: a price
  per treatment or one agreed total with each doctor's part, other costs, final total → discount, free, payment now /
  part / later with a date; receipt made once; a confirmed total changed only by Admin/Owner, Staff take payments;
  the visit row is locked so two clicks never pay twice). Klinika home lists "Awaiting pricing". `services.register`
  still does it all in one go for demo data. Tests: `apps/clinic/tests/test_klinika_v2.py`, e2e updated (4 passed).
  **Step 4 ✅:** patient file → Visits: newest first (planned on top), each visit's money status (Awaiting pricing /
  Unpaid / Partly paid / Paid / Free) with total, paid, left in its own currency, buttons Calculate the total / Take
  payment / Receipt, "+ New visit" opens Klinika's visit (old full form = "Visit from a preventiv"); a strip on top
  per currency (never mixed) + "N visits awaiting pricing" (`finance.services.visits_summary`). Note: the file's hero
  "Still to pay" and the Money tab still convert to euros (old `finance.services.money`), to align in step 5.
  Then the owner shared the joint plan with Codex (`docs/kartela/`). **K0 ✅ handed over at `d4291a7`:** Codex's
  findings A1, A2, A4, A8 reproduced with failing tests and fixed (A3 was already fixed), step 5 built
  (`clinic:pay_debts`, `services.pay_visits`), header "still to pay" per currency; 635 tests + e2e 4. Gaps and the
  queue in `docs/kartela/DOREZIMI.md`. Detyrimet decisions recorded in `docs/PLAN_DETYRIMET.md` §0 (built in F3).
  **Next for Claude:** verify Codex's P1 PR when it comes; write nothing until the pen comes back.
- **2026-12-13** — Owner: company with NIPT, bank account and accountant in place; e-mailed AKEP for `kartela.al`; website
  confirmed, to go on the sslip address until the domain arrives. Built Stage 5: **5.1** terms of use + data processing
  agreement drafts in Albanian (`docs/legal/`, [BRACKETS] to fill, a lawyer reads them once); **5.2** paid-until set from
  outside without a Redeploy (`core.Subscription`, core 0020; `apps/core/control.py`; `core:control_status` /
  `core:control_paid_until` answer only with `Authorization: Bearer <KARTELA_CONTROL_KEY>`, still open on a paused copy;
  `PAID_UNTIL` stays as fallback; `new_clinic` writes the key); **5.3** Settings → Kartela clinics on the operator's copy
  (`KARTELA_OPERATOR=true`, Owner only, `core.ManagedClinic` with the key encrypted; all copies asked at once; no patient
  data travels); **5.4** `website/Dockerfile` + `nginx.conf` for Coolify, footer shows company/NIPT/address once filled.
  `docs/DOMAIN_AND_WEBSITE.md`: A website today, B control page, C the kartela.al move, D company. EN/IT/SQ texts;
  595 tests (`apps/core/tests/test_control.py`). Cloud session: PostgreSQL 16 + gettext installed locally to run tests.
  Later the same day: owner gave the business (**Denilda Turhani, NIPT M11524019A, Rruga e Kavajës, Tiranë**; Kartela's
  invoices **pa TVSH**) → website footer + prices "pa TVSH", Kartela's side of `docs/legal/` filled (building number,
  IBAN, e-mail still [BRACKETS]). The operator's own copy is now the first card ("This copy", `core:own_paid_until`),
  so DREAM needs only `KARTELA_OPERATOR=true`. Owner redeployed (new pages live). Coolify itself not touched: this
  session has no browser/PC control and the credential form refuses the sslip.io host; 596 tests.
  Then the owner gave a temporary Coolify API token: Claude created the **website** resource (`kartela-website`,
  Dockerfile, base `/website`, project dentalcrm-db) → live at https://kartela.2.28.204.105.sslip.io; set
  `KARTELA_OPERATOR=true` on `dentalcrm-app`. Found and fixed: `docker-compose.prod.yml` passed only a fixed list of
  variables, so `PAID_UNTIL`, `EMAIL_URL`, `DEVELOPER_*`, `KARTELA_*`, `DEMO_*` typed in Coolify were ignored; now
  listed with defaults (`ee296e6`, test in `test_security.py`). DREAM redeployed (healthy). Token copy deleted here;
  owner deletes the token in Coolify. `EMAIL_URL` is still `consolemail://` (no e-mails until a Gmail app password).
- **2026-12-12** — Owner redeployed and asked: no share % for doctors (removed: `Doctor.share_pct` clinic 0009,
  `ClinicSettings.referral_pct` core 0018); the "% for the patient's own doctor" is now on each patient
  (`Person.referral_pct`, people 0016, Details → Edit): a doctor who works on another doctor's patient owes that % of
  what the patient paid for that work. Doctors earn what patients paid for their own treatments. Wrote
  `docs/PLAN_TO_SELL.md`, the full plan to a sellable CRM. Live (owner logged in, app browser): paper files all
  done (1,472 approved, 15 skipped: #970 duplicate, 3 no-name envelopes, 1 card photographed twice; 0 waiting/read);
  merged Qazim←Qerim Demolli, Tomin Prençi←Preçi, Dhimis←Drinias Babamusta, Myslime←Shpëtime Dedolli,
  Suela←Xhuvane Xhabrahimi. Merge now keeps the other file's phone as the second phone (Tomin's +355 69 283 2350 to be
  typed by hand on the live file, merged before the fix). Then the owner asked to keep fiscalization off Claude's list:
  `PLAN_TO_SELL.md` is now only Claude's build list, the owner's side is `OWNER_LIST.md`, plus `HOW_TO_SELL.md`.
  Built 1.1 (the visit page sets the visit's doctor and "Done by" per treatment; no box with one doctor, so Klinika's
  doctor stays) and 1.2 (doctor's statement PDF: `finance.services.doctor_statement`, `finance:doctor_pdf` for Admin,
  `finance:mine_pdf` after the doctor's code).
  Then: hand-over rule 9 (tick + code location in PLAN_TO_SELL, Session log, push at once) so the owner's second
  Claude seat can continue; **Next** now points to PLAN_TO_SELL / OWNER_LIST (the old long Next list moved there).
  Owner: "continue until 1.7". 1.3 ✅ treatment plan: the newest accepted preventiv's chosen lines on the Visits tab,
  ticked from finished visits (same treatment on its teeth, or its quantity), "+ Next visit" puts what is left on the
  next open visit without a preventiv price (or a new projected one). 1.4 ✅ calendar: drag an appointment to another
  day (same time), day view with one column per doctor, print. 1.5 ✅ lab mailbox (off until Settings → Lab mailbox is
  filled: the lab's address, a Gmail app password) and lab bill upload → check screen → clinic costs. 1.6 ✅ the
  €3,000 setting now suggests the Included-services text on a preventiv (travel bookings already are expense rows, D3).
  1.7 ✅ patient import takes **balance** + **currency** columns (old debt = one finished visit, once). Stage 1 done,
  pushed to `develop` and `main`. 2.1 ✅ security pass: Django 5.2.20 and small updates; scripts read the CSRF token
  from `<body data-csrf>` (the cookie is HttpOnly: calendar drag and the keep-alive ping were failing); lab mail only
  from a checked sender; lab bill size limit. 2.2 ✅ System check shows every connection's last result; 08:00 e-mail to
  the Owner when one is red (needs `EMAIL_URL` in Coolify). 3.1 ✅ `manage.py new_clinic` (keys + checklist in
  git-ignored `clinics/`); 3.2 ✅ a local-only clinic sees no leads, flights, Meta; 3.3 ✅ "?" help on every page.
  2.3 ✅ browser tests in `e2e/` (`docker compose --profile e2e run --rm e2e`, 4 passed); 2.4 ✅ ACCEPTANCE.md mapped to
  tests. 3.4 ✅ `load_local_demo` + nightly reset on a DEMO_SITE copy; 3.5 ✅ `website/index.html`; 3.6 ✅ PAID_UNTIL,
  reminder, grace, pause (invoices are the owner's). 3.7 🟨 Albanian pitch + 5 how-to scripts in `docs/pitch/`; the
  owner chooses the voice, then still frames, then render.
  Later (second seat): **website restyled in the Kartela brand** — the logo from the design artifact "Kartela – logo"
  saved as `docs/brand/kartela-mark.svg`, `kartela-icon.svg` and `KARTELA.md` (navy #0F1D2E, dusty rose #C4A3A3,
  Inter); `website/index.html` rebuilt in that look (K mark in the header, favicon, Klinika screen + receipt mock-up as
  the hero, same texts, prices and WhatsApp form; checked at 1280 and 390 px, no errors). The CRM itself still wears
  the clinic's look; the Kartela look in the app is for the design pass.
  Then (owner: "continue, finish the plan to pilot"): website shows WhatsApp +355683033333. **Stage 4 built:** 4.1 Note
  to Kartela (`core.Feedback`, core 0019; link under the user's name; e-mailed once to `DEVELOPER_EMAIL`; Settings →
  Notes to Kartela for the Owner; allowed on a paused copy), 4.2 Settings → Usage (week by week, last login per user),
  4.3 import with Albanian column names + empty Excel list, 4.4 What's new (`apps/core/whats_new.py`), 4.5
  `docs/PILOT.md`. EN/IT/SQ texts; 589 tests (`apps/core/tests/test_pilot.py`); pages checked in Albanian at 1280/390.
  Then the owner asked for a full rundown ("I know nothing"): wrote `docs/KARTELA_RUNDOWN.md` (DREAM = pilot and
  customer no. 1 at dream.kartela.al keeping the old address for printed QR codes; `*.kartela.al` wildcard DNS; how a
  clinic buys; monthly invoice by bank transfer + `PAID_UNTIL`; adding a clinic; what is left). `new_clinic` defaults
  to `<name>.kartela.al` (5.0). Stage 5 proposed in PLAN_TO_SELL (terms + DPA draft, paid-until page, all-clinics page).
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
