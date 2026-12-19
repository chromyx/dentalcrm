# Kartela · Master plan for Claude Code online (cloud sessions)

Written 2026-12-19 (owner: "make a masterplan so Claude can work online"). One page that tells a cloud session what to
do next without asking. Detail lives in the files it points to; this file only orders the work.

## 1. Start of every cloud session

1. `git pull` on `develop`. Read `CLAUDE.md` (rules + Session log), then this file, then the top of
   `docs/kartela/DOREZIMI.md` (two seats, who owns which app, review rules).
2. Tell the owner in 3 lines where we left off and which item below you take.
3. **Tests without Docker:** install PostgreSQL 16+ and gettext, create a database, set `DATABASE_URL`, then `pytest`
   (`pytest.ini` forces `config.settings.test`). Full suite green before every commit (1,390 tests on 2026-12-19).
4. Work on a branch `claude/<item>`; small fixes (< ~50 lines, no migration, no money/security rule) may go straight to
   `develop` and `main` with tests green (DOREZIMI rule 4).

## 2. What a cloud session cannot do (leave these to the owner or the PC seat)

- Open the live sites (DREAM, duka, operator panel, Coolify): blocked by the network and they need the owner's login.
  When an item needs live data, ask the owner to paste it (screenshot, text), never for a password.
- Press Redeploy, set Coolify variables, update the operator panel image: the owner / the PC seat (CLAUDE.md
  "Current status" has the operator-panel steps).
- Anything in the owner's Chrome (PayPal, Meta, Google, banks). Render videos (PC only).
- Never: fiscal receipts (owner's own project), secrets in chat or in the repo.

## 3. The queue, in order (take the first item not done; tick it here with date + commit)

### A. Open bugs from the whole-app review (`docs/REVIEW_2026-12-18.md`)
First check `git log` / the code: some may already be fixed by the pilot prep of 2026-12-19. Each fix gets a test.
- [ ] Money 3: a booked visit from a preventiv can change currency in Klinika.
- [ ] Money 4: "to be paid at the next visit" keeps the euro value of the day it was written.
- [ ] Money 5: doctors credited for prepaid work not done yet (`finance.services.applied_events`, no `status=DONE`).
- [ ] Money 6: treatments with no doctor give their money to the other doctors (`work_split`).
- [ ] Money 7–9: resend of "Pay what is owed" says nothing saved; double press saves two "next visit" rows (request
      key); visit numbers reused after archiving (`next_number`).
- [ ] Access 2–4: Admins see Owner-only people on Today/Calendar; History shows their notes/payments; doctor-code
      lockout beaten by parallel requests (use an atomic counter).
- [ ] Access 6: operator panel must refuse `http://` clinic addresses (the control key would travel unencrypted).
- [ ] Daily use 1–9: idle logout loses Klinika typing; failed WeTransfer download leaves no trace; two backups at once;
      Unlink during a ZIP download; Google reconnect doubles events; nightly jobs outside `recorder.system()`; Klinika
      home and Patients list slow down; loading bar stays after a download.

### B. Money in for Kartela (owner, 2026-12-19)
- [ ] **PayPal paid-until by itself:** today a card/PayPal payment (links in `docs/OWNER_LIST.md`, button in
      `templates/partials/pay_window.html`, `core.context_processors._pay`) still means setting paid-until by hand.
      Build only after the owner's real Albanian-card test works: PayPal webhook (REST app keys, typed by the owner in
      Coolify) on the operator panel → `core:clinic_billing` for the clinic in the payment's note/reference.
- [ ] **Paddle** (card subscriptions, automatic monthly): waits for the `kartela.al` domain.
- [ ] When the owner sends them: IBAN, bank name, e-mail into `docs/legal/` and `KARTELA_IBAN` steps in OWNER_LIST.

### C. Product steps not started (`docs/ROADMAP.md`, `docs/PLAN_TO_SELL.md`)
Ask the owner before each one starts (Explain step of the phase loop); propose the smallest version.
- [ ] B6 rest: treatment plans from an accepted preventiv (partly done as 1.3), simple reports.
- [ ] D2 follow-up rules (+2 / +7 / same-day), checked against the decisions of 2026-10-28 first.
- [ ] B8 global search + quick actions.
- [ ] F3 hardening: second security pass, a Settings → Data page (live DATA.md).
- [ ] B2 conversion history on the timeline; B3 custom fields (only if a clinic asks).
- [ ] 4.6 weekly fixes from DREAM's "Notes to Kartela" (the owner pastes them).

### D. Waiting on the owner (do not start; remind once per session if relevant)
- 3.7 Albanian pitch and how-to videos: the voice choice (PC renders).
- C3 financing: needs the partner. E4 WhatsApp chats: needs the owner's decision and a partner.
- Parked desk tabs (ROADMAP "Parked"): come back only when the owner says.
- The owner's own list: `docs/OWNER_LIST.md` (Coolify variables, domain, accountant, legal, pilot steps).

## 4. End of every step

Tick it above (date, commit), tick `docs/PLAN_TO_SELL.md` if it is there, add a Session log line in `CLAUDE.md`, push
`develop` (and `main` when green). Tell the owner in plain words what changed and that it is live only after
**Redeploy on every clinic** in Coolify (CLAUDE.md working rule 0).
