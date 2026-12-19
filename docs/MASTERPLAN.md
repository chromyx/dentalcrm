# Kartela · Master plan (Codex's IDs, with what is done)

Updated 2026-12-19. The IDs are Codex's (`docs/kartela/MASTERPLAN.md`, 18 Dec 2026). Each one says what is **done**,
what is **not done** and what blocks it. ✅ done · 🟨 partly · ⬜ not started. Problems found by the review and the
test suite are in §5. The owner's priority now: **ID7 WEB12, the marketing website, finished fast** (§4).

## 1. How we work (owner, 2026-12-19)

- Codex has no usage: **Claude works alone**, one branch: `develop`, then `main` when the full suite is green.
- Live only after the owner's **Redeploy on every clinic** in Coolify (DREAM `dentalcrm-app`, duka `duka-app`); the
  website (`kartela-website`) has its own Redeploy; the operator panel is updated over SSH from the owner's PC.
- Cloud sessions: `git pull` on `develop`, read `CLAUDE.md` and this file, take the first open item of §4.
  Tests without Docker: PostgreSQL 16+, `DATABASE_URL`, `DJANGO_SECRET_KEY`, `REDIS_URL`, then `pytest`.
- Never: fiscal receipts (the owner's own project), secrets in chat or repo, Coolify/PayPal/Meta changes from a cloud
  session (the owner does those).

## 2. What works today (live on DREAM and duka, 2026-12-19)

| What | How it works |
|---|---|
| Klinika front desk | New patient in one screen, tooth chart, price now or later, pay all/part/later, 80mm receipt with QR, check-up reminders, reception queue, waiting list |
| Calendar | Doctors in colours, chairs, drag to another day, day view per doctor, print; one-way to Google Calendar |
| Money | One ledger per currency, credit, refunds, Owner corrections, day and month close, doctor pay (own work minus its costs, or a wage), doctors' debts to each other, clinic costs |
| **Lab scanner by e-mail** | The lab's e-mail or WeTransfer is read from the Lab mailbox; the scan goes to the patient by name (new file + follow-up when nobody has the name, review when two have it); the ZIP (up to 1 GB) is kept privately. Live test on DREAM 18 Dec: 574 MB and 572 MB ZIPs filed |
| **Lab bills by e-mail** | The lab's PDF bill arrives, is checked for duplicates and becomes clinic costs after a look |
| **PayPal** | Paused or due clinics see "Pay by card or PayPal" (€39 / €79 links, card without a PayPal account). The paid-until date is still set **by hand** on the panel |
| Pay window | Paused clinic: IBAN (when sent), amount, WhatsApp button with the message written |
| E-mail | Password reset, e-mail confirmation, 08:00 alert to the Owner, Notes to Kartela: DREAM sends; **duka has no `EMAIL_URL`** |
| Operator panel | Clinics list, packages Klinika €39 / Pro €79, modules, free pilot / free until / paid until / must pay now, new clinic, support entry (60 min, logged), clinic health (worker, backups, restore test) |
| Safety | Login lock per device, per-person permissions, History of every change, nightly encrypted backups, weekly restore test |
| Patients in | Excel/CSV import with opening debt and credit; old paper cards read by Claude (1,472 approved) |
| Languages | Whole program in Albanian, Italian, English; preventivi and receipts in the patient's language and currency |

## 3. Codex's IDs: done and not done

| ID | Status | Done | Not done |
|---|---|---|---|
| **ID1 · OP01 e-mail** | 🟨 | Each clinic sends with its own `EMAIL_URL`: reset, confirmation, alerts, notes | E-mail page on the operator panel (sender, SMTP per clinic, test button, last 30 results); `EMAIL_URL` on duka. Codex built this locally and **never pushed** it |
| **ID2 · OP02 protection + restore** | 🟨 | Nightly encrypted backups (B2), weekly restore test, restore on another server rehearsed (14 s) | Operator 2FA + recovery code, private note per clinic card (Codex's local work never pushed) |
| **ID3 · INF capacity** | 🟨 | Clinic health on the panel: worker, backups, restore test, "last known at" | Daily counts per clinic without names, capacity and cost per clinic, the server decision at clinic 3. Version shows empty until Coolify's "Include Source Commit in Build" is on |
| **ID4 · PR / SHOP** | 🟨 | Packages €39 / €79, modules on/off, free pilot, free until a date, paid until, must pay now, pause + pay window, PayPal card links, new clinic from the panel, "your plan is now Pro" window | PayPal sets paid-until by itself; Solo / Tourism catalogue and founding prices; doctor seats; self sign-up trial; in-app Shop with order reference; Paddle (waits for kartela.al) |
| **ID5 · DIG / SCAN** | 🟨 | Lab scans by e-mail + WeTransfer to the patient by name; lab bills to costs; paper cards read in batches; import with balances | Kartela Scan phone app; priced digitisation packages; scan storage allowance and month-4/6 reminder; structured migration from DentalSoft |
| **ID6 · WA / ADS** | 🟨 | Meta leads (wait for the clinic's Meta steps), ad spend, Campaigns, cost per lead, Patients from Meta, WhatsApp button with the message written; automatic reminders built but **off** | WhatsApp Business number / Manager access; SMS provider; lead → visit → revenue per campaign; 10 % ad-management report |
| **ID7 · WEB12 website** | 🟨 | Live at kartela.2.28.204.105.sslip.io: Kartela look, working demo in the browser, features by person, Codex's three plans and founding prices, 14-day trial by WhatsApp, Kartela e-mail, no personal details | See §4: English + Italian, search/share preview, screenshots, domain kartela.al |
| **ID8 · B** | ⬜ | — | Joint review after A |
| **ID13 · final rehearsal** | 🟨 | Update + rollback rehearsed on made-up data (`docs/kartela/RELEASE.md`) | Full run of a made-up clinic from the ad to export and restore |

### Priority A (Codex's release checks)

| IDs | Status |
|---|---|
| A01 recovery | ✅ backups, restore tests, other-server rehearsal |
| A02 operator 2FA | ⬜ |
| A03 production e-mail | 🟨 DREAM yes, duka no, no panel page |
| A04 automatic clinic setup | 🟨 panel makes the clinic and its steps; the Coolify resource is made by hand |
| A05 trial | 🟨 "free until" set by the operator; no self sign-up |
| A06 paid activation | 🟨 paid-until by hand; PayPal button live |
| A07 permissions | ✅ roles, per-person permissions, modules per package |
| A08 operator health | ✅ |
| A09 accounting export | ⬜ (general data exports exist) |
| A10 competitor migration | 🟨 Excel/CSV import with balances |
| A11 Android capture | ⬜ |
| A12 scan matching | ✅ by name, WeTransfer, review on two names |
| A13 lab finance | ✅ lab bills by e-mail, duplicates refused |
| A14 calendar changes | 🟨 drag, one-way Google; not two-way |
| A15 WhatsApp | 🟨 button yes, automatic off |
| A16 advertising performance | 🟨 spend, cost per lead; no revenue per campaign |
| A17 multilingual quotations | ✅ SQ / IT / EN, lek / euro |
| A18 Italian receipt QR | ✅ receipt QR in the patient's language |
| A19 patient signatures | ⬜ consent forms print on paper |
| A20 Shop offers | 🟨 plan-change window only |
| A21 website checkout | ⬜ |

## 4. Next: ID7 WEB12 website, fast

1. ✅ 2026-12-19 Prices: Codex's catalogue (owner): Solo 1.290 L (990 L founding), Klinika 2.490 L (1.900 L),
   Dental Tourism €69 (€49); founding price for the first 10 clinics for 12 months; yearly = 2 months free.
2. ✅ 2026-12-19 "Try free for 14 days" everywhere (header, plans, steps); the form opens WhatsApp with the request
   written; the operator makes the clinic from the panel ("free until"). Self sign-up later (A05).
3. ✅ 2026-12-19 Contact e-mail kartelamail@gmail.com; company name, NIPT and address off the site (owner).
4. ⬜ English and Italian versions (language switch), the demo included.
5. ⬜ Search and share preview: description, Open Graph image, favicon set, sitemap.
6. ⬜ Real screenshots of the demo clinic (made-up data) where they help.
7. ⬜ Domain kartela.al when AKEP answers (`docs/DOMAIN_AND_WEBSITE.md` C); Google Business Profile (owner).
**Mismatch to solve (ID4):** the panel's packages and the PayPal links are still Klinika €39 / Pro €79; the site now
shows Solo / Klinika / Dental Tourism. Needs the owner's OK: new packages on the panel (Solo; 5-doctor limit) and new
PayPal links for the new amounts (made in the owner's PayPal).

Then: §5 problems, then ID4 PayPal paid-until by itself (after one real Albanian-card payment), then ID1/ID2.

## 5. Problems to solve

**Test suite (run 2026-12-19 on `develop` `5c7cecb`, cloud, PostgreSQL 16):** 1,390 passed, 0 failed, 0 skipped. Only
warning: WeasyPrint wants HarfBuzz-Subset in a future version (Dockerfile, not urgent). Browser tests (`e2e/`) need
Docker and were not run here. The suite is green, so the problems below are the ones the tests do not cover yet:
each fix adds the test that catches it.

From the whole-app review (`docs/REVIEW_2026-12-18.md`), still open on 2026-12-19:
- Money 3–9: preventiv visit can change currency; "pay at next visit" keeps the old rate; doctors credited for prepaid
  work not done; treatments with no doctor go to the other doctors; resend says nothing saved; double press saves two
  rows; visit numbers reused after archiving.
- Access 2–4, 6–7: Admins see Owner-only people on Today/Calendar/History; doctor-code lockout beaten by parallel
  requests; panel accepts `http://` clinic addresses; lab mail trusts any `Authentication-Results` line.
- Daily use 1–9: idle logout loses Klinika typing; a failed WeTransfer download leaves no trace; two backups at once;
  Unlink during a ZIP download; Google reconnect doubles events; nightly jobs outside `recorder.system()`; Klinika home
  and Patients list slow down; loading bar stays after a download.

From production (owner's side): version empty on the panel ("Include Source Commit in Build"); duka without
`EMAIL_URL`; operator panel not yet on the latest commit; PayPal paid-until by hand; WhatsApp automatic off (no
Business number); Meta leads wait for the clinic's Meta steps; `kartela.al` waits for AKEP.
