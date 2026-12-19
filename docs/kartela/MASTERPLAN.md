# Kartela masterplan · 18 December 2026

> **Status 2026-12-19:** reference only. The working queue is `docs/MASTERPLAN.md` (what is open from this file is
> in its one numbered list, §2). Codex has no usage: Claude works alone on `develop` → `main`. ID1 (OP01) and ID2 (OP02) below were made
> only in Codex's local copy and never pushed: they are **not** in the repo.

Working agreement for Bergi, Claude and Codex. This is an English planning record. ID1 and ID2 are implemented locally and await release approval. No production action, purchase, patient processing or website edit follows from this plan. Earlier release records still govern deployed features. Recheck every item against the active release before beginning it.

## How we work

Bergi selects an ID and approves the preview, live actions and any destructive step separately. Claude owns visual design, copy and frontend for the CRM, operator and public site. Codex owns APIs, data isolation, jobs, infrastructure and verification. One writer at a time. Start with the same commit and a written input/output example. Hand over with the changed paths, test results, screenshots, known gaps and rollback steps. Use fictional data. Keep the previous release and a verified restore point before deployment.

| ID | Order and owner | Exit test |
|---|---|---|
| ID1 · OP01 | Claude email states → Codex mail configuration, checks and history | Operator and DREAM can use distinct senders. Wrong credentials leave prior settings intact. Confirm a controlled address, reset its password and test failure after deployment approval. |
| ID2 · OP02 | Codex recovery and operator 2FA → Claude setup and recovery screens | Restore a copy in isolation, verify documents and balances, test lost second factor and audit access. |
| ID3 · INF | Codex measures DREAM → Claude builds operator health cards | 30 days of useful measurements, a capacity forecast and a tested upgrade and rollback. |
| ID4 · PR / SHOP | Codex defines price and permission rules → Claude designs purchase and trial | Repeat the same order through site and in-app Shop. Exactly one entitlement, invoice record and workspace. |
| ID5 · DIG / SCAN | Claude prototypes capture and review → Codex tests imports and lab intake | Fictional records and receipts reconcile, duplicates do not create extra patients or costs. |
| ID6 · WA / ADS | Codex integrations → Claude campaign, messaging and quotation experience | Trace a lead through a visit to revenue. Verify opt-out, channel cost and attribution. |
| ID7 · WEB12 | Claude site and assets → Codex activation, analytics and QA | Preview all three languages, price changes and sign-up. Bergi approves release. |
| ID8 · B | Joint review after A | Promote only measured needs and approved integrations. |

These are planning IDs. Retain the repository’s existing feature and test names. Keep the earlier section 2.5 on hold until Bergi explicitly reopens it. Sections 11.5 and 11.6 stay low priority. Reconcile any unavailable earlier numbered notes with Claude before closing their scope.

## ID1 · Email operator runbook

1. After release open Operator → Clinics → Kartela email. Enter sender, SMTP host, port 465 with TLS or 587 with STARTTLS, username and password. Optionally provide all three IMAP fields for incoming mail on port 993. Saving replaces the whole configuration. Empty IMAP fields disconnect it.
2. On the DREAM row use E-mail for separate SMTP credentials. Confirm clinic identity and HTTPS first. Never copy the operator inbox password to a clinic. Existing deployment mail remains the default until an override is saved.
3. Test saved settings signs in only. A green connection check proves login. Accepted means the outgoing server accepted the message. Only a completed confirmation proves the link was used. Red means repair setup or investigate a failure. The latest 30 events on each page refresh when reopened. Failed checks remain flagged by category until a newer result for the same category supersedes them. No message content goes into this activity list.
4. Production gate — review timeouts, outbound provider restrictions and control-key access, reconcile migration 0033 with parallel clinic-offer work, back up settings, migrate both copies, then verify the sender domain and one authorized mailbox. Test a bad login, a successful confirmation, a reset and a retry. Roll back to the prior application release if necessary.
5. OP03 follow-up — persistent unread alerts and acknowledgement, scheduled checks, separate alert channel when SMTP fails, last successful send and inbox sync, queue age, expiring credentials, bounce and delivery webhooks, failed attachments and duplicate detection. Deduplicate repeated failures and show recovery. Set a history retention period. IMAP login alone does not import messages.

## ID2 · Operator protection, notes and restore

After approved deployment open Clinics → Set up 2FA. Add the manual time-based key to an authenticator and verify the account password and a fresh six-digit code. Store the recovery code offline immediately. Setup remains optional until the first successful verification. Afterwards the operator panel requires the second factor on every new session. Five failed attempts trigger a five-minute wait. An email password reset leaves this second step in place.

Lost phone drill — sign in with the account password, enter the recovery code, register the replacement authenticator and save its new recovery code. The previous recovery code expires at replacement. The replacement session cannot open the panel until verification succeeds. Keep the server encryption key separate from backups. After a real restore invalidate restored sessions, recheck factor enrollment and rotate any restored old recovery codes before reopening access.

Each clinic card has a private, timestamped operator notebook. Entries stay on the platform and are excluded from clinic status payloads. Avoid patient details or passwords. Notes save in place. Progress appears during saves and page transitions. The browser remembers scroll position and expanded sections for clinic form submissions.

Recovery evidence — isolated PostgreSQL 17 restore of historical files, a synthetic document and a €120 payment less a €20 refund. A later €75 payment must stay outside that snapshot. Before production rollout confirm offsite backup availability, key custody and recovery duration on a representative dataset.

## INF · Costs and capacity

DREAM is clinic 1 and stays stable. At clinic 3 budget one month of CPX32 in Nuremberg or Helsinki, subject to availability. Skip CX33. Continue monthly while capacity allows. Before switching to annual Host.al compare tested capacity, restore time and full yearly quote. Measure peak memory and CPU, slow database queries, disk growth, object storage, job lag, email outcomes, failed uploads and restore duration. Start with daily counts per clinic for patients, photos, scans, leads, bookings and active staff. Collect sizes and failures without names or documents. Review weekly and optimize after month one. Rehearse upgrades on a copy.

Use only the DREAM server, backups, IP and domain for current overhead. The screenshot shows €15.26 accrued for 399 hours. At the quoted monthly caps the server, IP and backup total €23.89. Using a provisional €1.08 monthly domain allowance gives €24.97 fixed. Replace with actual invoices. The €8 per clinic is a planning reserve. Reconcile it against shared hosting to avoid counting the same bill twice.

Break-even means recurring income covers recurring costs. With that conservative reserve on every installation, including free DREAM, monthly surplus is paying clinics × (average monthly price in EUR − €8) − €32.97. At 93 ALL/EUR for illustration, founding Klinika at 1,900 ALL contributes €12.43. Three paying Klinika clinics cover this model, or one paying €49 Tourism clinic contributes €41. Recalculate with the actual CPX32 bill at clinic 3. Annual prepayment improves cash flow, while discounts reduce monthly contribution. Shorten payback by converting one tourism clinic early and measuring onboarding time before buying more capacity.

ACC01 — free accountant. Prepare one monthly export with date, order ID, clinic, plan, service period, original currency, amount, rate and source, fees, refund, bank reference, invoice and receipt links, vendor and category. Separate client advertising money from management income. Reconcile totals to bank statements. LEG01 — prepare Terms of Service, Privacy Notice and clinic data-processing terms including retention, exports, subprocessors and breach handling. Confirm registration, invoicing and disclosure duties with the accountant before commercial launch. No filing is authorized.

## PR · Working catalogue

| Plan | Monthly list | First ten founding clinics | Scope |
|---|---:|---:|---|
| Solo, private offer | 1,290 ALL | 990 ALL | One doctor and assistant |
| Klinika | 2,490 ALL | 1,900 ALL | Five doctors, no quotations. Block additional doctors until a seat is purchased. |
| Dental Tourism | €69 | €49 | Unlimited doctors at one location, quotations, leads, campaign tools and WhatsApp automation |

Proposed founding lock is 12 months. Confirm if DREAM consumes one of ten slots. Proposed discounts for 1, 3, 6 and 12 months are 0%, 3%, 5% and two months free. Confirm stacking before publication. Show total due, effective monthly price and renewal. Enforce seats on creation, invitation, reactivation and import. Preserve access to old records.

MOD01 — propose 50% of the actual base subscription for an extra location, prorated to renewal. A changed desktop IP triggers review with a bypass for travel or changed internet. Exclude phones. Charge only for a confirmed location. Offer add-ons in recognizable units such as 1,000 extra patients or scan packages. Set a doctor seat price after testing margins. Include one training session, structured competitor migration and photography in the relevant digitization package. No separate hosting, maintenance or training catalogue. Resolve whether the €19 clinic website is monthly or one-time.

## SHOP · Buying and setup

Explore immediately in a disposable demo. Ask for details for a private 14-day trial, proposed without a card. Verify the owner, reserve the subdomain, provision a separate clinic, offer self-setup or training, and show an upgrade prompt at expiry. Preserve records during payment review.

Website cart and in-app Shop use one catalogue. Choose plan, duration, doctors, locations and extras. Display Albanian in ALL and English or Italian in EUR with a currency selector. Record the Iliria exchange quote, direction, timestamp and customer-facing conversion. Proposed merchant margin with a 93 reference divides an ALL price by 91 to collect EUR or multiplies a EUR price by 95 to collect ALL. Show the exact total before payment. Proposed validity 48 hours. Stop automatic conversion on stale rates.

Begin with bank transfer, showing the approved account for the chosen currency and a unique order reference. Verify beneficiary and bank details before publishing. Require matched funds for paid activation. Then issue one expiring activation link and a backup license code redeemable once against the correct clinic. Handle duplicate callbacks, abandoned carts, refunds, delayed payments and failed setup. Prioritize PayPal Business if eligible, otherwise compare BKT and Fibank virtual POS fees, settlement currencies, recurring billing and refunds. Review banks and signature devices on 21 December at 10 AM Tirana.

An offer marked received means the clinic installation acknowledged it. Track viewed, requested, paid and activated separately. Show a red new-offer popup with the price, currency, expiry and checkout. Dismissal never buys anything. Let the operator schedule and preview limited offers.

## DIG · Paper and digital migration

Basic retains page one only, including its image and validated identity fields. Complete includes the second page and staff verification of allergies and medical notes. No inferred clinical facts. Keep physical photography inside the quote. First 500 Basic records free on annual subscriptions, proposed once per clinic with only the excess billed. Structured exports migrate free. Always reconcile counts, rejected rows and duplicates.

| Patients | Basic ceiling ALL | Complete ceiling ALL |
|---|---:|---:|
| 0 | 0 | 0 |
| 1–99 | 1,490 | 2,490 |
| 100–499 | 3,490 | 5,490 |
| 500–999 | 5,990 | 9,490 |
| 1,000–1,499 | 8,490 | 13,490 |
| 1,500–1,999 | 10,990 | 17,490 |
| 2,000–2,499 | 13,490 | 21,490 |
| 2,500–2,999 | 15,990 | 25,490 |

These are draft ceilings, not verified competitor prices. Interpolate between ceilings to avoid a large bill for one extra patient. Quote 3,000+ progressively. Benchmark 100 synthetic files first. If 220 seconds means 100 pages, 2,000 one-page records take 73m20s to photograph, twice that for two pages. Confirm the batch size. Add sorting, travel, rescans, correction and upload time at an agreed hourly rate, actual Google OCR pages × current unit cost, model input/output and temporary storage. Manual batches consume about half a weekly Claude quota on a $20 subscription. Measure API costs separately before promising margins. Review prices when demand increases.

DIG Android — standalone Kartela Scan prototype. Choose clinic, capture pages, see upload progress, review batch and destination, submit once, resume interruptions and obtain a reconciliation receipt. Prevent cross-clinic reuse. Use a 100-record trial before funding standalone document sales. Check processing agreements before real files.

## SCAN · Documents and labs

Plan for 600 MB per scan. Proposed active package allowances are 15 Solo, 75 Klinika and 200 Tourism, roughly 9, 45 and 120 GB before backup or compression. Show scans remaining and acquisition dates. Verify storage cost before committing to limits.

Match trusted lab mail to a unique patient identifier plus corroborating details. Create a new record only with enough verified identifying data. Route ambiguous names, missing dates, conflicting phone numbers and suspicious links to review. Keep lab intake separate from Kartela support mail. Put the scan in Patient → Documents → Scan, with provenance, access history and a supported preview. Track transfer expiry separately. Preserve dependencies in the package and never auto-run an emailed installer. Test with a synthetic archive and a duplicate message.

Use acquisition date for age. Remind at month four and before month six. Let the doctor review suitability and offer archive or export before removing the large package. Six months is the proposed maximum active storage window. Apply an approved retention policy and holds before any deletion. Keep the scan reference and notify the doctor after removal. Age alone cannot determine clinical validity.

For lab receipts extract vendor, date, reference, currency and amount, flag uncertainties and post confirmed lab costs to Finances once. Distinguish expense from payment. Reconcile duplicate invoices, partial payments, refunds and vendor totals. Moving a linked Google Calendar appointment should update its visit once, preserve history, and surface competing edits, cancellations and time-zone conflicts.

## WA / ADS · Growth

Resolve the WhatsApp Manager access error by verifying the correct business portfolio, eligible WhatsApp Business Account, assigned person and number ownership. Compare direct Meta onboarding with Twilio and keep manual prefilled messages available. Sell automation to base clinics and include the platform feature in Tourism. Pass external usage charges through for both. Offer SMS fallback only with consent and a definitive prior failure. Prevent duplicate messages when delivery is uncertain.

Charge 10% of monthly advertising spend. €3,000 spend gives €300 management revenue. Existing content is included. Quote filming separately. Show spend → qualified lead → appointment → attended visit → accepted treatment → collected revenue. Deduplicate sources and separate platform spend from service fees.

## Priority A · Release checks

| IDs | Deliverable | Proof |
|---|---|---|
| A01–A03 | Recovery, operator 2FA, production email | Timed restore, account recovery drill and controlled mailbox test |
| A04–A06 | Automatic clinic setup, trial, paid activation | Retry once without duplicate clinic, order or license |
| A07–A09 | Permissions, operator health, accounting export | Enforced limits, isolated clinic data and reconciled totals |
| A10–A12 | Competitor migration, Android capture, scan matching | Verified counts, rejected records and safe duplicate handling |
| A13–A15 | Lab finance, calendar changes, WhatsApp | One expense, one visit update and one consented message |
| A16–A18 | Advertising performance, multilingual quotations, Italian receipt QR | Reconcile conversions, preview languages, verify public QR without exposing unrelated records |
| A19–A21 | Patient signatures on laptop/PC, Shop offers, website checkout | Signed document version and timestamp, acknowledged offer and successful purchase rehearsal |

## Priority B · Follow A

B01–B03 signing tablet evaluation, mobile signature UX and accessible alternatives. B04–B06 scan archiving, capacity optimization and standalone document sales. B07–B09 SMS fallback, provider failover and delivery reporting. B10–B12 multi-location review, advanced analytics and automation. B13–B15 payment gateway, renewal recovery and refunds. B16–B18 external integration approvals, business paperwork and EasyPOS partnership inquiry before fiscal integration. B19–B21 extra marketing formats, lower-priority refinements and post-pilot review. Any required approvals remain prerequisites to the affected launch.

## WEB12 · Website strategy and digital presence

Design early with Claude. Publish after purchase and recovery tests. Lead with the outcome for a receptionist, a doctor and a tourism coordinator. Show a real workflow, clear prices, a demo and one trial button. Prepare a Dream Dental reception shoot with consent and fictional screens, product screenshots, logo, cover, short demo, testimonials with permission, Google Business Profile description and links. Confirm business eligibility and public details before editing Google.

Plan removal of the previous personal names, personal email and old NIPT from public copy and metadata, subject to required seller disclosures. After domain purchase create sales@kartela.al, support@kartela.al and billing@kartela.al or equivalents on the final domain. Preview ad landing pages, editable deals, checkout, analytics consent and conversion tracking in SQ, EN and IT.

## ID13 · Final rehearsal

Run a fictional clinic from advertisement to demo, trial, first patient, migration, appointment, quotation, signature, scan, lab bill, receipt QR, payment, renewal, export and restore. Verify tenant boundaries, permissions, failures, retries and audit history. Claude checks each screen. Codex records evidence and the rollback procedure. Bergi decides whether to publish and when to activate external integrations.
