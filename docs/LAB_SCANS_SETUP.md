# Lab scans by e-mail: setup for each clinic (2026-12-17)

The lab e-mails a scan; Kartela puts it in the patient's **Dokumentet → X-rays and scans** by itself. The lab writes
only the **patient's name** in the subject (owner, 2026-12-17: the labs will not write order codes).

## What happens to each e-mail
1. Only mail from the lab's address, as checked by the receiving mail server, is used. Anything else is left alone.
2. Kartela reads the patient's name in the subject or the file names (with or without ë/ç, first or last name first).
   - **One patient has that name** → the files go to that patient (on the latest visit), the visit's doctor sees
     "New from the lab" on Klinika once.
   - **Nobody has it** → a **new patient file** with that name, and a follow-up on Today: "check the name and add the
     phone". Only when the subject clearly holds a name (2–3 capitalised words, e.g. `CBCT Arta Hoxha 12.12`).
   - **Two or more patients have it**, or no name → it waits on **Klinika → Lab scans**; type the patient's first and
     last name there and press Link.
3. Kept: PDF, JPG, PNG, byte for byte. **WeTransfer** (2026-12-18): the notice "lab@… sent you petra kampmann via
   WeTransfer" is used when the "sent you" address is one of the lab's; the transfer's title is the patient's name
   (small letters are fine). The link is kept, and within a few minutes the transfer itself (one ZIP, up to 1 GB) is
   downloaded next to it. If WeTransfer refuses, the link stays: open it and upload the file by hand.
   3D files (STL) and ZIP attached to an e-mail are named on the scan but not stored.
4. An order code (`DRM-7K4QX9MB-T`), when a lab does write one, still wins over the name.

## Setup for each clinic (once, ~10 minutes)
1. Make a Gmail only for the lab, e.g. `<clinic>scans@gmail.com`. Turn on 2-step verification, then make an app password
   at https://myaccount.google.com/apppasswords.
2. Give that address to the lab: "send every scan here, with the patient's name and surname in the subject".
3. In Kartela, the clinic's Owner: **Cilësimet → Lab mailbox**:
   - Read the lab mailbox: on
   - IMAP server: `imap.gmail.com`, the Gmail address, the app password (the clinic types it)
   - The lab's addresses: the address(es) the lab sends from; for WeTransfer also `noreply@wetransfer.com`, and the clinic
     address that forwards WeTransfer e-mails by hand (if any)
   - Receiving mail server: `mx.google.com`
   - Prefix of order codes: leave empty (only for a lab that writes codes)
4. Send one test e-mail from the lab with a test patient's name: it is in that patient's Dokumentet within 5 minutes.
