# DREAM DENTAL CLINIC — CRM Specification, Sections 1–9

Source: the client's specification, received 2026-10-25. Sections 10–26 come later, each in its own file in this folder.

## 1. Role and overall objective
- Build a complete, production-ready, web-based CRM for DREAM DENTAL CLINIC. It manages leads, patients, treatment quotations, appointments, travel, payments, expenses, ad campaigns, patient documents and follow-ups.
- It must be a working application. A mockup, prototype or set of disconnected pages does not count.
- Develop and test it locally first. Then deploy it to private managed hosting with a custom domain, HTTPS, a private database and private document storage.
- The owner is not a developer. Build in small steps, explain setup in plain language and keep daily use non-technical.
- **Priorities, in order:**
  1. Simple, fast, reliable daily use, especially on mobile.
  2. Correct quotation generation and PDF downloads.
  3. Easy patient folders (photos, X-rays, quotations, documents).
  4. Reliable lead tracking, campaign attribution and patient conversion.
  5. Accurate payment, expense and balance calculations.
  6. Reliable CSV and ZIP exports.
  7. Google Calendar sync and Meta lead integration.
  8. Strong security, backups and tested recovery.
- Do not trade working functionality for complexity.

## 2. Technology stack and architecture
- Backend: Python and Django. Database: PostgreSQL.
- Frontend: responsive JavaScript. Use Django templates with light JS, or a framework only if it clearly improves usability.
- A task queue for scheduled reminders, integration retries and recurring backups.
- Files: private object storage in production and private local storage in development.
- PDFs: generated on the server, with consistent typography and layout.
- Deployment: managed hosting, a private database, private storage, HTTPS, secrets from the environment and automated backups.
- Tests: Django tests or pytest, integration tests and browser end-to-end tests.
- Modules: auth and settings, leads and campaigns, patients and medical folders, quotations and price catalogue, appointments and Google Calendar, travel, payments and expenses, follow-ups and dashboard, integrations, documents and exports, audit logging and backups.
- Business logic lives in reusable services. Operations that must succeed or fail together run in DB transactions.
- Deliver migrations, environment config, pinned requirements, development setup docs and production deployment docs.

## 3. Account and access model
- One shared administrator login for the first release. It has full access to everything.
- Secure password hashing, protected sessions, CSRF, login rate limiting and sensible session expiry.
- No hardcoded secrets and no default production password. Create the admin with `createsuperuser` or a documented environment-based bootstrap.
- The design must let separate users and roles be added later without a database redesign.
- The audit trail records timestamps, changes and the shared account. It must not claim to identify individual staff. **Document this limitation.**

## 4. Language and branding
- Temporary professional branding that is easy to replace. The real logo and assets will come later.
- English and Italian UI switching, fully translated (not just the nav).
- English and Italian quotation and document templates.
- A settings area for the clinic name, logo, address, phone, email, website and other details. No hardcoded branding anywhere.
- Consistent branding on PDFs and printable documents.
- Dates and currency are formatted according to the selected language.

## 5. Interface and navigation
- Desktop: a responsive sidebar. Mobile: a compact menu. No full-page horizontal scrolling on phones. Buttons, inputs, uploads, tables and PDF previews must be usable on mobile.
- Nav: Dashboard, Leads, Patients, Quotations, Appointments and calendar, Travel, Payments and expenses, Campaigns and analytics, Documents and exports, Integrations, Settings.
- Avoid duplicate pages. Put common actions inside the relevant records.
- **Global search** across patient and lead names, phones, emails, quotations and their references, and campaign names.
- Every major list has filters, sorting and pagination.
- **Quick actions:** add lead, add patient, upload patient photo or document, record payment. Creating a quotation, appointment or expense should be easy from the patient record.

## 6. Dashboard
- **Top (daily operations):** follow-ups due and overdue, today's appointments, upcoming arrivals, upcoming flights and departures, upcoming second visits, outstanding tasks, recent leads needing contact, and failed or disconnected integrations. Every item is clickable and opens its record.
- **Below (summaries):** new leads by period, leads by campaign and source, lead-to-patient conversion, quotations sent and accepted, quoted vs finalized treatment value, revenue collected, outstanding balances, ad spend, cost per lead and acquisition cost, and clinic-paid travel and other expenses.
- Date filters and breakdowns.
- Keep these distinct: **quoted** vs **finalized** vs **received** vs **outstanding** vs **expenses**. A quotation is never revenue.

## 7. Leads and campaign attribution
- Leads are tracked from arrival, even if they never convert.
- Manual creation, plus import of selected leads from Meta lead forms through an approved integration.
- Fields: source, campaign, ad set and ad attribution; received date; name, phone and email; notes; follow-up date; editable tags; contact history and last-contacted date; status and loss reason.
- Keep the form simple. Optional fields stay optional.
- **Pipeline:** New → Contacted → Information sent → Quotation sent → Follow-up due → Interested → Booked → Arrived → Treatment ongoing → Completed. Lost and Returning patient are also tracked.
- The lead pipeline and the patient's treatment journey are **separate concepts**. Existing patients are not forced through the lead pipeline.
- **Conversion** to a patient keeps all lead data, attribution, creation date, notes, contact history, quotations and follow-ups. It creates no duplicate person, and the lead stays linked to the patient.
- **Duplicate detection** by phone and email on create and import. A warning lets the user open the existing record, continue anyway or merge. A merge keeps attribution, communications, quotations, appointments, payments, documents and audit history. It never silently deletes anything.
- **Custom fields** for leads and patients: text, number, date, dropdown and checkbox. An admin UI defines them. Values are stored in a structured way. Changing or removing a field warns before historical data is lost.

## 8. Patient records
- One central record with tabs or sections.
- Fields: full name, date of birth (with age shown), phone with country code, email, nationality, preferred language, address, tags, notes, lead source and campaign, and status. Anything else is optional or a custom field.
- **No tooth-by-tooth odontogram** in release 1.
- Clinical: treatment plan and procedures, clinical notes, treatment dates and status, linked photos and documents, treatment reports, appointments, quotations and payments.
- No structured medical-history questionnaire. Medical-history documents are uploaded to their folder.
- **Journey stages:** lead converted, interested, visit planned, travel booked, arrived, treatment in progress, second visit required, completed, returning, lost or inactive.
- A booked flight does not mean the quotation was accepted or the treatment is done. "Confirmed to come" is a manual flag. Travel bookings have their own statuses.

## 9. Patient document folders
- Each patient has a folder that is easy to open on a phone. Standard sections: Before photos, After photos, X-rays and scans, Medical history, Consent forms, Quotations, Treatment reports, Prescriptions, Travel, Payments and receipts, Other.
- Upload from the phone camera, the gallery or a file picker. Images and PDFs only, with type and size validated.
- Metadata: patient, category, original filename, upload date, photo or document date, optional treatment link, optional notes, file type and size.
- **The original is kept unchanged.** Thumbnails and previews are generated separately. Originals can be downloaded.
- **Before and after comparison** shows chosen photos side by side, with dates and treatment labels. It works on desktop and mobile.
- **Privacy:** no public or guessable URLs. Every file request is authorization-checked and served through short-lived signed links or equivalent.
- Exports include the original files, not thumbnails.
