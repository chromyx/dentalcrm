# Everything the CRM stores, and where to see and change it

A living map, started 2026-10-25 at the clinic's request. It's revised whenever a step adds data. Rules that apply everywhere:
- **Everything is in the database.** Files (photos, PDFs, receipts) live in private storage (Cloudflare R2 when live), linked from the database.
- **Nothing is deleted.** Records are **archived** and can be restored, and every change is in **History** (who, when, before → after).
- **Money never mixes currencies.** EUR and lek (ALL) are always kept and totalled separately.

Most of it is reached from **one place: the patient file** (Patients → a name).

## People
| What | Main details | See and change it | Since |
|---|---|---|---|
| **Person** (lead or patient) | Name, Facebook/Instagram name, phones, email, date of birth, nationality, document language, address, profile photo, tags | Patient file → header, **Details** tab, **Edit** | A6 |
| **Lead** (each time someone contacts the clinic) | Received, source, campaign / ad set / ad (names, and Meta ids), form, platform, stage, reason lost, became patient | Leads (board or list); patient file → **Lead and campaign** | A6–A7b |
| **Patient profile** | Journey stage, confirmed to come | Patient file → Overview | A6 (journey in B1) |
| **Notes** | Text, pinned, written when | Patient file → notes panel (always visible), **Notes** tab | A6b |
| **Contacts** (calls, WhatsApp, emails) | When, channel, result, summary | Patient file → **Log contact**, timeline | A7b |
| **Follow-ups** | Due date, reason, done, result | Patient file → status strip; **Today** page | A7b |
| **Lead stage history** | From → to, when, note | Patient file → timeline | A7b |
| **Tags** | Free tags, plus automatic visit tags | Patient file → header | A6, A9b |

## Treatments, preventivs, visits
| What | Main details | See and change it | Since |
|---|---|---|---|
| **Price list** | Treatments (EN/IT names, price, standard price, included), categories, packages | Price list | A7 |
| **Text blocks** | Reusable preventiv texts (EN/IT), per-visit descriptions | Price list → Texts | A7 |
| **Preventiv** and its **versions** | Reference, status, language, currency, options A/B/C, discount, payment plan, validity, sent / accepted / declined, the final PDF | Patient file → **Preventivs**; Preventivs page | A8–A9c |
| ↳ Treatment lines | Treatment, teeth, quantity, price, standard price, visit, option, included | Preventiv page | A8 |
| ↳ **Extra costs** | Free text + amount (travel, hotel…), added to the total, never discounted | Preventiv page → Extra costs | 2026-10-25 |
| ↳ Texts | Visit descriptions and other sections | Preventiv page | A9c |
| **Visits** | Visit number, Projected / Booked / Done, dates, discount, notes, from which preventiv | Patient file → **Visits**; Today | A9b |
| ↳ Visit treatments | Treatment, teeth, quantity, price, included | Visit page | A9b |

## Documents and photos
| What | Main details | See and change it | Since |
|---|---|---|---|
| **Documents** (photos, X-rays, scans, PDFs) | Folder (11), the untouched original, a preview, original file name, type, size, fingerprint, photo/document date, visit, note | Patient file → **Documents** → a folder → a file | B4 |
| Generated documents | Preventiv PDFs, visit PDFs and expense receipts are **not copied**: they show in their folders from where they are kept | Same folders | B4 |

## Money
| What | Main details | See and change it | Since |
|---|---|---|---|
| **Expenses (costs)** | Euro value frozen with the rate of its day; group (getting the patient / travel and stay / clinic), category (lead cost, flight, hotel, transfer/taxi, X-ray, other), amount, currency, date, paid by, supplier, status, visit, **receipt**, notes | Patient file → **Money** (totals also in Overview) | C2 (started) |
| **Payments** (deposit, payment, refund) | Amount, currency, **euro value frozen with the rate of its day**, how they paid, date, visit, note; receipt PDF made from it | Patient file → **Money**; **Finances** page | C1 |
| Price and balance | Not stored: the price comes from the visits (or the accepted preventiv); balance = price − payments | Money tab, Finances | C1 |
| Financing | | Patient file → Money + preventiv | C3 (planned) |
| **Ad spend** | Per campaign and day: spend, euro value, views, clicks, Meta's lead count; synced from Meta or entered by hand | **Campaigns** page | E3 |
| Lead cost | Not stored: campaign spend in the lead's month ÷ that campaign's leads that month | Money tab, Campaigns | E3 |
| Meta connection | Encrypted key, page, ad account, lead forms on/off, sync history | Settings → Meta (administrators) | E2 |
| **Clinic totals** | Costs per group for a period, then per patient | **Finances** page | 2026-10-25 |
| Exchange rates | EUR → ALL, with history | Settings | A4 |

## Clinic and system
| What | See and change it | Since |
|---|---|---|
| Clinic settings: name, logo, contacts, PDF colours, defaults | Settings | A4 |
| Users and login attempts | Admin (staff only) | A2 |
| **History of every change** | Patient file → History; Settings → History | A5 |
| Backups and restore tests | Settings → Backups | A10–A10b |

## Coming in later steps
Before/after comparison (B5), treatment plans and clinical notes (B6), custom fields (B3), appointments **inside visits** (D1), booking details **on the travel expense rows** (D3, no separate table), Google Calendar links (D4), Meta lead import and ad spend (E2–E3).

## 💡 To revise as the clinic grows
- **A "Data" page in Settings** showing this map live: how many records of each kind, with links. It would also show what's archived, so nothing is ever lost from view.
- **Exports** (F1–F2): everything above as CSV, plus all files in a ZIP per patient.
