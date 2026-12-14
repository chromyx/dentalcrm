# Kartela | Vendimet e pronarit dhe modulet e ardhshme · rekomandime (Claude, 14 dhjetor 2026)

Vetëm rekomandime: **asgjë nga këto nuk u ndërtua.** Ndërtohen pas Q1, një nga një, secili i fikur si parazgjedhje.

## 1. Klinika e ndalur shikon vetëm pacientët ekzistues (vendosur)

Zbatohet në faqe (`PausedMiddleware`) dhe në punët e sfondit (`while_active`, `messaging.run/send_due`). Pas Q1-2/Q1-3
mbeten të hapura edhe: statusi për Kartelën, `/health/`, logo/ikonat, fotoja e pacientit dhe krahasimi para/pas.

Për t'u vendosur nga pronari (sot të mbyllura gjatë pauzës):

| Faqja | Sot | Rekomandimi | Pse |
|---|---|---|---|
| Cilësimet → Të dhënat dhe eksportet (Owner) | E mbyllur | **Hape vetëm për Owner, vetëm shkarkim** | `docs/legal/KUSHTET_E_PERDORIMIT.md` 3.2 premton shkarkimin "edhe kur kopja është e ndalur"; DPA pika 5 (kërkesat e pacientëve). Ose ndrysho kushtet para nënshkrimit të parë. |
| Ndryshimi i fjalëkalimit | I mbyllur | Hape | Siguria: kush dyshon për fjalëkalimin duhet ta ndryshojë edhe në pauzë. |
| Dëftesa me QR për pacientin (`/r/<token>/`) | E mbyllur | Hape | Dokument i lëshuar tashmë, i pacientit; mbyllja duket sikur klinika e mban peng. |
| Kalendari për telefonat e doktorëve (`gcal:feed`) | I mbyllur | Mbaje të mbyllur | Mjet i stafit; në pauzë s'ka takime të reja. |
| PDF e vizitës / preventivit, dëftesa brenda programit | Të mbyllura | Pronari vendos | "Vetëm të shikojë" mund të përfshijë leximin e dokumenteve ekzistuese. |

## 2. Thjeshtësia dhe modulet me zgjedhje (pika kryesore e shitjes)

- Çdo modul i ri hyn te paketat ekzistuese (`apps/core/modules`, P2): **i fikur** si parazgjedhje, një kartë te
  Cilësimet, asnjë menu e re derisa të ndizet. Fikja nuk fshin të dhëna.
- Çdo modul vjen me provat e veta për: modul i fikur = asgjë s'shfaqet dhe asgjë s'punon në sfond; pauza; dy desqe njëherësh.
- Matet me Cilësimet → Përdorimi (4.2): ndizet vetëm kur pilotët e kërkojnë.

## 3. WhatsApp me API-në zyrtare të Meta (shtesë me pagesë)

- Mbi N1 që ekziston (`apps/clinic/messaging.py`, `providers.py`): planifikimi, pëlqimi, oraret, "dërgohet" para
  ofruesit, pauza. Shtohet vetëm ofruesi `whatsapp_cloud` (sot `whatsapp.send_template`).
- Numri i klinikës lidhet me Embedded Signup / Coexistence kur lejohet; ndryshe numër i veçantë biznesi ose butoni
  i sotëm "dërgo me WhatsApp" nga stafi. Faturimi i Meta te llogaria e klinikës (Kartela jashtë rrjedhës së parave).
- Shabllone të miratuara në SQ/IT/EN; butonat "Konfirmo" / "Kërko orë tjetër": takimi **mbetet** derisa stafi ta zgjidhë.
- Webhook-u i Meta (statusi i dorëzimit, përgjigjet, STOP) **duhet të mbetet i hapur gjatë pauzës** (vetëm hyrje,
  asgjë nuk dërgohet): shtohet te `OPEN_WHEN_PAUSED` me çelës/nënshkrim të verifikuar. Sot nuk ekziston.
- `MESSAGES_LIVE=false` derisa pronari të provojë me numrin e autorizuar.

## 4. Inventari: vetëm financa si parazgjedhje, stoku me zgjedhje

- **Parazgjedhje (ekziston):** faturat e furnitorëve → `SupplierInvoice` + kostot (L1/L1b), një herë sipas furnitorit
  dhe numrit, të paguara/të papaguara veç.
- **Stoku (modul):** artikuj, njësi, lëvizje (hyrje nga rreshti i faturës, përdorim, kthim, korrigjim me arsye),
  asnjë zbritje automatike nga trajtimet në v1 (gabime të heshtura). Excel: pamje paraprake + raport i rreshtave të
  refuzuar, i sigurt dy herë (si `apps/people/importer.py`). Paralajmërim për stok të ulët më vonë.

## 5. Adresë e veçantë për faturat hyrëse për çdo klinikë

- Sot: kutia e klinikës me fjalëkalim aplikacioni Gmail (IMAP, `LabMailbox`).
- Rekomandim: `<klinika>@fatura.kartela.al` me një shërbim marrjeje (p.sh. Cloudflare Email Routing ose
  Postmark/Mailgun inbound) që i dërgon postën e papërpunuar në një pikë hyrjeje me çelës për çdo klinikë; brenda
  përdoret **i njëjti** `apps.clinic.lab.file_message(raw)` (verifikimi DKIM/SPF, faturat para skanimeve, një herë
  sipas Message-ID). Pa fjalëkalime Gmail te klientët.
- Gjatë pauzës: pranohet dhe ruhet e papërpunuar, përpunohet pas rinovimit ("mbaj faturat hyrëse"). Kufi madhësie,
  çelës i fortë, asnjë skedar publik. Shfaq "kontrolli i fundit i suksesshëm" dhe ngarkimin me dorë kur bie.

## 6. Rezervimi online (modul me zgjedhje)

- v1 = **kërkesë**, jo rezervim i menjëhershëm: lidhje për çdo klinikë (faqja, Instagram, QR) me emër, telefon, lloj
  vizite, orë e preferuar; "Kërkesa u mor". Stafi e verifikon te Klinika, gjen pacientin ekzistues, e pranon me
  `visits.services.book` (refuzon mbivendosjet, K1b) dhe kontrollon sërish orarin në pranim.
- Mbrojtje: kufizim kërkesash, fushë-kurth (honeypot), asnjë CAPTCHA; kërkesat e dyfishta bashkohen sipas telefonit.
- Mbyllet gjatë pauzës. Më vonë: rezervim i menjëhershëm vetëm për lloje vizitash me kohëzgjatje të parashikueshme.
