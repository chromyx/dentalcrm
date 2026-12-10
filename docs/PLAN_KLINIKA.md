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

- **Owner's changes after trying it (2026-12-10, evening):** treatment names in Albanian (`Service.name_sq`, filled by
  migration catalogue 0009 for all 39 live treatments, editable in the price list; Klinika's list and receipts use them,
  Italian when empty); doctors Eda Jemin and Bisera Hadroviq added (clinic 0003); "radiografi" instead of "rëntgen";
  "not a fiscal invoice" line and the DentalSoft hint removed; next appointment and reminder are two boxes; "pays the
  rest by" date (only when they owe): printed on the receipt and a reminder that day; check-ups and "pay the rest" show
  in the calendar; Klinika reminders have a WhatsApp button with the Albanian message already written (free: staff
  press Send). The screen was reworked for tired dentists: numbered steps, doctors / currency / payment / reminder as
  tap buttons, one-tap most-used treatments (Klinika's own use, everyday treatments until then) that open the tooth
  chart, All / Nothing for the payment, quick dates for the next appointment, a live receipt panel on computers and the
  total on the phone's save bar, the last doctor remembered on each computer, photos/date/note folded away.

**Next:** nothing for reminders: the owner keeps the free WhatsApp button (decision 2026-12-10, below). Small: the calendar and Finances pages are only partly
Albanian (whole-CRM translation pass).

### Automatic reminders by WhatsApp or SMS (checked 2026-12-10; owner chose WhatsApp)
- **Free, built:** the WhatsApp button on each Klinika reminder (wa.me link with the text ready). Staff press Send.
- **Automatic WhatsApp:** Meta's WhatsApp Business Cloud API. A reminder is a "utility" template message: about
  **$0.02 per message to Albania** (third-party rate cards, May 2026; check Meta's rate card), free when the patient
  wrote to the clinic in the last 24 h. Needs a phone number not used in the WhatsApp app, Meta business verification
  and approved templates; the clinic's Meta app (E2) can be reused. ~500 reminders a month ≈ $10.
- **Automatic SMS:** Twilio about **$0.11–0.14 per SMS** to Albania, Plivo $0.10–0.15 (list prices seen 2026-12-10).
  Local Albanian SMS gateways may be cheaper; ask the operators (One, Vodafone) for a business offer.
- Recommendation: WhatsApp Cloud API (cheapest, what patients use); SMS only for patients without WhatsApp.

### Automatic WhatsApp reminders (built 2026-12-10, switched off: owner keeps the free button)
**Decision 2026-12-10:** the clinic's number (+355 69 876 7575) is in the WhatsApp app. Registering it for the Cloud API
in Business settings would log the phone out of WhatsApp and lose its chats; keeping both on one number
("coexistence") works only through a paid partner's sign-up. The owner chose to keep the free WhatsApp button only.
The code below stays, off; to switch it on later, use a second SIM that is in no WhatsApp app (or a partner) and follow
the steps below with that number. Nothing was created in Meta.
**How it works:** every morning at 10:00 (`clinic.whatsapp_reminders`, `apps/clinic/whatsapp.py`) the CRM sends each
open Klinika reminder due today (or up to 2 days late) to the patient's phone: check-ups with `kujtese_kontrolli`,
"pay the rest" with `kujtese_pagese` (skipped when the rest was paid). One message per reminder (`WhatsAppMessage`),
a failed one is tried again the next mornings, 3 times at most. Klinika shows "✓ sent by WhatsApp" or the error next
to the reminder; staff still press Done after the patient answers. Settings → WhatsApp (Owner): number ID, key
(encrypted, never shown again), template names, a test send and the last 20 messages.

**How the clinic pays:** Meta charges the card added in WhatsApp Manager → Billing (Business settings → Payment
methods), in USD, per message delivered; the bill comes monthly or when a threshold is reached. A reminder is a
"utility" message: about $0.02 to an Albanian number (more to Italian numbers, about $0.03). Messages the patient
answers within 24 h cost nothing extra. Analytics in WhatsApp Manager shows what was spent.

**Owner's setup (once, about an hour plus Meta's waiting):**
1. A phone number for the clinic's WhatsApp sending that is **not** in the WhatsApp app (a new SIM, or a landline that
   can receive the code by call). A number already in WhatsApp must be deleted from the app first.
2. <https://business.facebook.com> → Settings → Accounts → **WhatsApp accounts** → Add → follow the steps with that
   number (display name: DREAM DENTAL CLINIC). Meta may ask for business verification (NIPT document).
3. WhatsApp Manager → **Billing** → add the card.
4. WhatsApp Manager → **Message templates** → Create → category **Utility**, language **Albanian**, two templates:
   - `kujtese_kontrolli`: "Përshëndetje {{1}}, ju shkruan {{2}}. Ka ardhur koha për kontrollin tuaj: na shkruani ose na
     telefononi për të lënë një takim. Faleminderit!"
   - `kujtese_pagese`: "Përshëndetje {{1}}, ju shkruan {{2}}. Ju kujtojmë se keni ende për të paguar {{3}}. Faleminderit!"
   ({{1}} = first name, {{2}} = clinic name, {{3}} = amount, e.g. "6.000 Lek".) Approval usually takes minutes to a day.
5. Business settings → **System users** → Add (Admin) → Assign assets: the WhatsApp account (full control) → Generate
   token, permissions `whatsapp_business_messaging` and `whatsapp_business_management`, expiry **Never**. Copy it.
6. WhatsApp Manager → **API setup** (or Phone numbers) → copy the **Phone number ID**.
7. CRM → Settings → **WhatsApp**: paste the ID and the token, Save, **Send a test** to your own phone; when it arrives,
   tick "automatic reminders are on" and Save.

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
