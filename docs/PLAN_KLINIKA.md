# Plan: "Klinika" — local patients, receipts, schedule (2026-12-09)

The owner wants doctors and staff to register a walk-in (mostly Albanian) patient in seconds, record what was done
to which teeth and the price, print a receipt on the 80mm Xprinter and an A4 invoice, keep photos, book the next
appointment and leave a reminder (e.g. 6 months). Model: the DentalSoft screens (owner's photos 2026-12-09), but simpler.

## Decisions (owner, 2026-12-09)

| Topic | Decision |
|---|---|
| Fiscal invoice | The CRM prints an **80mm receipt + A4 invoice copy with our own QR**. The legal *faturë tatimore* (NIVF, tax-office QR) keeps coming from DentalSoft / the fiscal device; staff can type its NIVF into the CRM. Fiscalizing from the CRM itself (certificate + certified software) would be a separate project. |
| Doctors | **A list of doctor names in Settings** (first: Gelda Lilo). Staff pick the doctor; no doctor logins. |
| Language | Albanian (`sq`) becomes a **third language**. The new screens, receipt, invoice and schedule are fully Albanian now; the rest of the CRM is translated later in one pass. |
| Xprinter | **USB to the reception PC.** The CRM opens an 80mm receipt page; Chrome prints it to the Xprinter (one shortcut setting = no print window). |
| Who sees it | **Staff land on Klinika right after login.** Owner and Admin open it from the menu. |
| QR code | Opens the **full receipt** (logo, Dream Dental font and colours, doctor, patient name, treatments, totals) like the DentalSoft one but cleaner. Owner's choice; the link is long and random (never guessable), not indexed by Google, and can be switched off. Address, ID number and phone are *not* shown on it. |
| Balance | In Finances: **Meta patients** (came from a Meta lead) vs **Albanian/local patients** (added with the new button), each with income, costs and what is left. Nobody ticks anything. |
| Menu | New first item **Klinika**: Klinika, Today, Leads, Patients, … |

## Defaults chosen for the owner (change any time)

- Prices in **Lek** by default; EUR possible. Money rules unchanged (frozen EUR value, currencies never mixed).
- "Paid" starts at the full total; if the patient pays less, the rest shows as **owed (Debitor)**.
- Phone and photos are optional, so a patient can be saved with just a name.
- Our receipt numbers are a **separate series** from DentalSoft's (#0000154…), so the two are never confused.
- Reminders show on Klinika/Today and in the patient file when due. No automatic WhatsApp/SMS (E4 still undecided).

## Status (2026-12-10, evening)

**K1–K5 done ✅, on `develop` and `main`** (`main` updated 2026-12-10; live once Coolify redeploys). K6 is the owner's
printer setup at the clinic (steps below).

- **K1–K3:** Albanian texts for every Klinika page, the menu, the layout and the login page (`locale/sq/translations.py`,
  0 missing there; the rest of the CRM still shows English in Albanian). Tried in the browser on PC and phone size: new
  patient → tooth chart → price from the price list in lek → total and paid → receipt K2026-0001 with what is still owed
  → 80mm page → QR page without login.
- **K4:** the Klinika screen has a **"Herën tjetër"** box: next appointment (date + time + what) and a check-up reminder
  (none / 3 / 6 / 12 months). The appointment becomes a booked visit with the doctor (shows in the calendar and is printed
  on the receipt as "Takimi i radhës"); when the patient comes back that day, "Regjistro vizitën" fills in that booked visit
  instead of making a new one. The reminder is a follow-up (`rule_key` `klinika:<visit>`) due that many months after the
  visit; it shows on Today and in the patient file, and on Klinika ("Kujtesat për kontroll") once due. The Klinika page also
  lists today's appointments. Calendar → doctor picker shows one doctor's week (only their visits and appointments).
  Klinika visits never show as "arrives today" (local patients do not fly in).
- **K5:** Finances → **"Bilanci: Meta dhe Klinika"**: Meta patients (have a lead from Meta, `external_id` `meta:…`),
  Klinika patients (have a Klinika receipt and no Meta lead) and Others, each with patients, received, costs and what is
  left for the chosen period. All advertising counts as the Meta patients' cost. A Meta patient who also gets a Klinika
  receipt stays Meta.

**Owner, before the clinic uses it:**
1. Settings → Clinic details: fill NIPT (K31629026K), address (Rr. Ramazan Demneri) and phone (+355 68 332 6375), as on
   the DentalSoft receipt; they print on every receipt. Settings → Exchange rate must be set for lek prices.
2. Settings → Doctors: add the other doctors.
3. Each reception PC and phone: press **SQ** once (bottom of the side menu); it is remembered for a year.
4. Buy the .al domain before printing QR receipts (see "Watch out").
5. Xprinter setup (K6) below, then a test print.

**Next (small follow-ups, not started):** Albanian names in the price list (today the quick list shows the Italian
names; staff can type any name); the calendar and Finances pages are only partly Albanian (whole-CRM translation pass);
automatic WhatsApp/SMS reminders wait for the E4 decision.

### K6 — Xprinter on the reception PC (USB)
1. Install the Xprinter driver (CD in the box or the Xprinter website) as administrator; pick **80mm** and the USB port.
2. Windows Settings → Bluetooth & devices → Printers → the Xprinter → Printing preferences: paper **80 × 297 mm** (or the
   80mm roll), cut at the end of the document.
3. In the CRM open a receipt → **Printo faturën (80mm)** → Destination: the Xprinter → More settings: Margins **None**,
   Headers and footers **off**. Chrome remembers these for next time.
4. Optional one-click printing: a Chrome shortcut with `--kiosk-printing` at the end of its Target prints at once to the
   *Windows default printer* without the print window. Only worth it on a PC whose default printer is the Xprinter,
   because A4 prints from that shortcut would also go to the Xprinter.

### Built on 2026-12-09

K1–K3 were first written on branch `claude/klinika`:
`apps/clinic` (Doctor, Receipt with its own number series K2026-0001, QR token, NIVF), `Visit.doctor`, the Klinika
page, the new-patient / new-visit screen (`static/js/clinic.js`, reuses the tooth picker of `rows.js`), the 80mm page,
the A4 PDF, the public QR page `/r/<token>/`, Settings → Doctors (Gelda Lilo added by migration), staff land on
Klinika after login, Albanian as a third language (`sq`), Lek shown as "384.000 Lek" in Albanian, `segno` for QR codes.
Klinika reads phone numbers as Albanian (069… → +355), unlike the rest of the CRM (default region IT).

PRIVACY.md has the QR page line. The 80mm receipt prints from a hidden frame on the receipt page, so only that page may
be framed, and only by the CRM itself.

## Steps

1. **K1 Base:** Albanian language, doctor list in Settings, "Klinika" first in the menu, staff land there after login.
2. **K2 New patient (big button "+ Pacient i ri"):** one screen, works on PC and phone. Name, phone, doctor, date,
   tooth chart (tap teeth) + treatment from the price list *or* typed by hand + price, paid amount and how, photos/x-rays.
   Saves the patient, a finished visit with its treatments, the payment and the photos (Documents) in one go. All audited.
   The same screen adds a new visit for a patient who is already in the CRM.
3. **K3 Printouts:** 80mm receipt (Xprinter) and A4 invoice PDF with the logo, NIPT, address, doctor, treatments,
   totals, the NIVF field and the QR; the public receipt page the QR opens.
4. **K4 Schedule and reminders:** next appointment from the same screen; a schedule per doctor (day/week) inside the
   existing calendar; "Kujtesë pas 3 / 6 / 12 muajsh" makes a follow-up due on that date.
5. **K5 Finances:** the Meta vs Albanian balance.
6. **K6 Reception PC setup:** steps for the Xprinter driver (paper 80mm), Chrome margins "None", and the Chrome
   shortcut with `--kiosk-printing` for one-click printing.

## Watch out

- **QR and the domain:** a printed QR keeps the address it was printed with. Buy the .al domain *before* printing QR
  receipts, or keep the old address forwarding to the new one forever; otherwise old receipts stop opening.
- **Privacy:** the QR page shows the patient's name and treatments to whoever holds the paper (owner's decision). Add a
  line to PRIVACY.md when K3 is built.
