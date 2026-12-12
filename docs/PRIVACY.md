# Privacy and data protection: notes for the clinic (spec §21)

**This is not legal advice.** The CRM is built to make good data protection possible. **Whether the clinic is compliant depends on how it is set up and used**, and must be confirmed by a qualified professional in Albania (and for EU patients). Nothing here claims legal compliance.

## Which rules are likely to apply
- **Albania:** the personal data protection law, recently modernised to align with the EU's GDPR. The supervisory authority is the Information and Data Protection Commissioner (IDP).
- **EU (GDPR):** likely relevant, because the clinic actively offers its services to people in Italy and other EU countries (advertising, preventivs in Italian).
- **Health data** is a "special category" under both, with stricter rules.

## What the CRM stores
| Data | Where | Why |
|---|---|---|
| Name, phone, email, date of birth, nationality, address | Database | Contacting and treating the patient |
| Photos, X-rays, medical-history documents, consent forms | Private file storage | Treatment and records |
| Clinical notes, treatment plans, preventivs | Database (+ PDFs in private storage) | Treatment and quoting |
| Contacts (calls, WhatsApp, emails: summaries only) | Database | Follow-up |
| Lead source and campaign | Database | Knowing which advertising works |
| History of changes | Database (never edited) | Accountability and corrections |

## How the CRM protects it (already built)
- **Login and lockout:** every page needs a login. Repeated wrong passwords lock that location out. Sessions end after 8 hours idle or when the browser closes.
- **HTTPS everywhere:** browsers are told never to use plain HTTP. Secure, HTTP-only cookies. Strict browser security headers: no embedding in other sites, no foreign scripts.
- **Klinika receipt QR (2026-12-09, owner's decision):** the QR printed on a Klinika receipt opens that receipt without a
  login (clinic, doctor, patient name, treatments, totals; no address, ID number or phone). The link is long and random,
  never guessable, not indexed by search engines, and can be switched off per receipt ("QR link works"). Whoever holds
  the paper can see it: mention it in the privacy notice. Photos and x-rays are never on that page.
- **Private files:** never reachable at a public address. The app sends a file only after checking the login, and any direct storage link expires after 5 minutes.
- **Encrypted backups:** kept at a different company from the app, with a key only the clinic holds. Restores are tested weekly.
- **History of every change:** recorded automatically with before and after values (passwords and secrets are never recorded). Records are archived, not deleted.
- **EU locations:** all hosting and storage providers are set to EU regions (see DEPLOY.md).
- **Optional error alerts** (Sentry) strip request contents, cookies, users and variables before anything leaves the server.

## What the clinic needs to do
1. **Data processing agreements (DPAs)** with Hetzner, Cloudflare, Backblaze, and Sentry if used. Each offers a standard one. The server is in Nuremberg (Germany). With a self-managed server, keeping it updated (DEPLOY.md, "Your jobs as the server owner") is part of protecting the data.
2. **Privacy notice for patients:** what is collected, why, how long it is kept, who processes it, and their rights. This includes leads from Meta forms, where the form itself should link to it.
3. **Legal basis and consent:** health data needs an appropriate legal basis (e.g. providing care, or explicit consent). Ask the consultant what applies to consultations, photos used for treatment, and marketing follow-ups.
4. **How long records are kept:** medical records usually have a legal minimum period. Agree the periods, then the CRM can apply them automatically (a later step).
5. **Patients' rights:** access (the CSV/ZIP export in step F helps), correction, and deletion where the law allows; medical-record duties may override deletion. Archive instead of delete until the consultant confirms.
6. **Breaches:** know who to call and the deadlines for notifying the authority and patients (GDPR: 72 hours to the authority).
7. **The shared login:** with one shared account, the history can't show which person made a change. Individual staff logins are recommended once more people use the CRM, and the system is ready for them.
8. **Devices:** lock phones and computers with a PIN, keep them updated, and log out on shared computers.

- **Note to Kartela (2026-12-12, pilot support):** a note written with "Note to Kartela" is kept in the clinic's copy
  and e-mailed to the developer with the user name and the page address (no patient data unless someone types it; the
  form asks them not to write health details). The developer acts as the clinic's processor for this support.

## Integrations (later steps), and what to watch
- **Google Calendar:** appointment details in a calendar are visible to anyone with access to that calendar. The CRM will let you choose which details are sent (e.g. initials only).
- **Meta lead forms and ads:** only the lead's form data is imported. Ad data is aggregated campaign data.
- **WhatsApp:** only official, approved integrations. By default only the date of last contact and short summaries are stored, not message contents.
- **Local AI (Ollama idea):** runs on the clinic's own PC, so data is not sent to an AI company. Still list it in the privacy notice if it is used.
- **Old paper files (Settings → Old paper files, 2026-11-30):** photos of the paper patient files are stored in the
  CRM's private storage like any patient document. To fill in the fields, a batch of resized photos is downloaded and
  read by an AI assistant in the owner's own session (Claude Code; Gemini only after checking its privacy setting with
  `/privacy`, and never a free tier that may train on the data). No API key, no automatic sending: each batch is a
  deliberate step by the owner. The unzipped batch folder (`paper_batches/`, never in git) is deleted after approval.
  Codice fiscale, health answers and treatments are never copied into fields; they stay only in the photos. List
  "AI-assisted reading of paper records" (Anthropic as processor) in the privacy notice and ask the consultant whether
  a DPA with Anthropic is needed. An automatic reader (plan step 9) would need a paid API with a DPA first.
