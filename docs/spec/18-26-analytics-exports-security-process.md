# DREAM DENTAL CLINIC — CRM Specification, Sections 18–26

Source: the client's specification, received 2026-10-25. This file is a faithful condensed copy. Requirements in **bold** are hard rules.

## 18. Campaign and business analytics
- Reports: leads by campaign, source and status; conversion rates; cost per lead; quotation totals and acceptance rates; finalized treatment values; payments collected; outstanding balances; clinic-paid patient expenses; revenue and expenses by period.
- Acquisition cost and spend vs conversions vs revenue, where the data allows.
- **Every financial metric is clearly labeled.** Ad cost ≠ patient travel expense. Payments ≠ quotation totals.
- Filter by date range and campaign.

## 19. CSV and ZIP exports (critical, test thoroughly)
- **CSV:** patient details, custom fields, tags, attribution, statuses, quotations, payments and refunds, expenses, appointments, travel, follow-ups, dates and notes.
- UTF-8, correct escaping, **protection against formula injection.**
- One-to-many data goes into **separate related CSVs inside a ZIP**, with a documented structure. No misleading duplicated rows.
- **ZIP of documents**, organized by patient and category: photos, X-rays, medical history, consents, **every quotation version and PDF**, reports, prescriptions, travel docs and receipts, payment receipts, other.
- **Manifest** mapping each file to its patient record, with metadata. **Originals only, never just previews.**
- Safe filenames with no path collisions. Downloads are protected.
- Large exports show progress and errors. **Failed files are reported, never silently skipped,** and can be retried.
- Exports are not backups. Backups are a separate feature.

## 20. Audit history and data integrity
- Audit: lead and patient create/edit, merges, clinical notes, quotations and prices, revisions and status changes, payments, refunds and balance-affecting changes, expenses (create, correct, cancel), appointments, travel, custom fields, integration imports and corrections.
- Each entry records timestamp, shared account, record, action, and before/after values.
- **No passwords, secrets or unnecessary sensitive data in audit logs.**
- Transactions and constraints protect financial and relational integrity.
- **Records are archived by default.** Permanent deletion is controlled and limited. Archiving never destroys audit history or financial records.

## 21. Security and privacy
- HTTPS, password hashing, secure cookies, CSRF, injection and XSS protection, server-side authorization, private storage, validated uploads with safe names and size limits, secrets in the environment, secure OAuth token storage and refresh, rate limiting on login and sensitive endpoints, safe errors, logging and monitoring.
- No patient files in public static directories.
- Send as little sensitive data as possible to external services, while respecting the clinic's chosen configuration.
- Document privacy responsibilities for the clinic's jurisdiction. **Do not claim legal compliance without validating it.**

## 22. Backups and restoration
- Automated backups of the database **and** documents. **Keep daily backups for 30 days and monthly backups for 12 months.**
- Separate, private, access-controlled, encrypted backup storage.
- Document the schedule, verification, retention, restore procedure, and recovery when hosting or storage fails.
- **A backup is not done until a restore has been tested** in a non-production environment.
- Backup failures are monitored and their status is shown to the admin.

## 23. Settings
- Branding and contacts, default quotation currency, EUR/ALL rate, follow-up delays, price catalogue, custom fields, Google Calendar connection and calendar choice, Meta status, WhatsApp config and status, export settings, other safe business defaults.
- **Never display secrets.** No business rules hardcoded in the frontend.

## 24. Development process (the client's stage order)
1. **Foundation:** project, database, auth, responsive nav, branding settings, core models and migrations, dev environment, setup docs.
2. **Core CRM:** leads, patients, tags, custom fields, pipeline; duplicate detection and merging; patient records and folders; search and filters; dashboard and quick actions.
3. **Quotations and finances:** catalogue, quotations and versioning, PDF and sharing, payments, refunds, balances and currency, expenses and automatic travel expenses.
4. **Appointments and travel:** appointments, reminders, travel bookings, Google Calendar two-way sync, conflicts and recovery.
5. **Integrations:** Meta lead import, campaign spend, WhatsApp (if feasible), fallbacks and health monitoring.
6. **Exports, security and operations:** CSV and ZIP, audit, backups and restore tests, hardening, deployment with domain and HTTPS.
7. **Testing and launch:** automated tests, E2E, real mobile sizes, critical workflows, fix everything that fails.

At **each** stage: explain → implement → test → fix → update docs → list the credentials and decisions needed.
- **No fake or decorative features presented as working.** A blocked integration gets its structure built, the blocker explained, a manual fallback, and a clear "unfinished" label.

## 25. Mandatory acceptance tests
The full checklist is tracked in [`docs/ACCEPTANCE.md`](../ACCEPTANCE.md). Areas covered: lead management, patient folders, quotations (long quotations, page breaks, missing fields, EN and IT), payments and expenses, appointments and follow-ups, Google Calendar, exports, reliability and operations.

## 26. Final standards
- Few clicks, clear patient timelines, fast mobile document browsing, reliable calculations, obvious financial distinctions, accurate statuses, searchable records, helpful errors, consistent EN and IT, straightforward maintenance.
- **Out of scope unless requested later:** inventory, lab cost accounting, e-signatures, full accounting, automated patient messaging, complex odontogram.
- **Never fabricate** integration results, ad data, calendar sync or backup success.
- Sample data is clearly labeled, easy to remove, and never mixed with real data.
- Use **fake patients only** until authentication, private storage, backups and restore have been verified.
