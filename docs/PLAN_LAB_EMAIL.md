# Plan — files and bills from the dental lab by e-mail (2026-12-12, not started)

Owner's ask (2026-12-12):
1. When the lab makes a **3D scan or a cephalometry** of a patient, it sends the file; the CRM picks it up from the
   e-mail and **opens a new patient file by itself** (the patient comes to the clinic straight after the lab).
2. Every month the lab sends **one bill** for everything it did; the CRM reads the PDF and adds the lines as
   **clinic costs**.

Today the CRM sends e-mail but **receives none**. Both ideas need the same first piece: a mailbox the CRM reads.

## Piece 1 — a mailbox the CRM reads

- A dedicated address, e.g. `lab@<clinic domain>` (or a Gmail account just for this). Only the lab writes to it.
- A background job (Celery, like the others) looks every 5 minutes with **IMAP** (Python's own `imaplib`, nothing to
  install). Password / app password stored encrypted, like the Meta key. Settings → Lab mailbox (Owner).
- **Only mail from the lab's address(es)** is used; anything else is left alone. Each e-mail is handled once (its
  Message-ID is saved), so the job is safe to run twice.
- Kartela: every clinic gets its own mailbox setting; off by default.

## Piece 2 — scans and cephalometry → patient file

| Question | What we know |
|---|---|
| File types | Intraoral 3D scans: **STL / PLY / OBJ** (10–80 MB). CBCT / 3D X-ray: **DICOM**, often a ZIP of 100 MB–1 GB. Cephalometry (2D): JPG / PNG / PDF, small |
| E-mail size limit | Gmail and most mailboxes stop at **~25 MB**. Big scans usually come as a **link** (WeTransfer, Google Drive, 3Shape / Medit portal), not as an attachment |
| Which patient | The e-mail must say who it is: **name and surname in the subject** (best with the phone or date of birth). The CRM looks for that patient; if none, it **opens a new file** |

What the CRM does with each lab e-mail:
1. Finds the patient by name (+ phone / birth date if given). One clear match → that file. None → **new patient file**
   with that name, marked "from the lab, check the details". Two or more → waits on a short list for a person to pick.
2. Saves every attachment byte for byte in **Documents → X-rays and scans** (private storage, as today).
3. A link instead of a file: saved as a **link** on the patient (Documents already keeps links); downloading from
   WeTransfer/portals automatically is fragile, so not in the first version.
4. Klinika / Today shows "New from the lab: Name Surname, 2 files" so reception sees the patient is on the way.

3D files are **kept and downloadable**; showing them in 3D inside the CRM is a later step (a small free viewer for STL;
DICOM viewing needs a separate tool).

## Piece 3 — the monthly lab bill → clinic costs

1. The bill arrives (by mail, or the doctor uploads the PDF on Finances → Clinic costs → **Upload lab bill**; both work).
2. The CRM reads the PDF:
   - **Digital PDF** (made by the lab's program): its text can be read for free with `pypdf` (already installed).
     The layout of *this* lab is learned once from a sample bill.
   - **Scanned / photographed bill**: needs AI reading (a few cents a bill; the patient names on it go to the AI
     company: a PRIVACY.md line and the owner's yes first).
3. A **check screen** shows each line: date, patient, work (e.g. "Kurorë zirkoni 16"), amount, plus the bill's total.
   Lines whose patient is found are linked to that file. The total of the lines must equal the bill's total.
4. One press **Save as clinic costs**: one cost per line (type "Laboratory"), or one cost for the whole bill — owner
   chooses. The PDF is kept with the cost. **Nothing is saved without a person pressing Save** (money rule).

## What I need from the owner

1. The lab's name and the e-mail address it sends from.
2. **How the lab sends scans today**: attachment or link (which site)? A forwarded example e-mail is the best answer.
3. **One real monthly bill** (PDF), to see if it is digital or scanned and how its lines look.
4. Which mailbox: a new Gmail just for the lab (works now), or `lab@` on the clinic's domain (after the .al domain).
5. A new file from the lab: open it fully by itself, or wait for reception's one-press "OK"?

## Size and order

- Lab bill with upload + check screen (no mailbox): **S–M**, can start as soon as a sample bill arrives.
- Mailbox + scans to patient file: **M**.
- Built on `kartela/base` (Part 2 of PLAN_KARTELA), behind a setting, for every clinic.
