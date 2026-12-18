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

## Piece 4 — download the files behind a WeTransfer link (decided 2026-12-17, ✅ built 2026-12-18)

**Built 2026-12-18** (`apps/clinic/scans.py`: `transfer`, `fetch_transfer`; task `clinic.fetch_transfer`): WeTransfer's
notice ("genti7000@hotmail.com sent you petra kampmann via WeTransfer", straight or forwarded by hand) is filed when
its sender and the "X sent you" address are both scan addresses; the title is the patient's name (any case); nobody
with it → a new patient file + follow-up. The link is kept, and the worker downloads the transfer (one ZIP, up to
1 GB, in pieces, byte for byte) next to it in X-rays and scans; tried 5 more times when it fails, then the link stays.
Tested with the real 572 MB transfer. Not built: an "Upload the file" button (Documents' own upload does it).


**The owner's answer to question 2** (a forwarded example, 2026-12-17): the lab (Genti) sends scans with **WeTransfer**.
The e-mail comes from `noreply@wetransfer.com` and says "*genti7000@hotmail.com* sent you *petra kampmann*". The
transfer is named after the patient. It holds "1 item, 546 MB" (a 3D scan or CBCT, too big for any attachment) and
"Expires on 28 December" (11 days), with a "Get your files" button and a download link.

**Already built the same day** (`2b1eca6`, `docs/LAB_SCANS_SETUP.md`): scans go to the patient **by name** (the labs
won't write codes), and a WeTransfer link is kept on the patient as a **link** document (`scans.links`). Still
missing: the files themselves. The link dies after about a week, and STL / ZIP files are not kept.

**What is left to build:**
1. **Recognise the WeTransfer e-mail:** From `noreply@wetransfer.com` with DMARC pass, and the "X sent you" address
   inside is one of the lab's scan addresses (Settings → Lab mailbox; Genti's `genti7000@hotmail.com`).
   WeTransfer makes a sender confirm their address with a code, so that address can be trusted like a lab e-mail.
2. **Fetch the files** in the background (worker) while the link is alive: saved to private storage in pieces (never
   all of it in memory), up to 1 GB, checked whole, kept byte for byte next to the link in Documents →
   X-rays and scans. Once only: the same transfer again changes nothing.
3. **Keep 3D files:** STL / PLY / OBJ, DICOM and ZIP allowed in Documents (download only, no preview yet).
4. **When the download fails** (expired, or WeTransfer changed its site): the link stays as today, with an
   **Upload the file** button next to it. Reception downloads it in the browser and uploads it there. Nothing is lost.

**The risk to accept:** WeTransfer closed its public API (its developer site says it no longer supports it). Step 2
uses the address the WeTransfer website itself uses in the browser. That works today, but WeTransfer can change it
without notice, and then step 4 takes over until it is fixed. A steadier choice for later is a **Kartela upload page**
(a private link per clinic or per patient, like the receipt QR page), where the lab drops the file straight into the
patient's file instead of using WeTransfer.

**The owner's answers (2026-12-17):**
- **W1.** `genti7000@hotmail.com` (Genti) **is the lab**: add it as a scan address.
- **W2.** Transfers are **usually about 600 MB**: limit 1 GB per transfer. Each one is also in the backups (Backblaze B2,
  about $6 per TB a month).
- **W3.** **Download from WeTransfer** (steps 1–4); the Kartela upload page stays for later.

Size: steps 1–4 **M** (about two days with tests); the Kartela upload page **M** more.

## What I need from the owner

1. The lab's name and the e-mail address it sends from.
2. ~~**How the lab sends scans today**~~: answered 2026-12-17, a WeTransfer link from Genti (Piece 4, decided).
3. **One real monthly bill** (PDF), to see if it is digital or scanned and how its lines look.
4. Which mailbox: a new Gmail just for the lab (works now), or `lab@` on the clinic's domain (after the .al domain).
5. A new file from the lab: open it fully by itself, or wait for reception's one-press "OK"?

## Size and order

- Lab bill with upload + check screen (no mailbox): **S–M**, can start as soon as a sample bill arrives.
- Mailbox + scans to patient file: **M**.
- Built on `kartela/base` (Part 2 of PLAN_KARTELA), behind a setting, for every clinic.
