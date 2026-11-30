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
The clinic's old paper cards ("Kartela e pacientit", Klinika Dentare Eda & Gelda) come in from phone photos:
1. Photos of every card page (and preventiv, if any) go into one folder, patient after patient.
2. `python manage.py crop_card_tops <photos> <tops>` saves a small copy of each page's top (name, phone, age,
   address, date), so Claude reads hundreds of cards cheaply and fills the Excel list.
3. The owner checks the list: First name, Last name, Phone, Address, Age, Card date, Paid, Currency, Paid on,
   Card photos, Preventiv photos, Note (photo cells: file names separated by commas; phones without a country
   code count as Albanian).
4. `python manage.py import_paper_cards <list.xlsx> <photos>` checks and lists problems; with `--apply` it imports.
   Each row: a patient (an existing person is found by phone, else by exact name) with journey "Completed", a note
   with the card date and age, card photos in Documents → Medical history, preventiv photos in → Quotations, and a
   paid amount as a payment on its date (method "Other"). Treatments stay in the photos. Running it again adds
   nothing twice; it runs as the CRM itself, so it stays out of the history.
