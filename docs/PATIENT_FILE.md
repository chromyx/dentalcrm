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

## Old paper files page (Settings → Old paper files, Owner only)
The everyday way in for paper files (plan: `docs/PLAN_PAPER_FILES.md`). Photos go into the CRM first, an AI reads
them batch by batch when the owner has time and tokens, the owner checks each patient next to the photos.

**For the owner**
1. **New patient file** (phone): choose the 2–3 photos of one patient → *Upload patient file*.
   **Loose photos** (computer): choose many photos (e.g. the whole old folder) → *Upload loose photos*; they are sent
   one by one, keep the page open until it says *Done*. The reader groups them into patients later.
2. **Download next 20** (or 50) → `paper_files_batch.zip`. Nothing changes in the CRM; the files stay *Waiting*.
3. Give the ZIP to the reader (steps below). It writes `results.json`.
4. **Upload results** → the files become *Read*. If anything is wrong in the file, nothing is saved and the problems
   are listed; fix them (or ask the reader to) and upload again.
5. **Review read files**: photos beside the fields. Check *Unsure* first, correct the fields, set each photo's kind
   (Card → Medical history, Preventiv → Quotations, Other → Other, *Not this patient* → back to waiting).
   **Approve** makes the patient (or adds to the one already in the CRM, shown in yellow), puts the photos in
   Documents, adds the note and the paid amount as a payment; the next read file opens. **Skip** changes nothing in
   patients or payments; **Back to waiting** sends the file to the next batch.
6. Delete the unzipped batch folder from the computer after approving it (the photos stay in the CRM).
7. **Approve all read files** (button under *Review read files*) approves every read file as read, a few at a time,
   with the owner's rule: same full name already in the CRM with another phone → the phone goes into the note and the
   file joins that patient. Files with problems (e.g. a blurred photo with no name) stay *Read* and are listed with a
   link to review them by hand.

**For the reader (Gemini or Claude Code, in the owner's own session)** — one batch:
1. Unzip into a new folder inside the project: `paper_batches/<date>/` (git ignores it; never copy photos anywhere
   else, never commit them). Open `files.json`: each entry is a paper file `id` with its photo names
   `<id>_<n>.jpg` in order; `is_loose` = loose photos to be grouped; `partial` = more of that loose file comes in a
   later batch.
2. Make light copies of the page tops:
   `docker compose exec web python manage.py crop_card_tops paper_batches/<date> paper_batches/<date>/tops`
3. Read the tops with the **reading rules** below, about 10 patients at a time, carefully (high effort). Open the full
   photo only for a preventiv, a paid amount, a page with no header, or anything doubtful.
4. Write `paper_batches/<date>/results.json` in the shape of `results_example` in `files.json`:
   - a normal file: `{"id": 12, "first_name": …, "last_name": …, "phone": …, "email": …, "address": …, "age": …,
     "card_date": "dd.mm.yyyy", "paid": …, "currency": "EUR"|"ALL", "paid_on": …, "note": …, "unsure": …,
     "extra_kinds": […], "photos": {"12_1.jpg": "card", "12_2.jpg": "preventiv"}}` (empty text when not on the page);
   - a loose file: `{"id": 7, "patients": [{…same fields…, "photos": {"7_1.jpg": "card", "7_2.jpg": "card"}}, …],
     "not_patient_photos": ["7_9.jpg"]}`. A cover/header page starts a new patient. **If `partial` is true, leave
     out the last patient** (the rest of their pages is in the next batch); photos not named stay waiting.
     Every photo in at most one patient.
   - `extra_kinds`: kinds of information on the page the CRM has no field for (e.g. "date of birth", "referring
     dentist") — **names of kinds only, never the values**, never health answers or codice fiscale.
   - Photo kinds: `card` (patient card, cover, medical-history page), `preventiv` (a price quotation), `other`.
5. Tell the owner the batch is ready, how many patients, how many have Unsure items, and the tokens used.

**From a cloud session (reader key, 2026-11-30):** the live site is reached with the Owner's reader key
(Settings → Old paper files → Reader key) in the environment variable `PAPER_READER_KEY`; never print it.
Base address `https://dentalcrm.2.28.204.105.sslip.io/documents/paper-files/reader/`, header
`Authorization: Bearer $PAPER_READER_KEY`:
- `GET status/` → counts and `photos_waiting`;
- `GET batch/?size=20` → the next batch ZIP (204 = nothing waiting); unzip into `paper_batches/<date>-<n>/`;
- `POST results/` with `results.json` as the body (`Content-Type: application/json`) → `{"marked": n, "errors": [...]}`
  (400 = nothing saved; fix and send again).
Read each batch as above, send the results, then the next batch, until nothing is waiting. The owner approves on
the review screen. Delete each `paper_batches/` folder once its results are accepted.

**From the owner's PC (desktop app, 2026-12-08):** the owner saves the key with
`Set-Content -NoNewline paper_batches\.reader_key (Read-Host "Paste the reader key")` in the project folder
(git ignores `paper_batches/`); the reader sends `Authorization: Bearer <file contents>` and never prints it.
No Docker or Pillow needed: the batch photos are already ~1400 px, so the reader opens them directly and skips
`crop_card_tops`. The owner says **"run batch"**; the main session gives **one batch (`size=50`) to a fresh subagent**
(this section + the reading rules below are its whole brief); the subagent reports patients read, Unsure count,
photos still waiting and any `errors`, then stops. If the owner uploaded the same folder twice, read only the first file: the next batch can end the first file
and start the duplicate; the reader names none of the duplicate's photos and the owner Skips the duplicate file.
When `status/` shows 0 photos waiting: the owner approves
(Approve all), turns the key off, and `paper_batches/` is deleted.

## Old paper cards (Excel import, 2026-11-30)
The older way for a whole folder at once: Claude reads the photos into an Excel list, the owner checks it, the
command imports it. The page above reuses the same import (`import_row`) and the reading rules below.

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
Card photos · Preventiv photos · Other photos (optional, → Documents → Other) · Note · Unsure. Photo cells: file names separated by commas. Note goes onto the
patient; Unsure is only for the owner's check and is not imported.

**Reading rules (for the reader, page and Excel alike):**
- **Every photo counts (owner, 2026-12-01):** from every patient photo take at least the **name** plus **one or two
  more facts** (phone, address, age, card date, paid amount, card number…). A back side or second page goes with its
  patient. Leave a photo out only when it truly has no patient on it, and say why in Unsure. Take your time: read
  slowly, zoom where needed; accuracy matters more than speed.
- **Learn as you go:** when a new kind of page appears, add it to the list below (its fields, what is not copied), so the
  next reader knows it. Re-photographed cards of a patient already in the CRM are fine: approving joins them.
- Page types seen so far:
  - *Kartela e pacientit* (Klinika Dentare Eda & Gelda): Z./Znj. = name, Mosha = age, Adresa, Tel,
    "Tiranë, më" = card date. The treatment table and implant stickers are not copied (they stay in the photo).
  - *Cartella paziente / Patient medical card* (DREAM cover): only the name; it starts a new patient.
  - *Kartelë Klinike* (Mbiemri, Emri, Seksi, Datëlindja → extra kinds only, Profesioni, Adresa, Tel/Cel; the health
    checklist is not copied) and *Klinika Dentare Franceze* cards (same layout as Eda & Gelda).
  - **Payments (owner, 2026-11-30):** an amount in the *Pagesa* column or a "paguar/pagato/paid/acconto" line is
    paid, with that row's date. No date → it goes in the note ("Card shows … (no date on the card)"), not a payment.
    A total that looks like a price (after a discount, a crown/implant/bridge cost) goes in the note. No currency
    sign = lek (ALL).
  - **Approving (owner, 2026-11-30): approve every read file**, adding whatever is readable. A file whose review
    page says "Already in the CRM" with the same full name but a different phone: move the phone into the note and
    clear it before Approve, so it joins the existing patient (no duplicates).
  - *Kartele mjekesore* (no clinic name, Albanian medical-history sheet): Data = card date, Emri = first name,
    Mbiemer = last name, Tel, Adresa. Nr.regj, Profesion, tooth number, the disease checklist, allergies and past
    surgery are **not copied**. Kind `card`; it starts a new patient unless the name matches the card before it.
  - Eda & Gelda cards sometimes have an older header ("KLINIKA DENTARE EDA") and a filled Nr. (card number →
    extra kind). Amounts on these cards without a currency sign are lek (ALL); say so in Unsure.
  - *Preventivo medico* with *Anamnesi sanitaria* (DREAM): Nome, Cognome, Residenza = address, Telefono, E-mail.
    It is a medical-history page, so it goes under Card photos. **Never copy the Codice fiscale or the health answers.**
  - A page with no header (back side, more treatment rows) belongs to the patient before it.
  - **X-ray envelopes and forms (2026-12-01):** Rö-Gent, KO-GENT, LAD Radiologji, Imazheria Golloshi, GERI,
    Grafi 3D Unik, German / Sirona / E-Ray Grafi Dentare, Arjoni, Qendra Kristal, or a plain envelope with a name
    and "Panoramex" + date. Copy only the patient's name (Emri / Mbiemri, or the handwritten name) and the date as
    card date; **the address and phone printed on them are the x-ray centre's, never the patient's**. Kind `other`;
    each envelope is its own patient unless the same name is on the card next to it (then put them together).
    Sometimes Emri/Mbiemri are swapped: say so in Unsure.
  - *Consenso* page (DREAM): often only a first name and the patient's signature; card date from "Data".
  - *Klinika Dentare Eda* (older header) and *Klinika Dentare Franceze* cards often carry a card number (Nr.) →
    extra kind "card number". Eda & Gelda cards with implant stickers: stickers are not copied.
  - A loose upload can repeat photos already uploaded in another loose file (new photos of the same cards, so the
    duplicate check does not catch them). Read them again and say "photographed twice" with the other photo name in
    Unsure; approving joins the same patient.
  - **Other clinics' cards (owner, 2026-12-08):** read them the same way; **first name, last name and phone matter
    most**, anything else readable (address, age, card date, card number) is a plus.
  - *Klinike Dentare "biodent"* – *Kartelë Dentare* (Dr. Luela Mamaj & Dr. Armand Alushi): "Gjeneralitetet e
    pacientit" → Emri/Mbiemri, Adresa, Nr. Cel; Datëlindja and Profesioni → extra kinds only. The clinic's printed
    address/phone/e-mail/Facebook are never the patient's; systemic diseases, medicines, allergies and the
    "Historia mjekësore" checklist are not copied. Kind `card`; it starts a new patient.
  - More x-ray centres (2026-12-08), read like the envelopes above (name + date, kind `other`, centre's address and
    phone never copied): Radiologji Nënë Tereza, Bosco Scan, Studio Vlora, Grafi Dentare Brryli, Grafi Dentare 3D
    (Tereza), Grafi Dentare Kamza 1 (green form), Grafi Dentare Panoramex "Kristal", Klinika Egian, Radiologji Dentare
    Dixhitale Panoramex, Studio Real Grafi Dixhitale; plain envelopes marked "Intraoramex Maxilla/Mandibula". An
    envelope or CD photographed twice is one patient. An envelope whose name is cut off at the photo edge: alone
    with nothing readable → `not_patient_photos` (say why); with a date only → its own patient with an empty name,
    flagged in Unsure for a retake or Skip.
  - A doctor's or surgeon's stamp (e.g. "Studio Dentare Eda & Gelda", a surgeon's report on a card): the stamp phone
    is not the patient's; diagnoses are not copied. A prescription slip ("Recetë pa rimbursim") goes with its
    patient as `other`; a phone on it goes in only if it is clearly the patient's (else Unsure).
  - Eda & Gelda cards sometimes have a date of birth in the Mosha line → extra kind "date of birth", age left empty.
  - A printed diet / meal-plan sheet with no name is not a patient page (`not_patient_photos`).
  - **Several dated payments on one card:** the CRM keeps one payment per file, so the first dated row is the
    payment and the other dated rows go in the note ("also paid … on …") for the owner to add by hand.
  - A price quotation goes under Preventiv photos. Its total is **not** a payment (a quotation is never revenue):
    Paid is filled only from a clear "paguar / pagato / paid" amount or from what the owner says.
- Names in normal capitals (CARMELINA → Carmelina); keep accents only when clearly written.
- Phone: add the country code when it is clear: +39 for Italian mobiles (3xx…), +355 for Albanian (06x…), keep
  00xx / +xx as written. Without a code the import guesses Albanian, then Italian.
- Dates as dd.mm.yyyy. Every photo file name in exactly one row; rows in photo order.
- Anything not certain (a letter, a digit, which patient a page belongs to) goes in Unsure with the alternatives,
  e.g. "name Agron or Agroni". Never guess silently.
