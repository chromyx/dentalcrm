# Kartela · Master plan (the one plan)

Updated 2026-12-19. One page that tells any Claude session what is built, how we work and what to do next without
asking. Detail lives in the files it points to; this file only orders the work. Codex's product plan of 2026-12-18
(`docs/kartela/MASTERPLAN.md`) is kept as a reference: what is still open from it is in §4 C below.

## 1. How we work now (owner, 2026-12-19)

- **Codex has no usage. Claude works alone, one writer at a time.** No more two seats, no parallel branches.
- **One branch: `develop`, then `main`.** Every step: `git pull` on `develop` → build → full `pytest` green → commit
  on `develop` → push `develop` → fast-forward `main` to `develop` → push `main`. No `claude/<item>` side branches,
  no "Ready for review" waits. If a session is started on another branch, switch to `develop` first.
- **Live only after Redeploy:** pushing `main` deploys nothing. The owner presses Redeploy on **every** clinic in
  Coolify (DREAM `dentalcrm-app`, duka `duka-app`); the operator panel is updated over SSH from the owner's PC
  (CLAUDE.md "Current status" has the steps). Working rule 0: every clinic runs the same commit.
- When Codex is back it **reviews** what is on `develop` (KONTROLLI.md); it does not write in parallel.

## 2. Where we are (2026-12-19)

**Live:** DREAM (clinic #001, free pilot, Pro), duka (free pilot, Klinika) and the operator panel all answer
`/health/` ok on 2026-12-19. Release R1 = `51a169d`; the owner then set `KARTELA_PAYPAL` on both clinics and
redeployed (`main` = `f52cdcc` + docs). The version shows on the panel once Coolify's "Include Source Commit in Build"
is on for each resource.

| Area | What is built | Where |
|---|---|---|
| Base CRM (Milestone A) | Login security, patients and leads, patient file (6 tabs), price list, preventivi + PDF, visits, payments, backups + restore tests, EN/IT/SQ | `docs/ROADMAP.md` |
| Klinika (front desk) | New patient in one screen, tooth chart, price later, pay all/part/later, 80mm receipt + QR, calendar with doctors and chairs, check-up reminders, reception queue, waiting list | `apps/clinic`, `docs/PLAN_KLINIKA*.md` |
| Money (F1–F3) | One ledger per currency, credit, refunds, owner corrections, day and month close, doctor pay (own work minus its costs, or a wage), what doctors owe each other, clinic costs, lab bills by e-mail | `apps/finance`, `docs/kartela/DOCTOR_PAY.md` |
| Lab scans (L2) | Scan e-mails and WeTransfer filed on the patient by name (new patient made when nobody has it), ZIP kept privately | `apps/clinic/scans.py`, `docs/LAB_SCANS_SETUP.md` |
| Reminders (N1) | WhatsApp/SMS reminders built, **off** (no WhatsApp Business number); the free WhatsApp button works | `apps/clinic/whatsapp.py` |
| Kartela as a product (P1–P2, Stage 5) | Operator panel, packages Klinika €39 / Pro €79, modules on/off, free pilot / trial / paid-until / must pay now, new clinic from the panel, pause + pay window (IBAN, PayPal) | `apps/core`, `docs/KARTELA_RUNDOWN.md` |
| Pilot prep (Stage 6) | Login lock per device, support entry from the panel, clinic health on the panel, switches (lab mailbox, waiting list, follow-ups), permissions per person, import with opening debt/credit, release rehearsal, **U1 Kartela look**, **R1 live**, PayPal card links | `docs/PLAN_TO_SELL.md` Stage 6 |

## 3. Start of every session

1. `git pull` on `develop`. Read `CLAUDE.md` (rules + Session log), then this file.
2. Tell the owner in 3 lines where we left off and which item below you take.
3. **Tests without Docker (cloud):** install PostgreSQL 16+ and gettext, create a database, set `DATABASE_URL`
   (and `DJANGO_SECRET_KEY`, `REDIS_URL`), then `pytest` (`pytest.ini` forces `config.settings.test`). Full suite
   green before every commit (about 1,390 tests on 2026-12-19).

**What a cloud session cannot do** (leave to the owner or the PC session): open the live sites with a login, press
Redeploy, set Coolify variables (the credential form refuses the `…sslip.io` host), update the operator panel image,
anything in the owner's Chrome (PayPal, Meta, Google, banks), render videos. When live data is needed, ask the owner
for a screenshot or text, never a password. Never: fiscal receipts (the owner's own project), secrets in chat or repo.

## 4. The queue, in order (take the first item not done; tick it here with date + commit)

### A. Open bugs from the whole-app review (`docs/REVIEW_2026-12-18.md`)
Checked 2026-12-19: none of these is fixed yet (items 1–2 of Money and 1 of Access were fixed on 18 Dec). Each fix
gets a test that fails before it.
- [ ] Money 5: doctors credited for prepaid work not done yet (`finance.services.applied_events`, no `status=DONE`).
- [ ] Money 6: treatments with no doctor give their money to the other doctors (`work_split`).
- [ ] Money 3: a booked visit from a preventiv can change currency in Klinika.
- [ ] Money 4: "to be paid at the next visit" keeps the euro value of the day it was written.
- [ ] Money 7–9: resend of "Pay what is owed" says nothing saved; double press saves two "next visit" rows (request
      key); visit numbers reused after archiving (`visits.services.next_number`).
- [ ] Access 2–4: Admins see Owner-only people on Today/Calendar; History shows their notes/payments; doctor-code
      lockout beaten by parallel requests (atomic counter).
- [ ] Access 6–7: operator panel must refuse `http://` clinic addresses; lab mail routing trusts any
      `Authentication-Results` line.
- [ ] Daily use 1–9: idle logout loses Klinika typing; failed WeTransfer download leaves no trace; two backups at once;
      Unlink during a ZIP download; Google reconnect doubles events; nightly jobs outside `recorder.system()`; Klinika
      home and Patients list slow down; loading bar stays after a download.

### B. Money in for Kartela
- [ ] **Owner first:** one real payment with an Albanian card on the €39 PayPal link, then refund it.
- [ ] **PayPal paid-until by itself** (after that test works): PayPal webhook (REST app keys typed by the owner in
      Coolify) on the operator panel → `core:clinic_billing` for the clinic in the payment's reference.
- [ ] **Paddle** (automatic monthly card subscriptions): waits for the `kartela.al` domain.
- [ ] IBAN, bank name, e-mail into `docs/legal/` and `KARTELA_IBAN` when the owner sends them.

### C. Still open from Codex's product plan (`docs/kartela/MASTERPLAN.md`)
Not built. Codex's notes say OP01 and OP02 were made in its local copy, but they were **never pushed**: nothing of
them is in the repo. Ask the owner before each one (prices and rules are the owner's decisions).
- [ ] **OP01 Kartela e-mail on the panel:** operator sender + a separate SMTP per clinic, "test" button, last 30
      results; today each clinic uses its own `EMAIL_URL` in Coolify.
- [ ] **OP02 operator protection:** 2FA with a recovery code on the operator panel, a private note per clinic card,
      a timed restore drill.
- [ ] **INF:** daily counts per clinic without names (patients, photos, scans, staff, disk, job lag) for the capacity
      decision at clinic 3.
- [ ] **PR price catalogue:** Solo / Klinika / Dental Tourism, founding prices, doctor seats. Today: €39 / €79.
      Owner decides the prices first.
- [ ] **SHOP:** 14-day trial without a card, one catalogue for the website and an in-app Shop, order reference,
      exactly one clinic and one activation per order.
- [ ] **ACC01:** monthly export for the accountant (orders, fees, refunds, bank reference).
- [ ] **DIG:** paid digitisation of paper files (Basic / Complete) and a Kartela Scan phone app: after a 100-file trial.
- [ ] **SCAN:** scan storage allowance per package, reminder at month 4, archive/export before month 6.
- [ ] **WA / ADS:** lead → visit → revenue trace per campaign; 10 % ad-management fee report.
- [ ] **WEB12:** website by role (reception, doctor, tourism), demo + one trial button, SQ/EN/IT; old personal names out
      of public pages once the domain is bought.
- [ ] **ID13 final rehearsal:** a made-up clinic from the ad to export and restore.

### D. Product steps not started (`docs/ROADMAP.md`, `docs/PLAN_TO_SELL.md`)
Ask the owner before each one starts; propose the smallest version.
- [ ] B6 rest: treatment plans from an accepted preventiv (partly done as 1.3), simple reports.
- [ ] D2 follow-up rules (+2 / +7 / same-day), checked against the decisions of 2026-10-28 first.
- [ ] B8 global search + quick actions.
- [ ] F3 hardening: second security pass, a Settings → Data page (live DATA.md).
- [ ] B2 conversion history on the timeline; B3 custom fields (only if a clinic asks).
- [ ] 4.6 weekly fixes from DREAM's "Notes to Kartela" (the owner pastes them).

### E. Waiting on the owner (do not start; remind once per session if relevant)
- Coolify: "Include Source Commit in Build" on each resource; `EMAIL_URL` on duka; the operator panel retag to the
  live commit (PC session).
- The PayPal card test (B) and the accountant's answer on whose account PayPal is.
- 3.7 Albanian pitch and how-to videos: the voice choice. C3 financing: the partner. E4 WhatsApp chats: a decision.
- Parked desk tabs (ROADMAP "Parked"). The owner's own list: `docs/OWNER_LIST.md`.

## 5. End of every step

Tick it above (date, commit), tick `docs/PLAN_TO_SELL.md` if it is there, add a Session log line in `CLAUDE.md`, push
`develop`, then `main` when green. Tell the owner in plain words what changed and that it is live only after
**Redeploy on every clinic** in Coolify.
