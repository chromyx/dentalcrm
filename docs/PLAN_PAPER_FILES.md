# Plan — old paper patient files into the CRM (agreed with the owner 2026-11-30)

Hundreds of paper files (Eda & Gelda *Kartela e pacientit*, DREAM *Cartella paziente* cover + *Preventivo medico*
page; sometimes a preventiv with prices). Goal: photos go into the CRM first, are read in batches, the owner
reviews each patient next to its photos and approves. Progress is always visible. Owner only.

## Already built (branch `claude/patient-files-bulk-upload-19852e`, commits 5c742b1, 27d5f04)
- `import_paper_cards` command: `import_row(row)` makes or finds the patient (phone/email, else exact name), fills
  missing phone/email/address, journey "Completed", note with card date + age, photos into Documents (card →
  Medical history, preventiv → Quotations), paid amount → Payment (method Other); safe to run twice. Phones without
  a country code: Albanian if valid there, else Italian. **The review page's Approve reuses `import_row`.**
- `crop_card_tops` command, reading rules in `PATIENT_FILE.md` → "Old paper cards". Tested on 3 real samples.

## Decisions
- **A page, not a new database:** Settings → **Old paper files**, Owner only (`owner_required`), same CRM, private
  storage, covered by the backups. New models registered with the audit recorder; archive, don't delete.
- **One upload = one patient:** on the phone, "New patient file" → take or pick that patient's 2–3 photos
  (`<input type=file accept="image/*" multiple>`; HEIC works). No guessing which page belongs to whom.
- **Reader: the CRM itself, through the Claude API**, paid from the owner's existing **$40 API credit**, with a hard
  spend cap. If the credit runs out: the fallback below (Claude Code reads), no new spending.
- **Never stored as fields:** codice fiscale, health answers, treatments. They stay in the photos.

## Cost (estimate, measure on the first batch)
- API, Message Batches (50% off), Claude Opus 5.5, each page resized to ~1400 px long side (~2k tokens per image),
  rules prompt cached: about **$0.03–0.07 per patient → $3–7 per 100 patients → $40 ≈ 600–1,000 patients.**
- Claude Code reading instead (subscription tokens): the 3-photo test used ~80k tokens (mostly start-up cost);
  in batches of 50 patients roughly **5–10k tokens per patient → 500 patients ≈ 3–5 million tokens**, i.e. many
  usage windows. That is why the API is the main reader and Claude Code the fallback.

## Build steps (each: build → tests green → owner tries it → commit)
1. **Models** (`apps/documents`): `PaperFile` (status: waiting / reading / read / approved / skipped / failed;
   `fields` JSON = what was read; `unsure` text; `person` FK set on approval; `input_tokens`, `output_tokens`,
   `cost_usd`; created/updated) and `PaperFilePhoto` (private file, order, kind card/preventiv). Audited.
2. **Upload page** (Settings → Old paper files): counters waiting / read / approved / skipped / failed + spend so
   far vs cap; "New patient file" upload; list filterable by status. EN + IT strings.
3. **Reader job** (Celery, `apps/documents/paper_reader.py`): add `anthropic` to `requirements.in` + lock; key
   `ANTHROPIC_API_KEY` only in `.env` / Coolify variables. "Read next 50" sends one Batches request (one item per
   patient: its photos + the reading rules as a cached system prompt), model `claude-opus-5-5`, effort high,
   structured output schema = the list columns + Unsure + kind per photo (no codice fiscale field at all). A beat
   task picks up finished batches, stores fields/usage/cost, sets read or failed. **Stops before the cap**
   (`PAPER_READ_BUDGET_USD`, default 35) and says so on the page. Handle `refusal` / errored items as failed with
   the reason.
4. **Review screen**: photos (previews, tap to zoom) beside an editable form with the read fields; Unsure items
   highlighted; "already in the CRM: <name>" warning via `existing_person`; buttons **Approve** (runs `import_row`
   with the stored photos, status approved, link to the patient), **Skip**, **Read again**. Next/previous patient.
5. **First real batch: 20 patients.** Check accuracy and real cost per patient; adjust the prompt or image size;
   write the measured numbers here.
6. **Only if the credit runs out — Claude Code fallback:** "Download waiting batch" (ZIP: resized photos +
   `files.json` with ids) and "Upload results" (JSON in the same field shape) → same review screen. Claude Code
   reads the ZIP with the rules in `PATIENT_FILE.md`.
7. **Docs + privacy:** `PATIENT_FILE.md` (how to use), `PRIVACY.md` (photos sent to Anthropic's API for reading
   only), ROADMAP, CLAUDE.md status. Then deploy (merge to develop → main, Coolify) and set the API key there.

## Tests to add
Owner-only access (Admin/Staff get 403); upload stores private files; reader with a mocked client stores fields and
cost and stops at the cap; refusal → failed; Approve creates the patient once (twice = no duplicate); Skip changes
nothing in people/finance.
