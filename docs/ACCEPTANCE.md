# Acceptance checklist (spec §25)

The CRM is not "ready" until every box is ticked. Each tick names the test that proves it (an automated test, or a manual phone check with the date).

## Lead management
- [ ] Create a lead manually
- [ ] Import a Meta lead (once credentials and permissions are available)
- [ ] Preserve campaign attribution
- [ ] Prevent duplicate imports
- [ ] Convert a lead into a patient without losing history
- [ ] Merge duplicates without losing relationships
- [ ] Find records using global search

## Patient folders
- [ ] Create a patient
- [ ] Upload a photo from a mobile device
- [ ] Record the photo date and category
- [ ] View the preview and download the original
- [ ] Compare before and after photos side by side
- [ ] Upload and download a PDF document
- [ ] Unauthorized users cannot access private files

## Quotations
- [ ] Create a quotation from the price catalogue
- [ ] Override an individual procedure price
- [ ] Apply a discount and calculate totals correctly
- [ ] Readable PDF with correct branding and currency
- [ ] Save it to the patient folder
- [ ] Revise a quotation while keeping the earlier version and PDF
- [ ] Track acceptance without e-signatures
- [ ] Download and share the PDF from a phone
- [ ] Long quotations and page breaks, missing optional fields, EN and IT templates

## Payments and expenses
- [ ] Deposit plus multiple partial payments
- [ ] Correct outstanding balance
- [ ] Refund, then the correct resulting balance
- [ ] Original currency and conversion rate are preserved
- [ ] Changing the current rate leaves historical conversions unchanged
- [ ] A flight booking creates its linked expense exactly once
- [ ] Changing or cancelling a booking flags the expense for review
- [ ] Correcting an expense keeps its audit history

## Appointments and follow-ups
- [ ] Create and reschedule an appointment
- [ ] Cancel an appointment; record a no-show
- [ ] Follow-up due dates are correct
- [ ] Rules: quotation +2 days, no response +7 days, missed appointment same day, after treatment +1 day
- [ ] Reminders appear on the dashboard and no patient notification is sent

## Google Calendar
- [ ] A CRM appointment syncs to Google
- [ ] A Google-side update reaches the CRM
- [ ] Conflicts are detected and the user chooses the resolution
- [ ] Retries create no duplicate events
- [ ] Disconnection, expired authorization and reconnection

## Exports
- [ ] CSV export
- [ ] ZIP export of files
- [ ] Includes originals, every quotation version, documents and receipts
- [ ] Manifest maps files to the correct patient
- [ ] Special characters, large exports, export failures
- [ ] Export downloads are protected

## Reliability and operations
- [x] Daily and monthly backup schedules (apps/backups/tests: test_schedule_is_configured, test_retention_…)
- [x] Restore a backup in a test environment (test_restore_test_really_restores_and_compares; real run on 25.10.2026: 34 tables, 1 file)
- [ ] Mobile: navigation, uploads, quotation creation, recording a payment, exports
- [ ] Integration failures, retries, manual recovery
- [ ] Significant actions are audited
- [ ] Archiving keeps related records and audit history
