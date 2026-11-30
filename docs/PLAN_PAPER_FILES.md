# Plan — old paper patient files into the CRM (agreed with the owner 2026-11-30)

Hundreds of paper files (Eda & Gelda *Kartela e pacientit*, DREAM *Cartella paziente* cover + *Preventivo medico*
page; sometimes a preventiv with prices). Goal: photos go into the CRM first, Claude Code reads them batch by
batch when the owner has tokens to spare, the owner reviews each patient next to its photos and approves.
Progress is always visible. Owner only.

## Already built (branch `claude/patient-files-bulk-upload-19852e`, commits 5c742b1, 27d5f04)
- `import_paper_cards` command: `import_row(row)` makes or finds the patient (phone/email, else exact name), fills
  missing phone/email/address, journey "Completed", note with card date + age, photos into Documents (card →
  Medical history, preventiv → Quotations), paid amount → Payment (method Other); safe to run twice. Phones without
  a country code: Albanian if valid there, else Italian. **The review page's Approve reuses `import_row`.**
- `crop_card_tops` command, reading rules in `PATIENT_FILE.md` → "Old paper cards". Tested on 3 real samples
  (a careful reader got both patients right and put every doubtful letter in Unsure).

## Decisions
- **A page, not a new database:** Settings → **Old paper files**, Owner only (`owner_required`), same CRM, private
  storage, covered by the backups. New models registered with the audit recorder; archive, don't delete.
- **One upload = one patient** for new photos: on the phone, "New patient file" → that patient's 2–3 photos
  (`<input type=file accept="image/*" multiple>`; HEIC works). **The first 495 photos** (`Downloads/patient files`,
  one flat folder, phone timestamps, 2026-11-30) go in once as a bulk upload of loose photos; the reader groups them
  into patients (cover/header page starts a new one, as in the test) and the owner confirms the grouping in review.
- **Reader is swappable (free session first, automatic later):**
  - **Now (free):** an AI in the owner's own session, batch by batch — **Gemini first** (owner's Google AI Plus student
    plan, VS Code; saves Claude tokens; privacy setting checked with `/privacy` before any patient photo), Claude Code
    as backup. No paid API, no API key (the owner keeps the $40 Claude API credit).
  - **Later (optional, needs a paid API, owner decides):** design the `results.json` format and the "mark as read"
    service so an automatic reader (a Celery job calling Claude or the Gemini **paid tier** — never the free tier,
    because these are patient files) only produces the same results shape and needs no other changes.
- **Never stored as fields:** codice fiscale, health answers, treatments. They stay in the photos.
- **Extra kinds (`extra_kinds`):** the reader also outputs `extra_kinds` — a list of kinds of information seen on the
  page that the CRM has no field for (e.g. `"date of birth"`, `"referring dentist"`). Never the values, and never
  health answers or codice fiscale. Shown on the review screen and summarised on the main page so the owner can
  decide what fields to add later.
- **Keep what was read and what was approved, separately** (`fields_read`, `fields_approved`). That gives the
  accuracy per field for free and, later, a checked dataset (photo → correct fields) if a model is ever trained.
- **Training our own model: not now** (decided 2026-11-30). 495 photos of two clinics' forms is too little to
  train a reader that works for other clinics' forms; patient data (Italian patients: GDPR) must not go into a
  model that is sold without consent/anonymising; and a general reader (any form, no training) is what a sold
  CRM needs. Revisit when there are a few thousand approved files, with legal advice, de-identified data, and a
  measured reason (cost or accuracy) that a general reader cannot meet.

## Tokens (estimate, measure on the first batch)
The 3-photo test used ~80k tokens, mostly start-up cost. Reading top crops first and opening a full page only for
preventivi or doubtful items, in batches of 50 patients: roughly **5–10k tokens per patient → 250–500k per batch
of 50.** Batch size can go down (e.g. 20) to fit a usage window.

## Build steps (each: build → tests green → owner tries it → commit)
**Status 2026-11-30:** steps 1–6 built and tested on `develop` (1–3 by Gemini, checked; 4–6 by Claude Code),
waiting for the owner to try them on localhost. Next: step 7 (first real batch of 20), then 8 (privacy, deploy).
Built differently from the first draft: loose photos are sent one by one into one loose file (no 100-files or proxy
limits), a batch holds at most 3 photos per patient (a big loose file comes in slices, `partial`), field
mistakes (a wrong phone) do not block the results upload; the review screen lists them and Approve waits for them.
1. ✅ **Models** (`apps/documents`): `PaperFile` (status: waiting / read / approved / skipped; `fields_read` JSON = what was
   read; `fields_approved` JSON = what the owner approved; `unsure` text; `person` FK set on approval; created/updated) and `PaperFilePhoto` (private file, order,
   kind card / preventiv / other). Audited.
2. ✅ **Upload page** (Settings → Old paper files): counters waiting / read / approved / skipped; "New patient file"
   upload from the phone; **"Loose photos"** bulk upload (many photos, grouped later by the reader); list
   filterable by status; summary **"Things the reader found that the CRM doesn't store yet (count)"** from
   `extra_kinds`. EN + IT strings. A results upload may split loose photos into patient files.
3. ✅ **Batch out:** "Download next batch" (choose 20 / 50) → ZIP with each waiting file's photos resized to
   ~1400 px long side, named `<file id>_<n>.jpg`, plus `files.json` (ids, photo names, order). No names in the ZIP
   besides what is on the photos. The files stay "waiting" until results come back.
4. ✅ **Batch in:** "Upload results" takes `results.json` (one object per file id: the list columns + Unsure + `extra_kinds` + kind per
   photo, same shape as `import_paper_cards`) and passes it to a shared **"mark as read"** service → those files become "read". Unknown ids or bad values are listed,
   nothing half-saved.
5. ✅ **Review screen:** photos (previews, tap to zoom) beside an editable form with the read fields; Unsure items
   highlighted; `extra_kinds` shown; "already in the CRM: <name>" warning via `existing_person`; buttons **Approve** (runs `import_row`
   with the stored photos, status approved, link to the patient), **Skip**, **Back to waiting**. Next/previous.
6. ✅ **How the AI reader (Gemini or Claude Code) reads a batch** (written into `PATIENT_FILE.md`): unzip into a new folder, run
   `crop_card_tops`, read the tops with the reading rules (groups of ~10 patients, careful/high effort),
   open the full page only for preventivi, paid amounts or doubtful items, write `results.json`. The owner uploads it.
7. **First real batch: 20 patients.** Check accuracy (read vs approved, per field) and real tokens per patient;
   write the numbers here.
   **2026-11-30, local test (Claude Code reader, careful, one reader for the whole batch):** all 495 photos loaded as one
   loose file (0 errors). First batch = 60 photos → **58 patients read** (most Eda & Gelda cards are one photo each;
   the 60th stays waiting as the unfinished last patient). **~290k tokens ≈ 5k per patient, ~16 min.** 57 of 58 have
   Unsure items (cursive names, crossed-out phone digits); 6 have a paid amount (5 assumed lek, 1 €); 1 needs a
   Paid on date before Approve; every review page opens. Accuracy per field: after the owner reviews this batch.
8. 🟨 **Docs + privacy:** (PRIVACY.md line ✅ 2026-12-01; deployed ✅ 2026-11-30) `PATIENT_FILE.md` (how to use), `PRIVACY.md` (photos are read by Claude Code in the owner's
   own session), ROADMAP, CLAUDE.md status. Then deploy (merge to develop → main, Coolify).
9. **Read automatically** *(needs a paid API, owner decides)*: a Celery job sends waiting files to Claude or the Gemini
   paid tier (never the free tier) and feeds the response straight into the same "mark as read" service from step 4.

## Tests to add
Owner-only access (Admin/Staff get 403); upload stores private files; batch ZIP contains only waiting files and
their photos; results upload sets "read" and rejects unknown ids without saving anything; Approve creates the
patient once (twice = no duplicate); Skip changes nothing in people/finance.
