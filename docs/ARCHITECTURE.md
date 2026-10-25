# Architecture and data model (proposal)

This file is the "proposed project structure and database model design" that spec §24 asks for. It is refined as each stage is built.

## Environment
Checked on 2026-10-25 on the development PC: Windows 11, Docker 29, Git 2.55, Python 3.14. PostgreSQL is not installed locally, so it runs in Docker.

**Everything runs in Docker Compose.** There are four containers: `web` (Django), `db` (PostgreSQL 17), `redis`, and `worker` (Celery worker and scheduler). The same images are used in production. This also avoids WeasyPrint's GTK dependencies on Windows.

## Stack (versions get pinned in `requirements.lock`)
| Purpose | Choice |
|---|---|
| Framework | Django 5.2 LTS (supported until April 2028), Python 3.13 in the container |
| DB driver | psycopg 3 |
| UI | Django templates with one plain stylesheet (`static/css/app.css`, no build step) and small inline scripts. HTMX is added when a screen needs partial updates. Visual polish comes later (decision of 2026-10-25: function first). |
| Jobs | Celery and Redis; celery-beat for schedules |
| PDF | WeasyPrint |
| Images | Pillow and pillow-heif (iPhone photos are HEIC; originals stay HEIC and previews become JPEG) |
| Phones | `phonenumbers`, which normalizes to E.164 for duplicate matching |
| Login protection | django-axes (lockout after repeated failures) |
| Files in prod | django-storages with S3-compatible private bucket, signed URLs |
| Secret encryption | `cryptography` (Fernet). OAuth tokens are encrypted with a key that comes from the environment. |
| Tests | pytest-django, factory-boy, Playwright (browser E2E, including phone viewport) |

## Project layout
```
dentalcrm/
  config/              settings (base/dev/prod), urls, celery
  apps/
    core/              base models (timestamps, archiving, sample flag), ClinicSettings, ExchangeRate, Tag, money helpers
    accounts/          custom User (roles can be added later via Groups)
    audit/             AuditLog and the audit service
    people/            Person, Lead, PatientProfile, ContactEvent, custom fields, duplicates, conversion, merge, search
    campaigns/         Campaign, AdSet, Ad, AdSpend
    clinical/          TreatmentPlan, TreatmentItem, ClinicalNote
    documents/         Document, thumbnails, signed downloads, before/after comparison
    quotations/        CatalogueItem, Quotation, QuotationVersion, QuotationLine, PDF
    finance/           LedgerEntry, Expense, balances
    appointments/      Appointment, Google Calendar sync and conflicts
    visits/            Visit, VisitItem (A9b)
    travel/            TravelBooking (attached to a Visit)
    followups/         FollowUpRule, FollowUpTask, rules engine
    integrations/      Connection, SyncRun, ExternalRef, Meta, WhatsApp
    exports/           ExportJob, CSV and ZIP builders
    backups/           BackupRun, RestoreTest
    dashboard/         views only (reads from services)
  templates/  static/  locale/{en,it}/  docs/  tests/e2e/
  docker-compose.yml  Dockerfile  .env.example  requirements.in / requirements.lock
```
Each app has `models.py`, `services.py` (all business rules, run inside transactions), `views.py` (thin), `forms.py`, `tests/`.

## Shared conventions
- **Archiving, not deleting:** important models have `archived_at`. Default queries hide archived rows. Permanent deletion is a separate, guarded admin action.
- **`is_sample`:** a flag on Person and the records hanging off it. `manage.py load_sample_data` and `manage.py purge_sample_data` add and remove sample data. The UI shows a "SAMPLE" badge on these records.
- **Money:** a `Decimal` amount with a `currency` field (EUR or ALL). Fields are named for what they mean, for example `amount_eur` is the frozen converted value. Floats are never used.
- **Audit (built in A5):** automatic. Each model is registered once with `apps.audit.recorder.register(Model)` in its app's `ready()`, and from then on every ORM save and delete writes `AuditLog(at, user, action, content_type, object_id, repr, changes{field: [before, after]})` with no code in views.
  - Password, secret and token fields are redacted, and saves with no real change are skipped. Logins and logouts are recorded too.
  - The account comes from the request; background jobs log as "system". The UI labels the account "shared login".
  - **Rule:** never use `queryset.update()` or `bulk_create()` on audited models, because they bypass the log.
- **Translations:** every string is wrapped for gettext, with EN and IT `.po` files. Each user picks a language; each patient has a preferred language for PDFs.

## Core data model

### People (the key decision)
```
Person            one row per human
  first/last name, dob, phone (E.164) + phone_alt, email, nationality,
  preferred_language, address, notes, tags (M2M Tag), custom_fields (JSONB),
  last_contacted_at, is_sample, archived_at, merged_into (FK self, null)

Lead              N per Person (a returning patient can arrive as a new lead)
  person, received_at, source, campaign/adset/ad (FK, nullable),
  meta_form_id, external_lead_id (unique per provider), stage, lost_reason,
  follow_up_on, converted_at

PatientProfile    0..1 per Person; created on conversion or directly
  person (1:1), patient_number, journey_stage, confirmed_to_come,
  financing_flag, converted_from_lead (FK), status

LeadStageChange / JourneyStageChange   history of stage moves
ContactEvent      person, at, channel, outcome, summary, source (manual / synced)   # built A7b
FollowUp          person, due_on, reason, status, done_at, result, rule_key (unique → idempotent rules)
LeadStageChange   lead, from_stage, to_stage, at, note
Person.last_contacted_at = latest ContactEvent (recalculated on every log or correction)
CustomFieldDefinition  key, label_en/it, type, choices, applies_to (lead/patient), archived_at
```
- **Conversion** adds a PatientProfile to the same Person. Notes, quotations, contacts and attribution are already on the Person, so nothing moves.
- **Duplicates:** before saving, match the normalized phone or the lowercase email against existing Persons. The UI then offers "open existing / create anyway / merge".
- **Merge:** in one transaction, every foreign key pointing at the losing Person (found automatically from Django's model metadata, so modules added later are covered) is re-pointed to the winner. The loser is archived with `merged_into` set, and a full audit entry is written. Nothing is deleted.

### Documents
`Document(person, category[11 fixed], file (original, private), thumbnail, original_filename, mime, size, sha256, taken_on, uploaded_at, treatment_item FK?, quotation_version FK?, booking FK?, ledger_entry FK?, notes)`.
Downloads go through a view that checks login and then streams the file (dev) or redirects to a signed URL valid for about 5 minutes (prod).

### Clinical
`TreatmentPlan(person, title, status)` → `TreatmentItem(plan, procedure text / catalogue FK, planned_on, done_on, status, notes)`; `ClinicalNote(person, plan?, at, text)`. Treatment reports are text or PDFs stored as Documents.

### Quotations
```
CatalogueCategory  name_en, name_it, order
Service (built A7) category, name_en/it, description_en/it, unit (each/arch/treatment),
                   price, standard_price (optional, for "savings"), currency, is_included_by_default,
                   warranty_en/it, active, notes
Package            name, lines → PackageLine(catalogue_item, qty, visit_no, option)
TextBlock          key, title_en/it, body_en/it, kind (included-services/payment/clinical/materials/note),
                   suggest_above_amount (nullable; e.g. 3000), active, order
Quotation          person, reference (DDC1026-MF style, unique), current_version
QuotationVersion   quotation, version_no, status (Draft/Sent/Accepted/Declined/Expired),
                   language, currency, title, subtitle, summary, valid_days, valid_until,
                   discount_type (% / amount), discount_value, previous_quote_amount,
                   show_standard_prices, payment_plan (by_visit / split / custom) + installments JSON,
                   text_blocks (snapshot JSON), pdf (Document FK), accepted_on, accepted_option,
                   acceptance_note, locked_at
QuotationOption    version, label ("Option A – metal-ceramic"), order     # none = single-option quote
QuotationLine      version, option (FK, null = shared by all options), catalogue_item (FK, informational),
                   visit_no (nullable), teeth (int array, FDI 11–48), name/description snapshot,
                   qty, unit_price, standard_price, is_included (price 0, shown "INCLUDED"),
                   price_overridden (bool), line_total, order
```
Totals are calculated **per option**: shared lines plus that option's lines, minus the discount. They are stored on the version when it locks.
See [`PREVENTIV.md`](PREVENTIV.md) for the screens and PDF layout.
- A Draft can be edited. **Generating the PDF or marking it Sent locks the version.** After that, "Revise" copies it into version n+1, and the old version and its PDF are never changed.
- Totals are computed in one service, rounded to 2 decimals, with **one currency per quotation**.

### Finance
```
ExchangeRate       eur_to_all rate, effective_from (history is kept, never edited)
LedgerEntry        person, kind (TREATMENT_CHARGE | PAYMENT | REFUND),
                   is_deposit (PAYMENT only), amount, currency, rate_used, amount_eur,
                   method, date, quotation FK?, treatment FK?, notes,
                   voided_at, voids (FK self)  # corrections = void + new entry
Expense            person, category, description, amount, currency, rate_used, amount_eur,
                   date, paid_by, supplier, booking (1:1 nullable UNIQUE), status
                   (Recorded / Needs review / Cancelled), receipt (Document FK), notes
```
**Balance rule:** `balance_eur = Σ charges − Σ payments + Σ refunds`, counting only entries that are not voided and using their frozen `amount_eur`.
- A deposit is simply a payment with the `is_deposit` flag, so it is counted once.
- Quotation totals and expenses never enter the balance.
- The **final treatment price** is a TREATMENT_CHARGE that is entered deliberately. It is usually created from an accepted quotation with one click, but never automatically.

### Appointments, travel, follow-ups
```
Appointment        person, type, starts_at, ends_at, status (Scheduled/Done/Cancelled/No-show),
                   treatment FK?, visit FK?, notes
CalendarLink       appointment 1:1, google_event_id UNIQUE, etag, remote_updated, last_synced_hash, state
SyncConflict       appointment, crm_snapshot, google_snapshot, resolved_choice, resolved_at
Visit              person, number, status (projected/booked/done), date, end_date, currency, discount, notes,
                   quotation_version (when planned from a preventiv), done_at
VisitItem          visit, service?, name/teeth/quantity/unit_price snapshot, is_included
TravelBooking      visit, kind (flight/hotel/transfer/taxi), reference, supplier, times,
                   est_cost, actual_cost, currency, paid_by, status (Planned/Booked/Changed/Cancelled)
FollowUpRule       trigger key, delay_days, active
FollowUpTask       person, reason, due_on, status, result, completed_at, notes,
                   dedupe_key UNIQUE   # e.g. "quote-sent:<version id>" → idempotent
```
When the clinic pays for a booking, a signal-free service creates or updates the 1:1 Expense. The unique constraint makes a duplicate impossible. A change or cancellation sets the expense to Needs review.

### Integrations, exports, backups
```
IntegrationConnection  provider, status, encrypted_tokens, scopes, settings JSON, last_success_at, last_error
SyncRun                connection, started/finished, status, counts, error
ExternalRef            provider, external_id UNIQUE together, content_type, object_id
AdSpend                campaign, date, amount, currency, source (synced/estimated/manual)
ExportJob              kind (csv/zip), filters, status, progress, file, failures JSON
BackupRun              kind (daily/monthly), status, location, size, checksum, finished_at
RestoreTest            backup, ran_at, result, notes
```
