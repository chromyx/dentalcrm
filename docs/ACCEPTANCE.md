# Acceptance checklist (spec §25)

The CRM is not "ready" until every box is ticked. Each tick names the test that proves it (an automated test, or a
manual phone check with the date). Walked through on 2026-12-12 (PLAN_TO_SELL 2.4): ✅ proven by the named test,
🔀 changed by a later decision (the decision is named), ⬜ still open, 👤 needs the clinic.

Test files are `apps/<app>/tests/…`; `e2e/` are the browser tests (computer and phone size,
`docker compose --profile e2e run --rm e2e`).

## Lead management
- [x] Create a lead manually — people/test_people `create_lead_from_facebook_username`
- [x] Import a Meta lead — marketing/test_meta `leads_are_imported_once_with_attribution_and_answers` (against Meta's
  answers in the test; 👤 live import waits for the clinic's META.md steps 1–5)
- [x] Preserve campaign attribution — same test, `leads_without_campaign_are_grouped_by_form`
- [x] Prevent duplicate imports — same test (`…imported_once…`), `known_phone_joins_the_existing_person`
- [x] Convert a lead into a patient without losing history — people/test_people `convert_prefills_name_warns_and_keeps_same_person`
- [x] Merge duplicates without losing relationships — people/test_product_part3 `merge_moves_everything_and_archives_the_duplicate`
- [x] Find records using global search — people/test_contact_tracking `global_search_finds_people_and_campaigns`

## Patient folders
- [x] Create a patient — people/test_people `create_patient_with_photo_and_tags`; e2e Klinika new patient
- [x] Upload a photo from a mobile device — documents/test_documents `iphone_heic_photo_gets_a_jpeg_preview`,
  `batch_upload_screen_and_private_serving` (👤 one real phone upload at the clinic)
- [x] Record the photo date and category — `Document.taken_on` (photo date) and folder; documents/test_documents `move_folder_and_archive` (folder)
- [x] View the preview and download the original — `original_kept_byte_for_byte_with_a_separate_preview`
- [x] Compare before and after photos side by side — documents/test_compare `default_pair_and_choosing_other_photos`
- [x] Upload and download a PDF document — `pdf_accepted_and_fake_files_refused`
- [x] Unauthorized users cannot access private files — core/test_security `private_files_have_no_public_address`,
  documents/test_compare `other_patients_photos_cannot_be_used`

## Quotations
- [x] Create a quotation from the price catalogue — quotations/test_screens `start_from_patient_file`
- [x] Override an individual procedure price — `edit_rows_change_price_remove_and_teeth`
- [x] Apply a discount and calculate totals correctly — quotations/test_logic `percent_discount_rounds_and_visits_still_add_up`, `discount_never_exceeds_subtotal`
- [x] Readable PDF with correct branding and currency — quotations/test_pdf `first_page_follows_the_clinic_model`, `logo_is_embedded_not_linked`
- [x] Save it to the patient folder — `sending_stores_pdf_once_and_it_never_changes`, documents `generated_documents_appear_in_their_folders`
- [x] Revise a quotation while keeping the earlier version and PDF — test_logic `revise_keeps_old_version_untouched`
- [x] Track acceptance without e-signatures — `accept_with_option_and_decline`
- [x] Download and share the PDF from a phone — test_pdf `pdf_needs_login`, `safe_filename` (👤 share from a real phone)
- [x] Long quotations and page breaks, missing optional fields, EN and IT templates — `long_preventiv_breaks_into_pages_without_error`,
  `missing_optional_details_still_render`, `italian_layout_numbers_and_labels`, `english_layout`

## Payments and expenses
- [x] Deposit plus multiple partial payments — finance/test_payments `add_payment_for_a_visit_and_see_paid_and_balance`
- [x] Correct outstanding balance — same test; visits/test_visits `money_counts_the_price_once_and_the_done_half_as_due`
- [x] Refund, then the correct resulting balance — `refund_counts_negative_and_receipt_pdf`
- [x] Original currency and conversion rate are preserved — `lek_payment_keeps_the_rate_of_its_day`
- [x] Changing the current rate leaves historical conversions unchanged — core/test_settings `new_rate_keeps_history`, `rates_cannot_be_edited_or_deleted`
- [x] 🔀 A flight booking creates its linked expense exactly once — decision D3: a booking **is** the expense row (one
  record), so there is nothing to copy twice; finance/test_travel `arrival_flight_on_today_and_fills_the_visit`
- [x] 🔀 Changing or cancelling a booking flags the expense for review — same decision: changing the booking changes the
  expense itself; cancelling sets its status to Cancelled and it leaves the totals (finance/test_expenses `summary_…`)
- [x] Correcting an expense keeps its audit history — audit/test_audit `create_update_delete_are_recorded_with_values`, finance/test_expenses `archive_keeps_the_record`

## Appointments and follow-ups
- [x] Create and reschedule an appointment — visits/test_calendar `adding_appointments_books_the_visit_and_sets_its_dates`,
  visits/test_book `drag_moves_an_appointment_and_the_day_view_has_a_column_per_doctor`
- [x] Cancel an appointment; record a no-show — visits/test_calendar `done_and_no_show_in_one_tap`, people/test_contact_tracking `move_and_cancel`
- [x] Follow-up due dates are correct — people/test_contact_tracking `plan_next_follow_up_in_two_days`, `rule_key_never_duplicates`
- [x] 🔀 Rules: quotation +2 days, no response +7 days… — changed with the clinic on 2026-10-28 (PLAN_2026-10-28):
  no automatic follow-up by default (quotations/test_logic `no_automatic_follow_up_by_default`), the follow-up is
  planned by hand when the contact is logged
- [x] Reminders appear on the dashboard and no patient notification is sent — people/test_contact_tracking
  `today_lists_overdue_due_new_and_cold`; clinic/test_whatsapp `nothing_is_sent_until_it_is_switched_on` (WhatsApp
  reminders only when the Owner switches them on)

## Google Calendar
- [x] A CRM appointment syncs to Google — gcal/test_gcal `sync_adds_changes_and_removes`
- [x] 🔀 A Google-side update reaches the CRM — decision D4: one-way sync (CRM → Google); the CRM is the only place to change appointments
- [x] 🔀 Conflicts are detected and the user chooses the resolution — not needed with one-way sync (D4)
- [x] Retries create no duplicate events — `sync_adds_changes_and_removes` (runs twice, one event)
- [x] Disconnection, expired authorization and reconnection — `problem_is_saved_and_nothing_happens_until_connected`,
  core/test_health `connections_show_backups_and_only_what_is_set_up`

## Exports
- [x] CSV export — core/test_exports `csv_neutralises_formulas_and_never_contains_keys`
- [x] ZIP export of files — `everything_zip_and_data_page`, `patient_zip_has_data_files_and_pdfs`
- [x] Includes originals, every quotation version, documents and receipts — same tests
- [x] Manifest maps files to the correct patient — `patient_zip_has_data_files_and_pdfs`
- [ ] Special characters, large exports, export failures — special characters ✅ (`csv_neutralises_formulas…`);
  ⬜ a very large export (thousands of photos) has not been timed on the live server
- [x] Export downloads are protected — `exports_are_for_administrators_only`

## Reliability and operations
- [x] Daily and monthly backup schedules (apps/backups/tests: test_schedule_is_configured, test_retention_…)
- [x] Restore a backup in a test environment (test_restore_test_really_restores_and_compares; real run on 25.10.2026: 34 tables, 1 file)
- [x] Mobile: navigation, uploads, quotation creation, recording a payment, exports — e2e/test_main_paths at phone
  size (every menu page, Klinika patient + payment + receipt, the six tabs, no sideways scrolling);
  core/test_layout `phone_viewport_and_installable_manifest`. 👤 one pass on the clinic's own phones
- [x] Integration failures, retries, manual recovery — marketing/test_meta `a_meta_problem_is_logged_and_shown`,
  clinic/test_whatsapp `a_failure_is_tried_again_at_most_three_times`, core/test_health (System check + e-mail to the Owner)
- [x] Significant actions are audited — audit/test_audit (all of it)
- [x] Archiving keeps related records and audit history — audit/test_audit `archive_hides_but_keeps_record_and_history`, people/test_people `archive_and_restore_keep_everything`

## Still open
- ⬜ Time a full export on the live server with all photos (Settings → Data → Download everything).
- 👤 With the clinic: one real phone upload, sharing a preventiv PDF from a phone, a pass on their phones, and the
  live Meta import once META.md steps 1–5 are done.
