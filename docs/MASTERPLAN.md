# Kartela · Master plan: one list

Updated 2026-12-19 (evening). **One list, in order.** The owner says "work on #N"; Claude does that one item
(fix + test + full suite green), pushes `develop` → `main`, ticks it here and stops. Codex's plan
(`docs/kartela/MASTERPLAN.md`, 18 Dec) is the source of the product IDs; it is reference only.

How we work: Claude alone, one branch `develop`, then `main`. Live only after the owner's Redeploy of every clinic in
Coolify (DREAM `dentalcrm-app`, duka `duka-app`; the website `kartela-website` has its own Redeploy). Never: fiscal
receipts (owner's project), secrets in chat or repo, Coolify/PayPal/Meta changes from a cloud session.

## 0. Where the repo is (2026-12-19)

- `develop` = `main` = `fb927ba` (+ this plan). The app code is the same as `f52cdcc`, which **DREAM and duka run**
  (Redeploy 19 Dec). The operator panel runs `51a169d` (same code without the PayPal button, which it does not need).
- Since `f52cdcc` only docs and `website/index.html` changed. The website's new prices are live **only after the
  Redeploy of `kartela-website`**.
- **Full test suite today: 1,390 passed, 0 failed** (cloud, PostgreSQL 16). Browser tests (`e2e/`) need Docker,
  not run here. The problems in §2 #1–#14 are the ones the tests do not catch yet: each fix adds its own test.

## 1. What is done

### ✅ Works live and is tested (used at DREAM or checked live, plus automated tests)

| What | Proof |
|---|---|
| Klinika front desk: new patient in one screen, tooth chart, price now or later, pay all/part/later, 80mm receipt with QR | Used daily at DREAM; Xprinter print 10 Dec |
| Patients and the patient file (6 tabs), merge of two files | Live; 5 merges done 12 Dec |
| Old paper cards read by Claude | 1,472 approved live |
| Preventivi with PDF in Italian and euro | Real preventivi since November |
| Calendar | Live check 10 Dec |
| Lab scans by e-mail and WeTransfer, to the patient by name | Live test 18 Dec: 574 MB and 572 MB ZIPs filed |
| Nightly encrypted backups + weekly restore test | Green on DREAM and duka (panel health, 19 Dec) |
| Operator panel: DREAM and duka, packages, free pilot, health | Live 19 Dec |
| E-mail from DREAM (08:00 alert to the Owner) | Arrived 18 Dec |
| Whole program in Albanian, the Kartela look | Live (R1, 19 Dec) |
| Website with the working demo | Live; new prices after its Redeploy |
| Release update | R1 done live 19 Dec (rollback rehearsed on made-up data) |

### 🧪 Built and passes Claude's tests, not yet used for real

| What | Where |
|---|---|
| Money: one ledger per currency, credit, refunds, Owner correction of a payment, day and month close | Finances, patient Money tab |
| Doctor pay (own work minus its costs, or a wage), doctors' debts, doctor codes for their own money | Finances → Doctors |
| Clinic costs; lab bills by e-mail → check → cost | Finances, Lab mailbox |
| Import from Excel/CSV with opening debt and credit | Settings → Data → Import patients |
| Per-person permissions, support entry (60 min, logged), login lock per device, feature switches | Settings → Users / Features, operator panel |
| Pay window on a paused clinic + "Pay by card or PayPal" (€39 / €79 links) | Shows on a paused or due copy |
| Password reset by e-mail, e-mail confirmation | Login → "Forgot password?" |
| Local preventivi in Albanian and lek; treatment plan from a preventiv, orthodontic chart, a note per treatment, chairs, drag in the calendar, day view per doctor | Visits tab, Klinika, Calendar |
| Reception queue, waiting list, quotation follow-ups | Klinika tabs |
| Google Calendar one way; Meta leads (wait for the clinic's Meta steps); automatic WhatsApp reminders (off: no Business number) | Settings |
| Demo copy (`load_local_demo`), data exports | `docs/DEMO.md`, Settings → Data |

### 👤 The owner tests (in this order; each one takes minutes)

1. **PayPal:** pay €39 once with a real Albanian card through the link (logged out), check the card form appears, then refund.
2. **Website:** Redeploy `kartela-website`, open it on the phone: prices, "Provo falas 14 ditë" opens WhatsApp.
3. **Password reset on DREAM:** Login → "Forgot password?" with a user whose e-mail is confirmed → the link arrives.
4. **Login lock per device:** 5 wrong passwords on the phone → the PC still logs in.
5. **Support entry:** panel → DREAM → support entry → it opens, then History shows it.
6. **Finances → Doctors** for this month: do the numbers match what each doctor did? (Wait for #1 first.)
7. **Owner correction:** the next time a payment is typed wrong, open it on the Money tab → "Change or remove" → check the Money tab.
8. **Lab bill:** forward one real lab PDF bill to the Lab mailbox → Lab bills → it becomes one cost.
9. **Doctor codes:** Settings → Doctors, a code each; Staff → Finances opens only that doctor's money.
10. **duka e-mail:** after `EMAIL_URL` is set, Settings → System check is green.

## 2. The one list: what we do next, in order

Problems first (Claude fixes, each with a test), then money in, then the product. Owner jobs are in §3.

| # | What | From |
|---|---|---|
| 1 | Finances → Doctors crashes when a planned visit has no date (and blocks the month close); doctors are paid for prepaid work not done yet | Review Money 5 |
| 2 | A visit that came from a preventiv can switch to lek in Klinika: a €500 deposit then counts as 500 L | Money 3 |
| 3 | "Pay at the next visit" keeps the euro rate of the day it was written, not the day it is paid | Money 4 |
| 4 | Treatments with no doctor give their money to the other doctors | Money 6 |
| 5 | Finances boxes (expense, clinic cost, payout, take payment) read "10.000" as 10 | Money 2 (rest) |
| 6 | Double press on "pay at the next visit" saves two rows; a resent "pay what is owed" says "nothing saved" though it was; visit numbers reused after archiving | Money 7–9 |
| 7 | Admins see Owner-only people on Today, the Calendar, waiting preventivi and in History | Access 2–3 |
| 8 | The doctor-code lockout can be beaten with many tries at once | Access 4 |
| 9 | Klinika loses what was typed when the idle logout comes (~32 min) | Daily 1 |
| 10 | A failed WeTransfer download leaves no trace (links expire in ~7 days); Unlink during a download | Daily 2, 4 |
| 11 | Two backups or restore tests at the same time break each other | Daily 3 |
| 12 | Google Calendar reconnect doubles every event; nightly jobs write history as "system" | Daily 5–6 |
| 13 | Klinika home and the Patients list slow down as patients grow; loading bar stays after a download; app icon resized on every request | Daily 7–9, Access 5 |
| 14 | Operator panel accepts `http://` clinic addresses; lab mail trusts any `Authentication-Results` line | Access 6–7 |
| 15 | **Plans and PayPal = the website:** panel packages Solo (1 doctor), Klinika (5 doctors), Dental Tourism (no limit) instead of Klinika €39 / Pro €79; the doctor limit enforced; **one fixed PayPal link per plan, shown with that plan's description** on the website plan cards and in the in-app pay window (owner makes the links, see below) | ID4, PR |
| 16 | IBAN and bank in the pay window (owner sends them) | ID4 |
| 17 | PayPal payment sets paid-until by itself (after test 1 above) | ID4, A06 |
| 18 | E-mail page per clinic on the operator panel: sender, SMTP, test button, last 30 results | ID1, A03 |
| 19 | Operator 2FA with a recovery code; a private note on each clinic card | ID2, A02 |
| 20 | Website in English and Italian, share preview (description, image, favicon, sitemap), real demo screenshots | ID7 WEB12 |
| 21 | Monthly export for the accountant (date, order, clinic, plan, period, currency, amount, rate, fees, refunds, bank reference) | ACC01, A09 |
| 22 | Daily counts per clinic (no names) and capacity per clinic, for the server decision at clinic 3 | ID3 INF |
| 23 | Self sign-up for the 14-day trial from the website (makes the clinic, owner approves) | A04–A05, SHOP |
| 24 | Website checkout and in-app Shop with an order reference | A20–A21, SHOP |
| 25 | Later (Priority B, after a real need): two-way Google Calendar, revenue per campaign, patient signatures, Kartela Scan phone app, scan storage limits and the 4/6-month reminder, WhatsApp Business automation, SMS | A11, A14–A16, A19, ID5, ID6 |

### Website prices and the PayPal links (#15)

On the site now (`website/index.html`, section "Çmimet"; all "/ muaj, pa TVSH"):

| Plan | Monthly | First 10 clinics, 12 months | What it says |
|---|---|---|---|
| Kartela Solo | 1.290 L | 990 L | One doctor and one assistant; patients, chart, appointments; 80mm receipts with QR; nightly backup |
| Kartela Klinika | 2.490 L | 1.900 L | Up to 5 doctors; all of Solo; each doctor's money, debts, cash; lab scans and bills by e-mail |
| Kartela Turizëm Dentar | €69 | €49 | Unlimited doctors at one place; all of Klinika; preventivi in Italian and euro; Facebook/Instagram leads, campaigns; WhatsApp reminders with the clinic's Business number |

Yearly: 2 months free. Owner's job: make one fixed PayPal payment link per plan (PayPal → Pay & Get Paid → Payment
Links & Buttons), named like the plan, with that plan's description, and send the links to Claude; Claude puts each
on its plan card and in `KARTELA_PAYPAL`. **PayPal has no lek:** the Solo and Klinika links must be in euro. Codex's
rule (lek ÷ 91) gives 990 L ≈ €10.88, 1.290 L ≈ €14.18, 1.900 L ≈ €20.88, 2.490 L ≈ €27.36; the owner picks the
round amounts. The €39 and €79 links stay until DREAM and duka move to the new plans.

## 3. Owner jobs (not Claude's)

- Redeploy `kartela-website` (new prices). Coolify: "Include Source Commit in Build" on each resource (the version
  shows empty on the panel). `EMAIL_URL` on duka.
- PayPal: the links for #15; ask the accountant whether the PayPal account must be the company's.
- Send the IBAN and the bank name (#16). `kartela.al` when AKEP answers (`docs/DOMAIN_AND_WEBSITE.md` C).
- DREAM setup still open in `docs/OWNER_LIST.md` A (doctor codes, clinic details, lek prices, consent texts).
- Fiscal receipts: the owner's own project.

## 4. Done log (ticks)

- 2026-12-19 WEB12 steps 1–3: Codex's prices, 14-day trial everywhere, Kartela e-mail, no company details on the site.
