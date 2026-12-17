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

## Piece 4 — scans that come as a WeTransfer link (2026-12-17, proposal, not built)

**The owner's answer to question 2** (a forwarded example, 2026-12-17): the scanner/lab sends scans with **WeTransfer**.
The e-mail comes from `noreply@wetransfer.com` and says "*genti7000@hotmail.com* sent you *petra kampmann*". The
transfer is named after the patient. It holds "1 item, 546 MB" (a 3D scan or CBCT, too big for any attachment) and
"Expires on 28 December" (11 days), with a "Get your files" button and a download link. Today such an e-mail waits on
Klinika → Lab scans with "no file" (DOREZIMI L2, limitations 1 and 6).

**What Kartela would do** (same rules as L2: filed only by the scan order's code, never by a name):
1. **Recognise it:** the From address is `noreply@wetransfer.com` with DMARC pass (WeTransfer's own domain), and the
   "X sent you" address inside is one of the scan addresses in Settings → Lab mailbox (e.g. the lab's Hotmail).
   WeTransfer checks that address with a code before it lets anyone send, so it can be trusted like a lab e-mail.
2. **Find the patient by the code:** the lab writes the order code (e.g. `DRM-7K4QX9MB-T`) in the transfer's title or
   message, instead of only "petra kampmann". No code, or a name only → waits on Lab scans for a person to link, as
   today.
3. **Fetch the files** in the background (worker): the link opens a download that is saved to private storage in
   pieces, never all of it in memory, up to a limit (e.g. 2 GB). It is checked for being whole and kept byte for byte in
   Documents → X-rays and scans on the order's visit. Once only: the same transfer again changes nothing.
4. **Keep 3D files:** STL / PLY / OBJ, DICOM and ZIP become allowed in Documents (download only, no preview yet; today
   only PDF, JPEG and PNG are kept).
5. **When the download fails** (link expired, WeTransfer changed its site): the e-mail waits on Lab scans with the
   WeTransfer link and an **Upload the file** button. Reception downloads it in the browser and uploads it there,
   and it is filed on the same order. Nothing is ever lost silently.

**The risk to accept:** WeTransfer closed its public API (its developer site says it no longer supports it). Step 3
uses the same address the WeTransfer website uses in the browser. That works today, but WeTransfer can change it
without notice, and then step 5 takes over until it is fixed. A steadier choice for later is a **Kartela upload page**
per scan order (a private link with the code, like the receipt QR page), where the lab drops the file straight into
the patient's file. The lab would use that link instead of WeTransfer.

**Questions for the owner before building:**
- **W1.** Can the lab type the order code in the WeTransfer title or message? If not, should a **name** (the title
  "petra kampmann") be enough to file a scan when exactly one patient has that name and an open scan order? That
  changes the L2 rule "never by a name".
- **W2.** Which address sends: is `genti7000@hotmail.com` the lab/scanner? Add it as a scan address.
- **W3.** Size limit per transfer (2 GB?) and space: each CBCT is ~0.5 GB, also in the backups (Backblaze B2, about
  $6 per TB a month).
- **W4.** Fetch by WeTransfer now (steps 1–5), or go straight to the Kartela upload page?

Size: steps 1–5 **M** (about two days with tests); the Kartela upload page **M** more.

## What I need from the owner

1. The lab's name and the e-mail address it sends from.
2. ~~**How the lab sends scans today**~~: answered 2026-12-17, a WeTransfer link (Piece 4, questions W1–W4).
3. **One real monthly bill** (PDF), to see if it is digital or scanned and how its lines look.
4. Which mailbox: a new Gmail just for the lab (works now), or `lab@` on the clinic's domain (after the .al domain).
5. A new file from the lab: open it fully by itself, or wait for reception's one-press "OK"?

## Size and order

- Lab bill with upload + check screen (no mailbox): **S–M**, can start as soon as a sample bill arrives.
- Mailbox + scans to patient file: **M**.
- Built on `kartela/base` (Part 2 of PLAN_KARTELA), behind a setting, for every clinic.
