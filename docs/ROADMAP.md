# DREAM DENTAL CLINIC CRM — Roadmap (draft)

Status: **draft, based on spec sections 1–9 only.** It gets revised once sections 10–26 arrive.
Spec files live in [`docs/spec/`](spec/).

## How we work
Each phase follows the same loop, and every phase ends with something you can use.
1. **Agree:** I summarize what the phase delivers and ask any open questions.
2. **Build:** models and migrations, services (business logic), screens and translations (EN/IT).
3. **Test:** automated tests for the logic, then a manual check on desktop and phone width.
4. **You try it:** I give you plain steps to open it and check it.
5. **Lock in:** commit to git, update this roadmap and move on.

## Foundational decisions (hard to change later, so we settle them now)
| Topic | Decision | Why |
|---|---|---|
| People model | One **Person** record per human. A **Lead** (pipeline, attribution) and a **Patient profile** (journey, clinical) both hang off it. | Conversion adds a patient profile to the same person, so nothing is copied or duplicated and history stays attached. Merging two people means re-pointing their records to one Person. |
| Pipeline vs journey | Separate status fields and separate history tables | Required by §7 and §8 |
| User model | Custom Django user model from day 1. Every audited change stores the account. | Makes it possible to add individual staff accounts and roles later without a redesign (§3) |
| Custom fields | A definitions table plus validated JSONB values. Removed fields are archived, never deleted. | Structured, filterable, and no silent data loss (§7) |
| Money | Decimal amounts with a currency, never floats. Quoted, finalized, received and expense amounts are kept as separate concepts. | §6 and priority 5 |
| Files | Private storage that is never publicly reachable. Every download is permission-checked and uses short-lived signed links. Originals stay unchanged and thumbnails are separate files. | §9 |
| Frontend | Django templates with HTMX and Alpine.js, styled with Tailwind, mobile-first | Fast and simple, with no separate app to maintain |
| PDFs | WeasyPrint (HTML/CSS to PDF), run inside Docker | Reliable typography, and the same templates serve EN and IT |
| Background jobs | Celery with Redis, plus scheduled tasks (beat) | Reminders, integration retries, backups |
| Dev environment | Docker Compose: app, PostgreSQL, Redis | Same setup on every machine and close to production. Avoids Windows-specific PDF library problems. |
| Translations | Django i18n (gettext) from the first screen | Full EN/IT, not a translation pass at the end |
| Audit | One audit log for every change: who (the shared account), when, and before/after values | §3. The log is honest that it cannot identify individual staff. |

## Phases
Ordered by the spec's priorities and by which parts depend on which.

| # | Phase | Spec | Delivers |
|---|---|---|---|
| 0 | **Foundations** | §2–5 | Project skeleton, Docker dev setup, secure login (rate limiting, session expiry), clinic settings and branding, EN/IT switching, sidebar and mobile menu layout, audit log, test setup |
| 1 | **People: leads and patients** | §7, §8 | Person, lead and patient profile; pipeline and journey; tags, notes, contact history, follow-ups; duplicate warnings; lead-to-patient conversion; custom fields; list filters, sorting and pagination; global search; quick actions |
| 2 | **Patient folders and documents** | §9 | 11 standard folders, phone camera and gallery upload, validation, thumbnails, private signed downloads, before/after comparison |
| 3 | **Clinical** | §8 | Treatment plans and procedures, clinical notes, treatment reports, files linked to treatments |
| 4 | **Price catalogue and quotations** | §1 priority 2, later sections | Price list, building quotations, EN/IT PDF with branding, quotation statuses, saving to the patient folder |
| 5 | **Appointments and calendar** | later sections | Internal calendar, second visits |
| 6 | **Travel** | later sections | Flights, arrivals and departures, travel statuses, clinic-paid travel costs |
| 7 | **Payments and expenses** | priority 5 | Payments, receipts, balances, expenses |
| 8 | **Campaigns and analytics** | §6, §7 | Campaigns, ad spend, cost per lead and acquisition cost, conversion rates |
| 9 | **Dashboard** | §6 | Daily operations panel and business summaries (built once the data from phases 1–8 exists) |
| 10 | **Merge duplicates** | §7 | A full merge across every related record. The merge "registry" starts in phase 1, and each later phase registers its own records. |
| 11 | **Integrations** | priority 7 | Meta lead forms, Google Calendar sync, WhatsApp, an integration health panel |
| 12 | **Exports and backups** | priority 6, 8 | CSV and ZIP exports with original files, automated backups, a **tested** restore procedure |
| 13 | **Deployment** | §1, §2 | Managed hosting (EU region), domain, HTTPS, secrets, production storage, runbook |
| 14 | **Hardening** | all | End-to-end browser tests, a mobile pass, a security review, user guide |

## Start early (outside the code)
- **Meta lead ads and WhatsApp Business API** need a Meta Business account, a verified business, a Meta app and possibly an app review. That process can take weeks, so it should start well before phase 11.
- **Google Calendar** needs a Google Cloud project and an OAuth consent screen.
- **Assets:** logo, clinic photos, the price list and an existing quotation example (needed by phase 4).

## Notes
- Patient health data is "special category" data under GDPR. Hosting, storage and backups should be in the EU, with a data processing agreement from each provider.
