# DREAM DENTAL CLINIC CRM — Roadmap

Related docs: the full spec (§1–26) is in [`docs/spec/`](spec/). Everything the CRM stores, and where to see and change it: [`DATA.md`](DATA.md). Design is in [`ARCHITECTURE.md`](ARCHITECTURE.md), the preventiv design in [`PREVENTIV.md`](PREVENTIV.md), running costs in [`COSTS.md`](COSTS.md), and the release gate in [`ACCEPTANCE.md`](ACCEPTANCE.md).
**Since 2026-12-19 the working queue is [`MASTERPLAN.md`](MASTERPLAN.md): one numbered list (#1–#25), problems first; this file is the history.**
Legend: ⬜ not started · 🟨 in progress · ✅ done and approved

## How each step works
1. **Explain:** what this step builds, and any decision needed from you.
2. **Build:** models, services, screens, EN and IT text.
3. **Test:** automated tests run, and failures are fixed before moving on.
4. **You try it:** plain instructions, on desktop and phone.
5. **Lock in:** git commit, docs updated, roadmap ticked. Anything blocked gets a clear label and a manual fallback, never a fake button.

## Order of work: get the preventiv live first

**Decisions of 2026-10-25 (round 2):**
- Lead and follow-up tracking come before the preventiv: "working leads now matters as much as everyone contacted in the past".
- Design: get the foundation right now (page structure, navigation, reusable building blocks, a clean professional base look) and do the visual polish later in one pass. Keep it simple, and make the patient file work smoothly.
- Phones get a bottom bar; computers keep the side menu.
- Leads appear as a board on a computer and a grouped list on a phone.
The spec's stage order is changed (decision of 2026-10-25). The goal is that **the clinic uses the CRM for real preventivs as early as possible**, with everything else added in later updates.
Real patients can only go into a version that has login security, private storage, backups and a tested restore (spec §26). That's why milestone A includes backups and going online.

## Keep it compact (decided with the clinic, 2026-10-25)
Build function first; one place for each thing; nothing shown twice; no tables that copy each other. The clinic says what it needs and doesn't need, and the design pass later trims and polishes.
- **Patient file: 6 tabs.** Overview · Preventivs · Visits · Money · Documents · Details. Notes stay in the notes panel (all notes and search inside it). Lead and campaign and History are inside Details. Header: Log contact, Call, WhatsApp, Email, + Preventiv, + Visit.
- **Menu:** Today, Leads, Patients, Preventivs, Finances, Calendar, Campaigns, Settings. Travel is part of Money and Visits. Exports and Integrations will live in Settings.
- **Appointments live inside visits** (D1): a visit has its days and times; the Calendar shows them all. No separate appointment list.
- **Travel bookings are expense rows** (D3): a flight or hotel is one record with its cost *and* its booking details (times, reference). No second table copying itself into expenses.
- **Two stage lists stay:** lead stages for leads, and the journey for patients (B1).
- **Finances page:** clinic totals for a period, then each patient: costs now; paid, how they paid and balance from C1.
- **For the design pass:** review every button and field with the clinic and remove what isn't used (e.g. the status strip, quick-action duplicates, rarely used fields).

## Phase 1 of the plan of 2026-10-25 (done)
- ✅ **Treatment rows:** preventiv and visit start with one open row, "+ Add treatment" for more; treatments only from the price list ("+ New treatment in the price list" link); the patient's name on the preventiv always comes from the file.
- ✅ **Video calls:** follow-ups have a type (Follow-up / Phone call / Video call) and an optional time; "+ Video call" on the file; "Done" logs it as a video call.
- ✅ **Today:** Today's schedule (by time) and Tomorrow first, then follow-ups, new leads, **preventivs waiting for an answer**, visits, going cold, next 7 days.
- Next: Phase 2, money: C1 payments, then the professional Finances page.

## Phase 2 (done)
- ✅ **C1 Payments** (see Milestone C).
- ✅ **Finances page:** period (month, last month, quarter, year, all, own dates); cards for received, costs, net, still to be paid, preventivs accepted; 12-month chart (received vs costs, tap a month, table view); received by payment method and by lead source; costs by type; patients who still owe; per-patient table (price, paid, costs, net, still to pay) with search and sorting; payments of the period; **Excel (CSV) export**.
- ✅ B5 before/after (see Milestone B).
- ✅ E2–E3 Meta leads, ad spend and lead cost (see Milestone E). Needs the clinic's Meta setup (META.md).
- Next: B1 patient journey (automatic), then D1 Calendar.

## Milestone A — Preventiv live (first real use)
| | Step | Contents |
|---|---|---|
| ✅ | A1 Project and Docker | Django, Postgres, Redis and worker containers, `.env`, pinned requirements, "how to start it" guide |
| ✅ | A2 Secure login | Custom user model, login page, lockout after failed attempts, session expiry, creating the admin |
| ✅ | A3 Layout and languages | Sidebar, phone menu, EN/IT switch, visual style, empty pages for every section, installable on the phone home screen |
| ✅ | A4 Clinic settings | Name, logo, contacts, default currency, EUR→ALL rate with history, preventiv defaults (validity, terms, included services) |
| ✅ | A5 Audit and archiving | Audit log, archive-not-delete, sample-data loader and remover |
| ✅ | A6 Patients and leads | Create, edit, list and search patients and leads; profile photo (camera or gallery); tags; phone/email duplicate warning; **lead → patient in one tap** (name pre-filled, with a warning when it looks like a Facebook username); 💡 one-tap WhatsApp chat button |
| ✅ | A6b One-file patient file | Header with photo, tags and quick actions; **notes always visible** (quick add, pin, edit, search) on every tab; tabs for every part of the patient (see PATIENT_FILE.md); recent activity and full history |
| ✅ | A7 Price list and text blocks | Services (add or edit in one row, price + standard price, "Included"), packages, reusable text blocks (EN/IT) |
| ✅ | A7b Contact tracking | **Contact log** (WhatsApp, call, email…, result, short summary), **follow-ups** (due date, reason, done with result, next one scheduled), **lead stages with history** (Lost needs a reason), last-contacted date and days since contact, one **timeline** per person |
| ✅ | A7c Today, lead board, navigation | **Today** page (overdue and due follow-ups, new leads not contacted, leads going cold), **lead board** (drag between stages on a computer, grouped list on a phone), global search, **bottom bar on phones** and side menu on computers, clean professional base look |
| ✅ | A8 Preventiv builder | Lines (from the list or typed new, with "save to list"), teeth, visits, Option A/B, standard-vs-promo, discount, payment plan, EUR/ALL, statuses, versions, acceptance; 💡 **copy a previous preventiv** or start from a package |
| ✅ | A9c Simpler preventiv page and PDF | Clinic feedback 2026-10-25: **one page, one Save**. Pick treatments from the price list (price and standard price fill in; change them only for discounts), add alternative options on the same page, title and language as now. Everything else as simple choices and editable fields, no button per row. **PDF simpler, like the Marzano example:** logo, title, "PAZIENTE: name", reference value → promo price box, "RISPARMIO: € 1.890 | 54,3%" line, one table (treatment, qty, standard, promo, total), visit sections ending with "Importo per le prestazioni previste: €1.050" filled in automatically, a summary/conditions section; whole euros by default |
| ✅ | A9b Visits | **+ Visit** on the patient file (Projected / Booked / Done, date and optional end date), treatments with teeth and **this patient's prices** (the price offered on their preventiv fills in, otherwise the price list), discount, notes; one page, one Save. **Automatic tag** on the profile ("Visit 1 booked 08.11") while a visit is still to come. **Mark done** in one tap. **Visit PDF** in IT/EN: "Planned treatments" before, "Treatments carried out" after. 💡 **Plan the visits from a preventiv**: one tap on a sent or accepted preventiv creates Visit 1, Visit 2… with its treatments and prices; the discount is carried over so each visit total matches the preventiv. 💡 **Today** lists visits in the next 14 days and past visits not yet marked done. Visits also show on the timeline and in Overview ("Next visit") |
| ✅ | A9e Preventiv v2 (2026-11-18/21) | Saves **only with Save** (no save per treatment: it closed the phone keyboard), "Not saved yet" note and a **Leave without saving?** question. **PDF page 1 after the clinic's model**: logo, title, date of issue, clinic place and phone; patient row (name, sex, age, city, country); treatments by upper arch / lower arch / other with real and discounted unit price and total applied; box with real price, discount % and preferential price; validity line; "Prepared by" + website. Then conditions, the **full price list** (by category, IT/EN, notes "Not included in the offer") and the warranty PDF. Clinic's **29 further treatments** added to the price list (units per gram / per session); Italian name alone is enough |
| ✅ | A9f Preventiv PDF in the reference form (2026-11-26) | Page 1 laid out like the reference preventivo the clinic chose, with Dream Dental's own data and colours: title bar, logo with WhatsApp and website links, box with patient, age, country, consultant, date, valid until, reference; one table (description, quantity, price per unit, total) by upper/lower arch, free lines as Gratis; subtotal, discount, total. Terms in the same form, warranty text last, patient signature line; then price list and warranty PDF. Font Carlito (looks like Calibri). Ends with a clickable **reviews and location on Google Maps** box (link in Settings → Clinic details). **Next, when the clinic gives them:** Facebook/Instagram links, the 19% Italian tax line, booking/transfer/assistance texts |
| ✅ | A9d Extra costs on the preventiv | Added 2026-10-25: an optional **Extra costs** section (type what it is and the amount: travel, hotel, transfer…). Added to the total after the discount; never discounted, never counted as savings, not split over the visits. Printed on the PDF after the treatments, then the final total. Kept when revising, copying or switching currency |
| ✅ | A9 Preventiv PDF | The clinic's existing design (mauve/rose, A4) in IT and EN, preview, download, share from phone, auto-save to patient |
| ✅ | A10 Backups and restore | Daily (30 days) and monthly (12 months) backups of the database and files, encrypted, status panel, restore tested on your PC |
| ✅ | A10b Incremental photo backups | Each private file encrypted and stored in the backup bucket **once**; the database is dumped nightly as now. Keeps backups ≈ the size of the photo collection instead of 30+ full copies (COSTS.md). Before B4 (patient folders). **Fix 2026-12-02:** no per-photo checks on the B2 bucket (~1,000 new paper-file photos had exceeded B2's free 2,500 checks a day: 403 Forbidden); raise the B2 Class B cap for the Sunday restore test (BACKUPS.md) |
| 🟨 | A11 Security and go live | **Final decision 2026-10-26: Hetzner server (Nuremberg, CX22-class, 4 GB) managed by Coolify**; PostgreSQL 17 and Redis as private Coolify resources on the same server; files on Cloudflare R2 (EU), backups on Backblaze B2 (≈ €6–9/month). Render too expensive; Railway closed signups. Done: security headers, login-everywhere test, error pages, buckets (tested), `docker-compose.prod.yml`, production checks, [DEPLOY.md](DEPLOY.md) in 8 phases. **Live since 2026-11-20** at dentalcrm.2.28.204.105.sslip.io (Hetzner CPX22, daily Hetzner backups ×7). **Done 2026-11-21:** Hetzner firewall (only 22/80/443), Coolify on https://coolify.2.28.204.105.sslip.io. SSH with keys only. **Still to do:** the dreamdentalcrm.al domain, clinic address/phone/website in Settings (empty on live: the PDF header and footer stay blank) |

## Milestone B — Core CRM
| | Step | Contents |
|---|---|---|
| ✅ | B1 Patient journey | The journey moves **forward by itself** from the visits: booked → Visit planned, visit day → Arrived, a visit done with another to come → Second visit required, all done → Completed, a new visit afterwards → Returning (nightly check for visit days). Never moves back, so a stage set by hand stays (journey selector on the patient file). **No automatic follow-ups** (clinic's decision 2026-10-25; the sent-preventiv rule is off, 0 days in Settings) |
| ⬜ | B2 Conversion history | Basic conversion arrives in A6. B2 adds the stage and contact history carried over and shown on the patient timeline |
| ⬜ | B3 Custom fields | Admin screen; text, number, date, dropdown and checkbox fields |
| ✅ | B4 Patient folders | **Documents** tab: the 11 folders with counts; **Take photo** (camera) or **Photos or files** (gallery/files, several at once), the folder picked once, optional date, visit and note for the whole batch. Files go up **one by one with progress**, so a slow phone connection never loses the batch. Photos (JPEG, PNG, WEBP, **iPhone HEIC**) and PDFs only, **checked by content**, up to 30 MB. **Original kept byte for byte** under a random name; one preview per photo (1280 px) shows everywhere, HEIC included; photo date read from the camera. The **same file twice is stored once**. Every file only through the login, never a public link. Move to another folder, add date/visit/note, archive. 💡 **Generated documents appear by themselves:** preventiv PDFs in Quotations, done-visit PDFs in Treatment reports, expense receipts in Payments and receipts |
| ✅ | B5 Before/after | **Before / after** from the Documents tab: two photos side by side with dates and visits; by default the newest before and after photo; tap "Before" or "After" under any photo to swap it in. **Share as one image** (phone share menu, e.g. WhatsApp) or download: both photos with PRIMA/DOPO (patient's language), dates and the clinic name, **never the patient's name**. Nothing new is stored |
| 🟨 | B6 Clinical | Treatment plans (with one tap from an accepted preventiv), clinical notes, reports. **Done 2026-12-11:** medical history (allergies in red on the file and in Klinika), treatments by tooth, clinical note + doctor on every visit (Visits tab), consent forms (clinic writes its texts in Settings → Preventiv texts, kind Consent form, also in Albanian; printed from Documents → Consent forms). **Still to do:** treatment plans from an accepted preventiv, reports |
| ✅ | B7 Merge | Merging duplicates with all related records. **Done 2026-12-11:** Details tab → Merge with another file (Admin/Owner): everything moves into the kept file, its empty details filled in, the other file archived with "merged into"; nothing deleted, every move in the history |
| ⬜ | B8 Search and quick actions | Global search across everything, the four quick actions |
| ⬜ | B9 Dashboard v1 | 💡 **"Today" screen** (who to call, who arrives, preventivs waiting for an answer) plus lead and preventiv summaries. It grows as each later step adds data. |

## Milestone C — Money
| | Step | Contents |
|---|---|---|
| ✅ | C1 Payments and balances | **Money tab:** price (from the visits, or the accepted preventiv), paid, **still to pay** (or paid in advance), and what's due now for done visits. **Payments**: deposit / payment / refund, amount and currency, date, **how they paid** (cash, card, bank transfer, financing partner, other), visit, note; **payment receipt PDF** (IT/EN) also in the Payments and receipts folder. Each visit shows what's paid. Every payment and cost keeps its **euro value frozen with the rate of its day**. No separate charges table: the visits are the price |
| ✅ | C2 Expenses | **Done early (2026-10-25):** **Expenses** tab on the patient file. Lead/advertising cost kept apart from travel and stay (flight, hotel, transfer/taxi) and clinic costs (X-ray, other). Amount and currency, date, paid by, supplier, status, linked visit, **receipt photo or PDF** (private), notes; totals per group in Overview. **Clinic costs (2026-12-11):** water, electricity, rent, implants… not tied to a patient (Finances → Clinic costs). Since the evening of 2026-12-11 Finances is the clinic's everyday money only (no Klinika/Meta tabs, no advertising); Meta patients and ad spend are on Campaigns. **Done 2026-12-12:** the €3,000 setting suggests the Included-services text; travel bookings are expense rows by design (D3). |
| ⬜ | C3 Financing | **Added 2026-10-25: the clinic plans to offer financing soon.** This replaces the spec's "financing tag only" (§13). Proposed, to confirm with the clinic once the financing partner is known: **(1)** on the preventiv, an optional "from € X / month" line (amount, months, rate entered once in Settings per partner), printed on the PDF; **(2)** on the patient file, a **financing record**: partner, amount financed, months, monthly instalment, status (asked → approved / refused → active → paid off), contract documents; **(3)** payments received from the partner count in the balance (C1); **(4)** a list of patients by financing status. 💡 The monthly amount is calculated automatically from the preventiv total |

## Milestone D — Appointments and travel
| | Step | Contents |
|---|---|---|
| ✅ | D1 Calendar (appointments inside visits) | Each visit has its **appointments** (date and time, minutes, what, note; planned / done / no-show / cancelled, one tap). Adding one **books the visit and sets its dates**. **Calendar** page: the week with visit days, appointments and calls / video calls by time; on a phone, day by day (empty days hidden). **Today's schedule** shows appointments too, with Done / No-show |
| ⬜ | D2 Follow-up rules | 💡 Automatic in-CRM reminders: +2 / +7 / same-day / +1 rules, editable, no duplicates |
| ✅ | D3 Travel | Flights, hotels and transfers are the cost rows with booking details: trip (arrival at the clinic / going home), departs-check-in-pickup and lands-check-out times, route or place, booking reference. **Today's schedule and the Calendar** show landings, flights home and pickups by time; a visit starting today without a flight shows as "arrives today". A flight linked to a visit fills the visit's first / last day when empty. (No booking sync, so no "needs review" flag yet) |
| ✅ | D4 Google Calendar | **Settings → Google Calendar**: paste the OAuth key (stored encrypted), Connect with the clinic's Google login; a "Dream Dental CRM" calendar is created. Every 5 minutes the calendar follows the CRM (visits all-day, appointments, calls / video calls, flights and pickups): added, changed, removed; unchanged items are not re-sent. **One way** (plan in the CRM; Google shows it) — two-way can follow if needed. Privacy: initials only by default, never phones, notes or prices. Problems shown in Settings and on Today. Guide: [GOOGLE_CALENDAR.md](GOOGLE_CALENDAR.md) |

## Milestone E — Integrations and analytics
| | Step | Contents |
|---|---|---|
| ✅ | E1 Integration health | **2026-12-12:** Settings → System check lists every connection's last result; daily e-mail to the Owner when one is red. Retry buttons stay on each connection's own page |
| ✅ | E2 Meta lead import | **Settings → Meta**: paste a system-user key (stored encrypted), page found automatically, choose lead forms. Every 15 minutes new leads arrive with campaign / ad set / ad (names and ids), source Facebook or Instagram; **same Meta lead never imported twice**; a known phone or email joins the existing person; name from the form, form answers as a note. Errors logged and shown to administrators on Today. Works without a public address (no webhook needed). Guide: [META.md](META.md). **Waiting on the clinic:** steps 1–5 of META.md |
| ✅ | E3 Ad spend and analytics | Spend per campaign and day synced every morning (last 7 days re-read; "Sync now" reads 30). **Lead cost calculated**: campaign spend that month ÷ leads from it that month, shown on the Money tab (no copies into expenses). **Campaigns** page: spend, leads, cost per lead, patients, cost per patient, money received, return, per period. Spend **entered by hand** for other channels. Finances counts advertising as a cost (cards, chart, export) |
| ⬜ | E4 WhatsApp (read chats) | **Researched 2026-10-25: possible with WhatsApp "coexistence".** You keep using the WhatsApp Business app on the phone; the CRM gets a copy of every 1:1 message (received, and sent from the app) plus up to 6 months of past chats when a number is connected. Each number (Dream Dental IT, Deni) is connected separately. **Needs:** the CRM live on the Hetzner server (Meta sends messages to a public HTTPS address), and onboarding through Meta's Embedded Signup, in practice via a WhatsApp partner (e.g. 360dialog) unless we register as a Tech Provider; check the partner's monthly fee per number. Group chats aren't synced; broadcast lists, disappearing and view-once messages stop working on that number; the app must be opened regularly. **Plan:** read-only chat on the patient file (matched by phone), every message logs the contact and updates "last contacted" by itself, new chats from unknown numbers become leads. Chats contain health data: covered by PRIVACY.md and the backups |

## Milestone F — Exports and final operations
| | Step | Contents |
|---|---|---|
| ✅ | F1+F2 Exports | **Settings → Data and exports**: live counts of every kind of record (archived included) and **Download everything** (ZIP, one Excel-ready CSV per table, formulas neutralised, keys never exported). **Per patient** (Details tab): ZIP with their data as CSV, original photos and documents by folder, every preventiv PDF, visit PDFs, payment receipts, cost receipts and a manifest (anything unreadable is listed, never stops the rest). Administrators only |
| ⬜ | F3 Hardening | Second security pass, monitoring, backup coverage for every new kind of data, privacy notes; exports and integrations reached from Settings; 💡 a **"Data" page** in Settings: the live version of [DATA.md](DATA.md), counts of every kind of record with links, archived ones included |

## Milestone G — Testing and acceptance
| | Step | Contents |
|---|---|---|
| ⬜ | G1 E2E and mobile | Playwright on desktop and phone sizes, plus checks on your real phone |
| ⬜ | G2 Acceptance | Every box in ACCEPTANCE.md ticked |

## Recommended additions (beyond the spec, agreed 2026-10-25)
- Teeth picker per preventiv line, visits/phases with subtotals, treatment packages, "included services" list, warranty text (all in A7–A9).
- An installable phone app (PWA), free (A3).
- One tap from an accepted preventiv → treatment plan (B6).
- **To decide:** two-factor login for the shared account (an authenticator app on the clinic phone); an Albanian PDF template.
- **Old paper files (agreed 2026-11-30, 🟨 live, being imported):** photos of the paper patient files uploaded on an Owner-only page (Settings → Old paper files), read batch by batch by an AI in the owner's own session (download batch → read → upload results, no API cost), reviewed beside the photos and approved into patients, documents and payments. Plan: `docs/PLAN_PAPER_FILES.md`; how to use: `PATIENT_FILE.md`. Steps 1–6 ✅, deployed 2026-11-30; step 7 ✅ (first batch measured, ~5k tokens per patient); first folder all approved (477 files); second folder (505 photos, loose files #484/#485, uploaded 2026-12-01) all read on 2026-12-01 from a cloud session with the reader key → 483 read files, **approved by the owner with Approve all**; PRIVACY.md line ✅. Third folder (2026-12-08, uploaded twice as #969/#970): #969 read → 518 read files, #970 = duplicate (Skip). Next: Approve all for #969 (Demolli 969_202/203 join), Skip #970, extra dated payments by hand (CLAUDE.md log 2026-12-08/09), reader key off; the no-name envelopes/cards (retake or Skip) and, later, merging name-variant duplicates (B7).
- **Sales pitch "Kartela" (2026-12-01, 🟨 made, waiting for the owner):** a recorded English pitch for an open conference of 21 doctors (PLAN_2026-10-28 §H). Plan and status: `docs/PLAN_SALES_PITCH.md`; script `docs/pitch/SCRIPT.md`, answers for the questions `docs/pitch/ANSWERS.md`; demo data `load_pitch_demo` (all SAMPLE). Video, handout and Remotion project in `Downloads/Dental CRM/Pitch/` on the PC. Next: the owner watches it and confirms price, name and offer; trademark check for "Kartela".
- **Klinika (agreed 2026-12-09, ✅ built 2026-12-10):** first menu item for local walk-in patients: a big "+ New patient" button, one screen with doctor, tooth chart, treatment and price, payment and photos; 80mm Xprinter receipt, A4 invoice copy and a QR page; later the doctor's schedule, 3/6/12-month reminders and a Meta vs Albanian balance in Finances. Plan and decisions: `docs/PLAN_KLINIKA.md`. K1 base ✅ · K2 new patient screen ✅ · K3 receipts (80mm, A4, QR) ✅ · K4 next appointment, doctor's calendar, 3/6/12-month reminders ✅ · K5 Meta vs Klinika balance in Finances ✅ (all 2026-12-10, on develop and main) · K6 Xprinter setup (steps written, owner does it at the clinic) 🟨. Next: owner redeploys in Coolify, fills clinic details and doctors, sets up the Xprinter and tries it.
- **Plan of 2026-12-11 (local vs international, the product to sell):** `docs/PLAN_2026-12-11.md`. Part 1 ✅ (Local / International mark, Staff see only local patients, Klinika quantity, lek prices, doctor required, Ruaj dhe dil) · Part 2 ✅ (Finances tabs Klinika · Meta · All, clinic costs, local preventivi in Albanian and Lek) and doctors' money (Finances → Doctors: share %, payouts, doctor owes doctor) · Part 3 the product 🟨 (2026-12-11: Albanian everywhere ✅, doctor logins ✅ (replaced the same evening by doctor codes), medical history + treatments by tooth ✅, international part on/off ✅, Getting started checklist ✅, patient import ✅; fiscal receipts once registered ⬜, consent forms/clinical notes ✅, doctors' money ✅).
- **2026-12-12 ✅:** no share % for doctors; the % for the patient's own doctor is set on each patient (Details → Edit); doctor per treatment on the visit page; doctor's statement PDF. **Claude's build list to a sellable Kartela: `docs/PLAN_TO_SELL.md`; owner's side (company, fiscal receipts): `docs/OWNER_LIST.md`; selling: `docs/HOW_TO_SELL.md`.**
- **2026-12-12, Kartela to a pilot ✅:** PLAN_TO_SELL Stages 1–3 built (3.7 videos wait for the voice), website in the Kartela brand; **Stage 4 pilot support built**: Note to Kartela from any page, Settings → Usage, import in Albanian with an empty Excel list, What's new, playbook `docs/PILOT.md`. DREAM is the pilot and customer no. 1 (dream.kartela.al); business rundown `docs/KARTELA_RUNDOWN.md`.
- **2026-12-13, Stage 5 ✅:** terms + DPA drafts in Albanian (`docs/legal/`), Settings → **Kartela clinics** on DREAM's copy (every clinic's health, usage and paid-until on one page; the date is set there, no Redeploy), website ready for the server (`website/Dockerfile`). Owner: company, bank account and accountant in place; `kartela.al` asked from AKEP; until it arrives everything stays on sslip.io (`docs/DOMAIN_AND_WEBSITE.md`). Later that day: website live at kartela.2.28.204.105.sslip.io and Kartela clinics switched on (through the Coolify API); the live compose file now passes the optional settings. Next: `EMAIL_URL` on DREAM; weekly fixes from DREAM's notes; the move to kartela.al (part C) when the domain is live.
- **Owner's changes of 2026-12-11 evening ✅:** a patient is a patient (no Local/International split: Staff see every patient, leads stay with Admin; the hidden mark only picks Italian/euro documents), Meta patients listed on Campaigns, Finances = everyday money; doctor on each Klinika treatment row and doctors' money split by the work each doctor did; each doctor's own code opens their own money (Finances for Staff, Settings → Doctors → Code, closes after 15 min, 5 wrong codes = 15 min wait); Staff change prices; History for Admin too (with a Who filter); calendar: + on each day books an appointment, one colour per doctor, phones open on today; smaller logo on the 80mm receipt; one save pair in Klinika.

## Ideas to lighten the clinic's daily load
Ideas the clinic approved on 2026-10-25 are built into the steps above and marked 💡. New ideas get added to the right step as they come up.

**💡 Local AI with Ollama (clinic PC: RTX 5070 12 GB, 32 GB RAM)**, to discuss before E-milestone:
- Draft the visit descriptions on a preventiv from the chosen treatments, in Italian or English, for you to edit.
- Turn a pasted WhatsApp conversation into a short contact summary and a suggested follow-up.
- Summarise a long patient file (notes and contacts) in a few lines before a call.
- Translate texts between Italian and English.
- Patient data stays on the clinic's own PC (nothing is sent to an AI company).
- Catch: the live CRM runs on a hosting server, so it can only use the PC's AI while that PC is on and connected through a secure tunnel. Every AI feature must be optional and the CRM must work without it.
- Model size: a 32B Qwen model (~20–28 GB) doesn't fit in the 5070's 12 GB of video memory and would run slowly from system RAM. Qwen 14B (~9 GB) is the sweet spot; 8B is faster.

## Parked (owner, 2026-12-18): come back to these later

Hidden from Klinika's front-desk tab row (`apps/clinic/desk.py` `PARKED`); the code, the jobs and the pages stay
(they still open by their address). To bring one back, take its key out of `PARKED`.

- **WhatsApp replies** (`clinic:replies`, key `replies`): patients' answers to automatic messages, to review.
- **Messages** (`clinic:messages`, key `messages`): automatic confirmations/reminders sent and waiting.
- **Requests to doctors** (`clinic:doctor_requests`, key `doctors`): bookings outside a doctor's hours, waiting for the
  doctor's yes. The calendar still shows such a request and links to its page.

## Needed from you (and by when)
| Item | Needed by | Note |
|---|---|---|
| Docker Desktop running on this PC | A1 | Already installed |
| Your price list | A7 | Any format: Excel, PDF, photo, text |
| Existing preventiv example and logo | A9 | The PDF works with temporary branding until then |
| Hosting account, domain, payment card | A11 | See COSTS.md. I'll guide you through signing up. |
| Data-protection review | before real data | Albania's data-protection law, plus GDPR for EU (e.g. Italian) patients |
| Google Cloud project for Calendar | D4 | Step-by-step instructions provided |
| Meta Business verification and app setup | E2 | **Start now.** Verification and app review can take weeks. |
| WhatsApp decision | E4 | |
