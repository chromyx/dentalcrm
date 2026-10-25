# Preventiv (quotation) — feature design

This covers spec §10, updated on 2026-10-25 after studying five real clinic preventivs (kept locally, **never committed**, because they contain real patient names).
The goal: everything those PDFs do, the CRM does in a few taps, with **totals always calculated by the system**.

## What the clinic's real preventivs contain
| Element | Seen as | How the CRM handles it |
|---|---|---|
| Title + subtitle | "OFFERTA PROMOZIONALE", "…SPECIALE", "…ESCLUSIVA", "DREAM DENTAL COUNTER-OFFER"; subtitle like "Upper arch implant-prosthetic rehabilitation" | Title picked from presets or typed; subtitle free text |
| Header grid | Patient · Date · Reference · Validity (7 days) | Automatic. The default validity (7 days) is a setting. |
| Reference | `DDC1026-MF` = DDC + month/year + patient initials | Generated automatically in the same style. A suffix is added if two coincide (`DDC1026-MF2`). |
| Highlight box | One-paragraph summary of the plan | Free text, optional |
| Treatment table | Treatment · Qty · Unit price ("€ 300,00 each") · Amount | Lines from the price list, or typed new |
| "INCLUDED" lines | "Implant study + 3D scan … INCLUDED", "Immediate loading protocol INCLUDED" | A line can be marked *Included* (price 0, shown as INCLUDED) |
| Visit / payment rows | "First visit – 4 implants + 4 abutments €1,200", or a 50/50 split | A payment plan: either *by visit* (automatic sums of the lines in each visit) or *custom* (% or fixed amounts that must add up to the total) |
| **Options A / B** | Common components, plus Option A metal-ceramic and Option B zirconia, each with its own total | **Options:** shared lines plus alternative groups. Each option shows its own visits and total. Acceptance records which option was chosen. |
| Standard vs promo price | Standard €700 → promo €300 each; "Standard value €8,960 → promo €4,080, saving €4,880" | Each line can show a **standard price** next to the price charged. Savings are calculated automatically. An optional "hero" box shows the standard value and the promo price. |
| Comparison with earlier quote | "Reference quote originally provided €5,045 → saving €2,165" | Optional "previous quote amount" → saving per option |
| Text sections | Included services · Payment 50/50 · Clinical phases · First/Second visit (numbered steps) · Materials and quality · Diagnostics included · Clinical note | A **library of reusable text blocks** (EN and IT) that you edit once in Settings, then tick per preventiv and adjust if needed |
| Bonus checklist | ✓ Flight refund up to €90 · ✓ Hotel 3 nights · ✓ Transfers | "Included services" ticks, printed as ✓ lines |
| "Included services above €3,000" | Hotel and transfers for plans above €3,000 | When a total (or an option) passes the threshold, the CRM **suggests** adding the block, and you decide (spec §14). The threshold is a setting. |
| Look | Mauve/dusty-rose headers, light pink section titles, beige total box, green savings, DejaVu Sans font, A4 | Reproduced as the default template. Colours are a setting, and the logo is added when supplied. |

### Problems in the hand-made versions that the CRM will prevent
- **Totals that don't match the lines.** One example lists lines adding up to €4,200 but shows a final price of €4,000. The CRM always computes totals from the lines. A deliberate difference must be entered as a visible discount.
- **Mixed number styles.** The examples use `€1.500`, `€ 1.200,00` and `€1,500`. The CRM uses one consistent format per language. A setting decides whether cents are shown.
- **Validity in days only.** The CRM also stores the actual expiry date and marks the preventiv **Expired** automatically afterwards.

## Price list (services)
- **Adding or editing a service is a single row:** name (EN and IT), price, optional standard price, unit (each / per arch / per treatment), category. Edit directly in the list and save.
- **In the preventiv builder:**
  - "+ Add service" searches the price list.
  - If the service isn't there, type a new one with its price. A **"Save to price list"** tick adds it for next time.
  - Any line's name, quantity or price can be changed for this preventiv only. The price list stays unchanged.
- Old preventivs keep their own copy of names and prices (a snapshot), so editing the price list never changes them.

### Starting price list (from the clinic, 2026-10-25)
| Service (EN) | Italian (from the clinic's PDFs) | Price | Standard price* |
|---|---|---|---|
| Premium titanium dental implant (incl. abutment) | Impianto dentale premium in titanio + moncone | €300 | €700 |
| Zirconia crown | Corona definitiva in zirconia | €150 | €300 |
| Metal-ceramic crown | Corona definitiva in metallo-ceramica | €90 | — |
| Filling / root-canal filling | Otturazione con devitalizzazione | €40 | €80 |
| Titanium bar / support structure | Barra in titanio / struttura di supporto | €250 | — |
| Prosthetic abutment (when priced separately) | Moncone protesico | €75 | — |
| Implant study + 3D scan + treatment planning | Studio implantare + TAC 3D + pianificazione | Included | — |
| Immediate loading protocol | Protocollo di carico immediato | Included | — |

\*Standard prices are taken from the "standard vs promo" example and appear only when you choose to show savings.
**To confirm:**
- Does the €300 implant price include the abutment? One example shows the abutment as a separate €75 line.
- Is the titanium bar €250 (your list) or €300 (one example)?

## The builder, step by step (phone-friendly)
1. Open the patient → **New preventiv**. Pick a title preset and a language (EN or IT).
2. Add services: search the list, or type a new one. Set the quantity. Mark a line *Included* if it's free. Optionally pick teeth.
3. Optionally assign lines to **Visit 1 / Visit 2 / single visit**, or create **Option A / Option B**.
4. Optionally show standard prices, a previous quote, or a discount (% or amount).
5. **Payment plan:** by visit (automatic), 50/50, or custom.
6. Tick the text blocks (included services, materials and quality, clinical note…) and edit their wording if needed.
7. **Preview → Generate PDF → Share / Download.** The PDF is saved to the patient's Quotations folder.

## Proposed patient flow (under discussion, 2026-10-25, not final)
The clinic's input: *prices vary per patient, so prices are always set on the preventiv. What was done at each visit is entered on the patient's file, with its price, and the needed PDF is generated from it.*
1. **Lead → patient.** The name is pre-filled from the lead. If it looks like a Facebook username (dots, underscores, digits), a warning asks you to type the real first and last name. You can add a profile photo from the camera or the gallery.
2. **Patient file.** Photo, name, contacts, source campaign, editable tags; then Preventivs, then Visits.
3. **Preventiv.** Services from the price list with default prices, every price editable. The total is calculated, and the €3,000 block is suggested. Generate PDF.
4. **+ New visit.** Date, status (Projected / Booked / Done), and the items planned or done with this patient's prices. A projected or booked visit automatically shows a tag on the profile (e.g. "Visit 1 projected 08.11"). A Done visit can produce a visit PDF (treatment report or receipt).

There is a clickable sketch of this flow in the conversation of 2026-10-25. Confirm or change it before building A6 and A8.

## Rules (from the spec)
- **Draft** can be edited freely. **Generating the PDF or marking it Sent locks it.** To change it afterwards you tap **Revise**, which creates `v2`. Version 1 and its PDF stay exactly as they were.
- Statuses: Draft → Sent → Accepted / Declined / Expired. **Accepted** is a manual tap ("patient confirmed"), recording the **chosen option**, with an optional upload of a signed copy.
- One currency per preventiv (EUR by default, ALL possible). No VAT.
- After acceptance: "Create treatment plan" and "Set final treatment price" are each a deliberate tap, never automatic.
- Follow-up rule: preventiv **Sent → reminder after 2 days** (spec §15).

## Built in A8 (2026-10-25)
- **Start:** "+ Preventiv" on any patient or lead file. The reference is made automatically (`DDC1026-MF`), the language follows the patient, and the default texts are ticked.
- **Treatments:**
  - **From the price list:** pick a treatment, then tap teeth in the grid (or type `14-24, 36`); the quantity follows the number of teeth.
  - **Other ways:** add a whole package, or type a treatment that isn't in the list, with an option to save it to the list.
  - **Per line:** change the name, teeth, quantity, price, standard price, visit, option, or mark it "included".
  - A changed price is marked "price changed for this patient", and the price list itself never changes.
- **Options A/B**, discount (% or amount), earlier-quote comparison, standard prices and savings.
- **Payment plan:** per visit, 50/50, or custom amounts. Custom amounts must add up exactly to the total before the preventiv can be sent.
- **Text sections:** add from the library (a section is suggested automatically above its threshold, e.g. €3,000), edit the text for this patient, or write a one-off text.
- **Currency:** EUR or ALL. Lek prices are converted once with the rate of that day and stay fixed after that.
- **Totals** update after every change: per option, per visit, with savings. The calculations are checked against the clinic's own preventivs: Michele, Marta, Marin, Mirko, Francesco.
- **Mark as sent:**
  - locks the version and freezes its totals
  - sets "valid until"
  - plans a follow-up after N days (a setting; created once)
  - moves the lead to "Preventiv sent"
- **Afterwards:** Accepted (which option, date, how they confirmed), Declined, **Revise** (new version; the old one kept exactly as sent), **Copy as a new preventiv**.
- **Expiry:** sent preventivs past their validity become **Expired** automatically, checked every hour.
- **Where preventivs appear:** the Preventivs tab on the patient file, the Preventivs list in the menu, the timeline, and global search (by reference).

## PDF, built in A9 (2026-10-25)
- **Look:** the clinic's own design: logo, mauve title and bars, rose section headers, beige total box, green savings, DejaVu Sans, A4. The colours come from Settings, and cents can be hidden.
- **Language:** the PDF uses the preventiv's language (Italian or English) for every label, date and number (`€ 2.190,00` or `€2,190.00`; lek as `ALL 270.750`).
- **Contents:** patient, date, reference, validity with its end date, summary box, a "standard value → your price" box when savings are shown, the treatment table (with standard and promo columns when needed, teeth under each treatment, INCLUDED lines), and per-option tables with "Treatment common to all options". After that come per-visit amounts, the discount, the final total, savings, the comparison with an earlier quote, the 50/50 or custom payment plan, the text sections, notes, and a footer with clinic details and page numbers.
- **Long preventivs** continue onto more pages: the table header repeats and no row is split.
- **Draft preview:** "Preview PDF" on a draft gives a PDF marked DRAFT/BOZZA that isn't stored.
- **Final PDF:** created at the moment of "Mark as sent", in the same step. If the PDF can't be made, nothing is marked as sent. It is stored privately and **never regenerated**, so later price, text or clinic-name changes never alter it.
- **Afterwards:** **Open**, **Download**, and **Share**. Share opens the phone's share menu (WhatsApp, email…) with the PDF attached; browsers that can't share download it instead.
- **Saved to the patient's folder:** the PDF belongs to its version and is listed under the patient's Preventivs tab. It joins the Quotations folder when the patient folders arrive (B4).
- **Design check:** `python manage.py render_example_pdfs <folder>` writes the Marin, Mirko and a long example as PDFs without saving anything.

## Simplified in A9c (clinic feedback, 2026-10-25)
**Builder: one page, one Save.**
- **Top:** title, subtitle, language, currency, validity, summary.
- **Treatments, one row each:**
  - Pick from the price list, and the name, price and standard price fill in. Change the price only for this patient's discounts.
  - Tap 🦷 for teeth; the quantity follows.
  - Visit and option (A/B/C) are dropdowns; "included" and "remove" are tick boxes.
  - "+ Add treatment" adds a row, and "Add a package" adds its treatments on save.
  - A treatment that isn't in the price list can be typed in a row with its price.
- **Alternative options:** name them A, B, C on the same page. Clearing a name removes that option.
- **Prices on the preventiv:** show standard prices and savings, discount, earlier quote, payment plan.
- **Visit descriptions:** every visit with treatments gets a section automatically, using the library text set for that visit. Its "amount for the planned treatments" is added on the PDF.
- **Summary and conditions,** and an internal note that is never printed.
- **Buttons:** **Save**, **Save and preview PDF**, **Save and mark as sent**. If anything is wrong, the fields are highlighted and **nothing** is saved.

**PDF, like the Marzano example:**
- logo, title, subtitle, "PAZIENTE: name" with a small reference / date / validity line
- reference value → promotional price box, and "RISPARMIO PROMOZIONALE: € 1.890 | 54,3%"
- one table: treatment, qty, standard, promo, total
- the visit sections with "Importo per le prestazioni previste: € 1.050"
- "Riepilogo e condizioni"
- whole euros by default; cents can be switched on in Settings

The calculations are checked by rebuilding the Marzano preventiv exactly: €3,480 → €1,590, saving €1,890 (54.3%), visit 1 €1,050, visit 2 €540.
