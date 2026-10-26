# Cleanup review: tick what to remove

**How to use it:** use the CRM for a few days, then go through this list.
- **Tick `[x]`** what you want **removed**.
- **Write a note** after a line to change something instead, e.g. "rename to …", "move to …", "only on computer".
- **Send it back** to Claude, and everything ticked is removed in one go.

Nothing here is removed until you say so. Items marked ⭐ are ones Claude thinks you could do without.

## Everywhere
- [ ] Side menu: Search box
- [ ] Side menu: "+ New lead" button (leads now mostly arrive from Meta)
- [ ] Side menu: Logo tile
- [ ] Side menu, bottom: "Logged in as … (shared login)", Change password, Log out, EN/IT switch
- [ ] Phone bottom bar: Today · Leads · + · Patients · More
- [ ] Phone "+" sheet: "+ New patient", "Find a person to log a contact"
- [ ] Bottom of every page: the developer credit (Bergi Shkembi · phone · email)

## Today
- [ ] Tiles at the top: Today's schedule · Follow-ups due · New leads · Preventivs waiting · Visits, 14 days
- [ ] "Lead board" and "+ New lead" buttons at the top
- [ ] Card: Today's schedule (+ Tomorrow, + "Calendar →")
- [ ] Card: Follow-ups (overdue and due today)
- [ ] Card: New leads to contact (10 oldest + "See all")
- [ ] Card: Preventivs waiting for an answer
- [ ] Card: Visits (next 14 days + "date passed")
- [ ] ⭐ Card: Going cold (open leads with no contact and no follow-up)
- [ ] ⭐ Card: Next 7 days (follow-ups)
- [ ] Each row's WhatsApp / Done / Log contact / No-show buttons

## Leads (list)
- [ ] Search box
- [ ] Filters: status · source · campaign · sort
- [ ] Row: date · source · campaign · phone
- [ ] Row, right: stage label + "arrived … ago"
- [ ] "Board" button (the drag-and-drop board)

## Patients (list)
- [ ] Search · tag filter · sort
- [ ] Row: tags, phone, email

## Patient file: header
- [ ] Profile photo / initials circle
- [ ] Facebook / Instagram name under the real name
- [ ] Labels: Patient / Lead, age, phone
- [ ] Summary line: Next visit · Still to pay · Preventiv
- [ ] Automatic visit tag ("Visit 1 booked 08.11") and your own tags (+ tag)
- [ ] Buttons: Log contact · Call · WhatsApp · Email · + Preventiv · + Visit
- [ ] "Make patient" (only for leads)

## Patient file: strip below the header
- [ ] Journey selector (patients) / Lead stage selector (leads)
- [ ] Follow-ups list with Done / Move
- [ ] "+ Follow-up" and "+ Video call"

## Patient file: notes panel
- [ ] Note box + Save note
- [ ] Pinned notes
- [ ] "N notes in the timeline" link

## Patient file: tabs
- [ ] **Overview:** costs per group · came from · timeline
- [ ] **Preventivs:** list · "+ New preventiv" · deleted preventivs (restore)
- [ ] **Visits:** "+ New visit" · tip text · visit cards (Mark done · Edit · PDF · + Payment)
- [ ] **Money:** Price · Paid · Still to pay · payments · costs (+ Cost, + Flight, + Hotel) · lead cost
- [ ] **Documents:** folder picker · Take photo · Photos or files · optional date/visit/note · 11 folders · Before / after
- [ ] **Details:** personal details · Edit details · Lead and campaign · Full history · Download everything (ZIP) · Archive

## Preventiv page
- [ ] Top: PDF preview · Delete (draft) / PDF · Download · Share · Edit · Copy · Delete (sent)
- [ ] Totals box (sidebar)
- [ ] 1 Treatments: treatment · teeth (🦷 picker) · qty · standard price · price · visit · option · included · remove
- [ ] 1 Treatments: "+ New treatment in the price list" · "Add a package" · Alternative options A/B/C
- [ ] 2 Extra costs
- [ ] 3 Title · subtitle · language · currency · valid for · summary box
- [ ] ⭐ 3 Subtitle (rarely used)
- [ ] 4 Show standard prices and savings · discount · discount value · earlier quote amount · payment plan
- [ ] ⭐ 4 Earlier quote amount (only when a competitor's quote is known)
- [ ] 5 Texts on the PDF (folded)
- [ ] 6 Conditions and internal note (folded)
- [ ] Sidebar after sending: Patient said yes / no · Plan the visits

## Visit page
- [ ] Visit number · status · date · until
- [ ] Treatments (cards, + Add treatment)
- [ ] Currency · discount · notes on the PDF · internal note
- [ ] Appointments: list · Done · No-show · Move / edit · add (date/time, minutes, what)
- [ ] Mark done · Archive

## Payment form
- [ ] Type (deposit / payment / refund) · status (paid / at next visit) · amount · currency · date · how they paid · visit · note
- [ ] Receipt PDF · Archive

## Cost form
- [ ] Category · description · amount · currency · date · status · paid by · supplier · visit
- [ ] Booking details (trip · times · route · reference), only for flights, hotels, transfers
- [ ] Receipt upload · notes

## Finances
- [ ] Period tabs + own dates
- [ ] Cards: Received · Costs · Net · Still to be paid · Preventivs accepted
- [ ] 12-month chart (+ table)
- [ ] By payment method · costs by type · by lead source
- [ ] ⭐ Received by lead source (useful only once Meta campaigns run for a while)
- [ ] Patients who still owe
- [ ] Per patient table · payments in this period · Export to Excel

## Calendar
- [ ] Week view: visit days · appointments · calls / video calls · flights · pickups
- [ ] ← This week → navigation

## Campaigns
- [ ] Cards: spend · leads · cost per lead · became patients · cost per patient · received
- [ ] Per campaign table (views, clicks, Meta counted, return)
- [ ] ⭐ Views / clicks / "Meta counted" small line
- [ ] Spend entered by hand

## Settings
- [ ] Tiles at the top
- [ ] Clinic details · Logo · App icon · Preventiv defaults · Exchange rate · Backups status
- [ ] Price list pages: treatments · packages · text blocks

---

## How to make it more professional (Claude's recommendations)
**Easy, high impact:**
1. **Upload the two logo versions:** wide as the **Logo**, stacked as the **App icon**. Every PDF and the phone icon then look finished.
2. **Fill in all clinic details:** legal name, NIPT, address, phone, email, website. They print on every PDF footer.
3. **Clean, consistent price-list names in Italian and English.** Patients read them on the PDF.
4. **Remove the sample data** before going live (`purge_sample_data`): no "SAMPLE" labels anywhere.

**Medium:**

5. **Individual logins** for each person who uses the CRM, instead of the shared one. The history then shows who did what, which is also better for GDPR.
6. **A custom domain** (`crm.dreamdentalclinic.com`), with its own icon on every phone.
7. **The preventiv email or WhatsApp message text** ready to copy with one tap, in IT and EN, so every patient gets the same polished wording.

**Later:**

8. **Patient-facing touches:** a short "your visit" PDF with flight, hotel and appointment times, and a reminder message the day before arrival.
9. **A short help page** inside the CRM for new staff.
