# DREAM DENTAL CLINIC — CRM Specification, Sections 10–17

Source: the client's specification, received 2026-10-25. This file is a faithful condensed copy. Requirements in **bold** are hard rules.

## 10. Quotations and PDF generation (top priority)
- **Price catalogue:** procedure name (EN and IT), description, default price, active/inactive, notes. Prices are editable. A price can be overridden on one quotation without changing the catalogue.
- **Builder, started from the patient record:** pick the patient, add catalogue items, set quantities, adjust prices, set a discount, add notes and payment/deposit details, set validity, then save and generate the PDF.
- **PDF contents:** clinic branding and contacts, patient details, reference and date, itemized lines with quantities and subtotals, discount, final total, deposit/payment info, validity, notes and terms.
- **No tax or VAT** in release 1.
- **Currency:** EUR by default, ALL optional. Labels are clear. **Currencies are never mixed in one total.**
- Each quotation has a status (Draft, Sent, Accepted, Declined, Expired), creation date, version number, total, currency, a **snapshot of lines and prices**, the saved PDF, acceptance status and notes.
- Acceptance is tracked manually (verbal confirmation). No e-signature. Signed acceptance or consent scans can be uploaded.
- **A revision creates a new version.** Older versions keep their prices, PDF, status and date.
- PDF: consistent page breaks and typography. Preview, download, share from the phone (native share sheet), and save to the patient's Quotations folder.
- No built-in email or WhatsApp sending in release 1.
- The design must work without the real logo and be adjustable later to match the clinic's existing "preventiv".

## 11. Appointments and Google Calendar
- Types: consultation, treatment, second visit, follow-up, other.
- Scheduling, rescheduling, cancellation, no-show, status, staff-facing reminders, links to patient, treatment and travel, notes.
- **Google Calendar two-way sync** with an admin-selected calendar. CRM events go to Google, Google changes come back where supported, and changes are reconciled. No duplicate events. Failures are retried and shown on the integration health page.
- **Conflicts:** detect them, notify the user and let the user choose. Never silently overwrite.
- Store external event IDs and sync metadata. Handle deletions and cancellations carefully.
- **The fields included in calendar events are configurable.** Explain the privacy risk: calendar viewers may not be authorized to see patient data.
- OAuth only. Never ask for or store Google passwords.

## 12. Travel and arrivals
- Track flights, hotels, transfers and taxis; arrival and departure date and time; second-visit date; projected return; booking reference; supplier; confirmation docs; receipts; estimated and actual cost; currency; who paid; status; notes.
- Statuses: **Planned, Booked, Changed, Cancelled.**
- Upcoming arrivals and departures appear on the dashboard.
- A clinic-booked flight **auto-creates a linked travel expense.**
- A booking never marks a quotation accepted or a treatment completed.
- When a booking changes or is cancelled, **flag the expense for review.** Never delete financial history.

## 13. Payments, balances and currencies
- A simple manual ledger, not an accounting system.
- Track quoted amount, final treatment price, deposits, payments, refunds, outstanding balance, method, date, currency, notes, and the related quotation or treatment.
- Partial and multiple payments are supported.
- **The balance is calculated from transactions with explicit rules.** Deposits are not double-counted.
- A quotation is not a payment. Clinic-paid travel is not revenue.
- Corrections keep an audit history. **Never silently rewrite or erase transactions.**
- **Currency:** EUR is the reporting currency and ALL is supported. The admin manages the exchange rate. Each transaction stores its original amount and currency, the **rate used** and the **converted EUR amount**. Changing the rate later never recalculates history.
- Financing is a simple tag or indicator only. No loan or interest workflow.

## 14. Patient-related expenses
- Categories in release 1: flights, hotels, taxis and transfers, X-rays and radiographs. **No** implant, lab or material cost accounting.
- Fields: patient, category, description, amount and currency, date, who paid, supplier, receipt, related booking, status, notes.
- Manual entry is always allowed.
- The €3,000 threshold is **only a configurable suggestion.** Never auto-approve, deny or create expenses because of it.
- Clinic-booked flights, hotels and transfers auto-create one linked expense. It is editable. **No duplicates** when a booking syncs or changes. Changes and cancellations flag it for review.

## 15. Follow-ups and dashboard reminders
- Rules-based tasks, shown **in the CRM only.** No emails and no patient reminders.
- Default rules, editable: quotation sent → +2 days; no response → +7 days; missed appointment → same day; treatment completed → +1 day.
- Track due date, reason, last-contacted date, days since contact, status, notes, completion date.
- Due and overdue tasks are prominent. Completing a task records the contact result and optionally schedules the next one.
- **Idempotent:** no duplicate reminders from page loads or job reruns.
- Contact dates and follow-ups can be corrected manually.

## 16. WhatsApp Business and messaging
- The clinic currently uses the WhatsApp Business **app** on a phone. Research an approved provider that works with that setup, otherwise official Meta options. **No unofficial or scraping methods.**
- Messenger may come later. Viber is a possible future integration.
- Goals, only where genuinely supported: sync last-contacted date, show days since contact, sync labels, keep CRM tags, record contact events and short notes, link conversations to the right lead or patient.
- Manual contact logging is always available.
- **Verify the API's actual capabilities before building.** Never promise unsupported sync. CRM tags work independently of WhatsApp labels.
- Visibly distinguish **synced / manual / errored or stale** data.
- Do not import full message content unless it is supported, authorized and needed.
- Integration health page: status, last sync, failures, retries, manual recovery.

## 17. Meta lead forms and ad data (early priority)
- The clinic will provide admin access to its Business assets, Page and ad account.
- Import selected leads from lead forms: details, creation date, source, campaign/ad set/ad IDs and names, form IDs, import status, external lead ID.
- Manual entry and corrections are always possible.
- **No duplicate imports:** match on external ID plus phone and email. Re-running an import is safe.
- Ad spend is a **separate capability.** Pull it where permissions allow. Label each figure **synced / estimated / manual.** Show cost per lead when the data is sufficient.
- Attribution runs through lead → patient → quotation → revenue.
- **Never invent spend** or attribute costs without data. Manual fallback for spend and leads.
- Reliability: secure OAuth and token handling, connection status, health dashboard, retries, duplicate protection, clear errors, manual recovery. **Never lose a lead silently.**
