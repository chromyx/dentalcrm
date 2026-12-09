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

## Status (2026-12-09, end of day)

K1–K3 are written on branch `claude/klinika` (not merged into `develop`):
`apps/clinic` (Doctor, Receipt with its own number series K2026-0001, QR token, NIVF), `Visit.doctor`, the Klinika
page, the new-patient / new-visit screen (`static/js/clinic.js`, reuses the tooth picker of `rows.js`), the 80mm page,
the A4 PDF, the public QR page `/r/<token>/`, Settings → Doctors (Gelda Lilo added by migration), staff land on
Klinika after login, Albanian as a third language (`sq`), Lek shown as "384.000 Lek" in Albanian, `segno` for QR codes.
Klinika reads phone numbers as Albanian (069… → +355), unlike the rest of the CRM (default region IT).

**To finish next session:**
1. Albanian texts: create `locale/sq/translations.py` (reuse `run()` from `locale/it/translations.py` with an SQ table),
   cover every text on the Klinika pages, the menu, the layout and the login page; re-run `locale/it/translations.py`
   (Italian for the new texts is already in its table, not compiled yet).
2. Run the whole test suite (`apps/clinic` tests: 21 of 22 pass; the one failing waits for the Albanian texts).
3. Try it in the browser on PC and phone size; print test on the Xprinter at the clinic (K6 steps).
4. PRIVACY.md line for the QR page; merge into `develop`, owner tries it, deploy.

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
