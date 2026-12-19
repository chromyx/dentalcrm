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
- [ ] A11: the domain: `kartela.al` asked from AKEP (2026-12-13), then Cloudflare DNS, DREAM moves to
      **dream.kartela.al** keeping the old address for printed QR codes (`DOMAIN_AND_WEBSITE.md` C).
- [ ] Send Claude one DentalSoft export (for the balances import) and the lab's e-mail address (lab mailbox).

## B. Company and paperwork (start now; weeks)

- [x] Company (shpk) with a NIPT and a bank account (2026-12-13).
- [x] Accountant found (2026-12-13). Kartela's invoices carry **no VAT** ("pa TVSH"). Business: **Denilda Turhani,
      NIPT M11524019A**, Rruga e Kavajës, Tiranë (building number still to write in `docs/legal/`).
- [ ] `kartela.al`: AKEP e-mailed (2026-12-13); when it arrives, `DOMAIN_AND_WEBSITE.md` C (one evening).
- [ ] **When the domain arrives — remind the owner (owner, 2026-12-12):** send Claude the **IBAN**, the **bank name**
      and the **e-mail address** (e.g. info@kartela.al) for the website footer, the invoices and `docs/legal/`.
      **The IBAN is needed now (2026-12-18):** a paused clinic sees a "how to pay" window; until Claude has the IBAN
      and bank, it only says "ask on WhatsApp".
- [ ] **PayPal card payments (2026-12-19):** ✅ variable set on DREAM and duka and redeployed (2026-12-19; open: the card test below). In Coolify, add to **every** clinic resource, then Redeploy:
      `KARTELA_PAYPAL=39=https://www.paypal.com/ncp/payment/DQ73WNL9CY8F4 79=https://www.paypal.com/ncp/payment/7YDK38C4KHDKU`
      (two payment links made in the owner's PayPal: "Kartela Klinika - 1 muaj" €39 and "Kartela Pro - 1 muaj" €79;
      card or PayPal, no account needed). First **pay €39 once with a real Albanian card** (then refund it) to be sure
      PayPal shows the card form for Albanian cards. Ask the accountant whether the PayPal account must be the
      company's (Denilda Turhani): it is registered as an Individual, statement name "UMBRELLALLC", renamed to
      "SlimeCorp" on 2026-12-19. A new price needs its own link (Pay & Get Paid → Payment Links & Buttons).
- [ ] **E-mail alerts later (owner, 2026-12-12):** the health e-mails below wait until the owner says so.
- [ ] Terms of use + data processing agreement (law 124/2024): drafts ready in `docs/legal/` (2026-12-13): fill the
      [BRACKETS], a lawyer reads them once, DREAM signs first.
- [ ] Name check "Kartela" (trademark, domain such as kartela.al).
- [ ] Price decided (see HOW_TO_SELL.md).
- [ ] Meta App Review / Google verification only if other clinics need Meta leads or Google Calendar.
- [x] **Control page** (done by Claude through the Coolify API, 2026-12-13; `DOMAIN_AND_WEBSITE.md` B): `KARTELA_OPERATOR=true` on DREAM's CRM in Coolify,
      Redeploy; Settings → Kartela clinics shows DREAM as "This copy".
- [ ] **Invoices to clinics** (fiscal, like C): your accountant. When one is paid: Settings → Kartela clinics → that
      clinic → Set the date (no Redeploy). Without a date a copy never pauses.
- [x] **Website** live at https://kartela.2.28.204.105.sslip.io (Claude, 2026-12-13; company, NIPT, address and "pa TVSH" filled): Coolify → new resource,
      `DOMAIN_AND_WEBSITE.md` A → `https://kartela.2.28.204.105.sslip.io`; moves to kartela.al in part C.
- [ ] **Demo site** (3.4): a cheap copy made with `new_clinic demo --demo` (NEW_CLINIC.md), then `load_local_demo`.
- [ ] **Health e-mails** (2.2): `EMAIL_URL` in Coolify for DREAM is `consolemail://` (nothing sent): replace it with
      `smtp+tls://ADDRESS:APP-PASSWORD@smtp.gmail.com:587` (a Gmail app password), Redeploy, then Settings → System check.
- [ ] Delete the Coolify API token `claude-temp` (Keys & Tokens → API Tokens) after the 2026-12-13 session.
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
