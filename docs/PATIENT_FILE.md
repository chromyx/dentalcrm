# The patient file: everything about a person in one place

> **Update 2026-10-25: six tabs.** Overview · Preventivs · Visits · Money · Documents · Details. Notes live only in the notes panel (all notes and search inside it). Lead and campaign and History moved into Details; appointments will be inside Visits; travel, expenses, payments and financing are in Money. The layout sketch below is the original and is kept for reference.

Agreed with the clinic on 2026-10-25: *"I need to see everything in one file, that's why it's called a patient file. Notes are very important and must be easy to reach."*

## Layout
```
┌──────────────────────────────────────────────────────────┐
│ [photo]  Marco Rossi   Patient · 58 years · SAMPLE       │  header: always visible
│          tags: Implants · Visit 1 projected 08.11  [+]   │
│ [Call] [WhatsApp] [Email] [Edit]                         │
│ [+ Note] [+ Preventiv] [+ Visit] [+ Payment] [+ Upload]  │  quick actions
├──────────────────────────────────────────────────────────┤
│ 📌 NOTES   (pinned + 3 latest, on every tab)             │  notes: always visible
│ [ type a note…                             ] [Save]      │
│ 📌 Allergic to penicillin               25.10 · pinned   │
│    Called, wants zirconia, decides Friday 24.10          │
│    all notes (12) →                                      │
├──────────────────────────────────────────────────────────┤
│ Overview | Preventivs | Visits | Appointments | Travel | │  tabs (swipe on phone)
│ Payments | Documents | Lead & campaign | Details | Hist. │
├──────────────────────────────────────────────────────────┤
│ (selected tab content)                                   │
└──────────────────────────────────────────────────────────┘
```
On a computer the notes panel sits on the right, next to the tabs. On a phone it sits above them.

## Tabs
| Tab | Shows | Built in |
|---|---|---|
| **Overview** | Key facts, the next appointment and arrival, open preventiv, balance, recent activity | Now, filled in as each step lands |
| **Notes** | All notes, newest first, pinned on top, search | Now |
| **Preventivs** | Every preventiv and version with status and PDF | A8–A9 |
| **Visits** | Projected, booked and done visits, items and prices, visit PDF, "plan from a preventiv" | Built (A9b) |
| **Appointments** | Appointments, reschedule, no-shows | D1 |
| **Travel** | Flights, hotels, transfers, arrivals and departures | D3 |
| **Expenses** | Lead/advertising cost, flights, hotels, transfers, X-rays, other; receipts; totals per group | Built (C2, early) |
| **Payments** | Charges, deposits, payments, refunds, balance, financing | C1, C3 |
| **Documents** | The 11 folders, photos, X-rays, generated PDFs | Built (B4) |
| **Lead & campaign** | How they reached the clinic: source, campaign, ad, stage | Now |
| **Details** | Contact details, date of birth, language, address, custom fields | Now |
| **History** | Every change to this person and their records | Now |

## Notes
- **Typing a note takes one tap** and is available on every tab: type, press Save. It is stamped with date and time.
- **Pin** important notes (allergies, special requests) so they always show at the top.
- Notes can be edited or archived, never silently lost; every edit is in the history.
- Notes typed when a lead is created are saved as the person's first note.

## Contact tracking (built in A7b/A7c)
- **Status strip** under the header: lead stage (change it in one tap; Lost asks for a reason), **last contact** ("5 days ago", red after the number of days set in Settings), and **follow-ups** with Done and Move.
- **Log contact:** one form with big tap choices: channel, result, what was said, next follow-up (tomorrow / 2 days / a week / a date) and, optionally, the new stage.
  - Tapping Call, WhatsApp or Email on the file opens that app first, then offers this form. Nothing is logged without you saving.
  - The first real contact moves a New lead to Contacted by itself.
- **Overview timeline:** contacts, notes, finished follow-ups, stage moves, the lead's arrival and conversion, newest first. A logged contact can be corrected or removed, and its earlier version stays in the history.
- **Today page** (the home screen): overdue and due follow-ups, new leads never contacted, open leads going cold (no contact and nothing planned), the next 7 days.
- **Lead board:** a column per stage on a computer (drag cards between them); on a phone, a list grouped by stage with a stage picker on each card. Lost leads are hidden from the board and listed under Leads → List → Lost.
- **Navigation:** on a phone, a bottom bar (Today, Leads, +, Patients, More) and search in the top bar. On a computer, the side menu with search and "+ New lead".

## Old paper cards (import, 2026-11-30)
The clinic's paper files come in from phone photos, read by Claude, checked by the owner, then imported.

1. The owner photographs every page, patient after patient, into one folder (any order inside a patient is fine).
2. `python manage.py crop_card_tops <photos> <tops>` saves a small copy of the top half of each photo, so reading
   hundreds of pages costs little. Originals are not touched.
3. Claude reads the tops (rules below) and writes the list `cards.xlsx` (phone cells as text).
4. The owner checks the list, starting with the **Unsure** column.
5. `python manage.py import_paper_cards cards.xlsx <photos>` checks and lists problems; `--apply` imports.
   Each row: a patient (an existing person is found by phone or email, else by exact name; missing phone, email
   or address is filled in, nothing is overwritten) with journey "Completed", a note with the card date and age,
   card photos in Documents → Medical history, preventiv photos in → Quotations, and a paid amount as a payment
   on its date (method "Other"). Running it again adds nothing twice; it runs as the CRM itself (no history entries).

**List columns:** First name · Last name · Phone · Email · Address · Age · Card date · Paid · Currency · Paid on ·
Card photos · Preventiv photos · Note · Unsure. Photo cells: file names separated by commas. Note goes onto the
patient; Unsure is only for the owner's check and is not imported.

**Reading rules (for Claude):**
- Page types seen so far:
  - *Kartela e pacientit* (Klinika Dentare Eda & Gelda): Z./Znj. = name, Mosha = age, Adresa, Tel,
    "Tiranë, më" = card date. The treatment table and implant stickers are not copied (they stay in the photo).
  - *Cartella paziente / Patient medical card* (DREAM cover): only the name; it starts a new patient.
  - *Preventivo medico* with *Anamnesi sanitaria* (DREAM): Nome, Cognome, Residenza = address, Telefono, E-mail.
    It is a medical-history page, so it goes under Card photos. **Never copy the Codice fiscale or the health answers.**
  - A page with no header (back side, more treatment rows) belongs to the patient before it.
  - A price quotation goes under Preventiv photos. Its total is **not** a payment (a quotation is never revenue):
    Paid is filled only from a clear "paguar / pagato / paid" amount or from what the owner says.
- Names in normal capitals (CARMELINA → Carmelina); keep accents only when clearly written.
- Phone: add the country code when it is clear: +39 for Italian mobiles (3xx…), +355 for Albanian (06x…), keep
  00xx / +xx as written. Without a code the import guesses Albanian, then Italian.
- Dates as dd.mm.yyyy. Every photo file name in exactly one row; rows in photo order.
- Anything not certain (a letter, a digit, which patient a page belongs to) goes in Unsure with the alternatives,
  e.g. "name Agron or Agroni". Never guess silently.
