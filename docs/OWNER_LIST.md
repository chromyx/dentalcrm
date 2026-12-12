# Owner's list — what only the owner does (since 2026-12-12)

Claude's build work is in `docs/PLAN_TO_SELL.md`; this file is the owner's side. How to sell: `docs/HOW_TO_SELL.md`.
**Start with `docs/KARTELA_RUNDOWN.md`:** the whole business in one file (addresses, how a clinic buys, how we
charge, adding a clinic, what is left in order).

## A. DREAM uses what exists (this week)

- [x] Redeploy in Coolify after each push.
- [ ] Settings → Doctors: a code (4–8 digits) for each doctor.
- [ ] Settings → Clinic details: NIPT, address, phone, website.
- [ ] Settings → Price list: lek prices; tidy Sbiancamento €90/€120, the two cleanings, the crown with an English name.
- [ ] Xprinter at reception: print one receipt (smaller logo).
- [ ] Consent form texts (Settings → Preventiv texts, kind "Consent form").
- [x] Paper files: all approved or skipped, same-person pairs merged (2026-12-12).
- [ ] Tomin Prençi → Edit details → Second phone +355 69 283 2350.
- [ ] Extra dated payments from the paper cards (list in CLAUDE.md, session 2026-12-08/09).
- [ ] Read the Albanian screens, note odd words; Albanian names in the price list.
- [ ] Give Admin to whoever works with Italian leads.
- [ ] Settings → Backups: press "Test a restore now" once and check it says OK.
- [ ] A11: the domain: buy `kartela.al`, Cloudflare DNS, DREAM moves to **dream.kartela.al** keeping the old address
      for printed QR codes (KARTELA_RUNDOWN §2–3a).
- [ ] Send Claude one DentalSoft export (for the balances import) and the lab's e-mail address (lab mailbox).

## B. Company and paperwork (start now; weeks)

- [ ] Company (shpk) with a NIPT and a bank account.
- [ ] Accountant: VAT on Kartela's invoices to clinics; dental care VAT-exempt?
- [ ] Terms of use + data processing agreement (law 124/2024): a lawyer reads Claude's draft once.
- [ ] Name check "Kartela" (trademark, domain such as kartela.al).
- [ ] Price decided (see HOW_TO_SELL.md).
- [ ] Meta App Review / Google verification only if other clinics need Meta leads or Google Calendar.
- [ ] **Invoices to clinics** (fiscal, like C): Kartela only knows the paid-until date. Each month: send the invoice,
      and when paid set `PAID_UNTIL` (YYYY-MM-DD) in that clinic's Coolify and Redeploy. Without it a copy never pauses.
- [ ] **Website** (`website/index.html`, 3.5): check the prices (€39 / €79 written there now), then put it online for
      free on Cloudflare Pages (drag the `website` folder) with the domain; the demo button opens WhatsApp.
- [ ] **Demo site** (3.4): a cheap copy made with `new_clinic demo --demo` (NEW_CLINIC.md), then `load_local_demo`.
- [ ] **Health e-mails** (2.2): `EMAIL_URL` in Coolify for DREAM (Gmail app password), then Settings → System check.
- [ ] **Pilot** (Stage 4, `docs/PILOT.md`): choose the clinic (D3); in its Coolify set `DEVELOPER_EMAIL` and `EMAIL_URL`
      so "Note to Kartela" reaches you; each week look at Settings → Usage and Notes to Kartela.

## C. Fiscal receipts — the owner's own project

Decision 2026-12-12: fiscalization is the owner's own project, outside Claude's build list. Background notes the
owner wrote earlier: `docs/FISCALIZATION_BRIEF.md` and `PLAN_2026-12-11.md` §6.2 (producer registration on e-Albania,
the clinic's certificate, NSLF/NIVF, the tax office QR). Until it is ready, the CRM's receipt stays the provisional one.

## D. Decisions still open

1. Price and what is included (setup, support, hosting).
2. The name: Kartela or another.
3. ~~Which 1–2 clinics pilot it.~~ **Decided 2026-12-12: DREAM is the pilot and customer no. 1** (KARTELA_RUNDOWN §3).
4. Automatic WhatsApp reminders (needs a second number) or the free button only.
5. Hosting per clinic: **proposed 2026-12-12:** DREAM stays on its server; new clinics share a second server
   "kartela-1" (8 GB, 4–6 clinics, each its own Coolify project and database), own server only on request.
