# Plan — from today to a CRM ready to sell (written 2026-12-12)

The one plan from now until the CRM ("Kartela") can be sold to other clinics. It gathers what is open in
`ROADMAP.md`, `PLAN_2026-12-11.md` §6, `PLAN_LAB_EMAIL.md`, `FISCALIZATION_BRIEF.md` and `NEW_CLINIC.md`.
A "session" means one working session with Claude (about half a day). Tick steps here as they are done.

**The rule for the order:** DREAM uses every part for real first. Only what works at DREAM gets sold.

---

## Stage 0 — DREAM uses what exists (owner, this week)

- [ ] Redeploy in Coolify after each push (done 2026-12-12 for the evening changes; again for the share % change).
- [ ] Settings → Doctors: give each doctor a code (4–8 digits).
- [ ] Settings → Clinic details: NIPT, address, phone, website (they print on receipts and PDFs).
- [ ] Settings → Price list: lek prices for Klinika; tidy the duplicates (Sbiancamento €90/€120, the two cleanings,
      the crown with an English name).
- [ ] Xprinter at reception (PLAN_KLINIKA K6): print one receipt, check the smaller logo.
- [ ] Consent form texts (Settings → Preventiv texts, kind "Consent form").
- [x] Paper files: approve the read ones, skip the rest and the duplicates, merge the same-person pairs (2026-12-12).
- [ ] Read the Albanian screens and write down odd words.

## Stage 1 — Finish DREAM's daily work (about 6–8 sessions)

| # | What | Why | Size |
|---|---|---|---|
| 1.1 | **"Done by" on the Visit edit page** (today only in Klinika) | Doctors' money right for every visit | ½ session |
| 1.2 | **Doctor's monthly statement** (PDF: treatments, paid, owed, payouts) | Doctors trust the numbers | 1 session |
| 1.3 | **Treatment plans from an accepted preventiv** (B6): the plan becomes visits step by step, ticked when done | Last piece of the dental record | 1–2 sessions |
| 1.4 | **Calendar:** drag to move, a day view with one column per doctor, print the day | Reception uses it all day | 1 session |
| 1.5 | **Lab mailbox** (PLAN_LAB_EMAIL): scans open a patient file; the monthly lab bill becomes clinic costs | Asked 2026-12-12 | 2 sessions |
| 1.6 | **C2 rest:** travel bookings become expenses by themselves; the €3,000 "included services" setting | Finances complete | ½ session |
| 1.7 | **Balances from DentalSoft** in the import (needs one real export file from the clinic) | Switching off DentalSoft | 1 session |

## Stage 2 — Solid and safe (about 4–5 sessions)

| # | What | Size |
|---|---|---|
| 2.1 | **F3 hardening:** security review of the whole program, login limits, file checks, headers, dependency updates | 1–2 sessions |
| 2.2 | **E1 health page:** Meta, Google Calendar, WhatsApp, backups, last restore test, in one place, plus an e-mail to the owner when something breaks | 1 session |
| 2.3 | **G1 tests on phone and computer** (the main paths clicked through automatically) | 1 session |
| 2.4 | **G2 acceptance:** go through `ACCEPTANCE.md` with the clinic, fix what fails | 1 session + clinic time |
| 2.5 | Close A11: the .al domain on the CRM, clinic details filled | owner + ½ session |

## Stage 3 — Company and paperwork (owner, starts now, runs in parallel; weeks)

- [ ] **Company (shpk) with a NIPT**, bank account. Needed to invoice clinics and for fiscalization.
- [ ] **Register as software producer and maintainer** on e-Albania (VKM 239/2020). Without it no clinic may fiscalize
      with Kartela.
- [ ] **Accountant:** confirm dental care is VAT-exempt (VAT law art. 51) and how our own invoices to clinics work.
- [ ] **Terms of use + data processing agreement** (law 124/2024 on data protection: health data is special; the
      clinic owns the data, we process it). A lawyer reads it once.
- [ ] **Name check** for "Kartela" (trademark, domain kartela.al or similar).
- [ ] **Price:** €49/month founding offer (from the pitch) or decided again; yearly discount; what setup costs.
- [ ] **Meta App Review and Google verification**, only if other clinics will use Meta leads / Google Calendar
      (DREAM works today because it is our own app).

## Stage 4 — Fiscal receipts (after Stage 3 registration; 3–5 weeks of work)

Full brief in `FISCALIZATION_BRIEF.md`. In short:
1. Phase 1 assessment (no code): the tax office's specification, the clinic's certificate, business unit, devices.
2. Build: the certificate stored encrypted, NSLF signing, sending each receipt, NIVF and the tax office QR on the
   receipt, the daily cash deposit, sending later when the internet is down, corrective invoices.
3. Test on the tax office's test system.
4. Live at DREAM, replacing DentalSoft there. Run both side by side for a week first.

## Stage 5 — Make it a product (about 5–6 sessions)

| # | What | Size |
|---|---|---|
| 5.1 | **New clinic in one hour:** a script that makes a new copy (NEW_CLINIC.md checklist made automatic: keys, buckets, first admin) | 1–2 sessions |
| 5.2 | **Parts per clinic:** the international part already switches off; check every screen for a clinic without it; local-only demo | 1 session |
| 5.3 | **Help inside the program:** short Albanian help on each page ("?"), and 5 short screen videos | 1 session + videos |
| 5.4 | **Demo site** with made-up Albanian patients (like `load_pitch_demo`, local clinic version) | ½ session |
| 5.5 | **Website / landing page** for Kartela: what it does, price, "ask for a demo" | 1 session |
| 5.6 | **Billing:** monthly invoice to each clinic (bank transfer), a reminder, the copy paused after a grace period | 1 session |
| 5.7 | **Pitch in Albanian** (today's recorded pitch is in English) | 1 session |

## Stage 6 — Pilot (1–2 months)

- 1–2 friendly clinics, free or half price for the first month, in exchange for honest feedback.
- Weekly check: what they could not do, what confused them. Fix it before selling more.
- Their import (DentalSoft/Excel) is the real test of Stage 1.7.

## Stage 7 — Sell and keep it running

- Founding offer to the 21 doctors from the pitch list.
- Updates: one push to `main` reaches every clinic (Auto Deploy); DREAM first, others a day later.
- Each clinic: own server or project, own backups, monthly restore test (already automatic).
- Support: the credit at the bottom of every page; agree on hours and answer times.

---

## Rough time line (if about 3 sessions a week)

| When | What |
|---|---|
| December 2026 | Stage 0, Stage 1, company paperwork started |
| January 2027 | Stage 2, Stage 5.1–5.4, registration under way |
| February 2027 | Stage 4 fiscalization (once registered), Stage 5.5–5.7 |
| March 2027 | Fiscal receipts live at DREAM, pilot clinics start |
| April–May 2027 | Selling |

The slowest part is the paperwork (company + producer registration), not the program. Start it now.

## Decisions the owner still owes

1. Price and what is included (setup, support, hosting).
2. The name: Kartela or another.
3. Which 1–2 clinics pilot it.
4. Automatic WhatsApp reminders: a second phone number for it, or the free button only.
5. Hosting per clinic: own server (≈ €6–9/month each) or several clinics on one server.
