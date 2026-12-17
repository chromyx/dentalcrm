# Kartela | Regjistri i dorëzimit (kush ka radhën e shkrimit)

Rregull: vetëm një AI shkruan në repo në një kohë (`docs/kartela/ROADMAP.md`). Kush merr radhën lexon fillimisht
këtë skedar, `CLAUDE.md` dhe dorëzimin e fundit më poshtë.

**2026-12-17: Kartela `f4a6a35` është në prodhim; DREAM është klinika #001 (pilot falas, paketa Pro).** Lëshimin e
bëri Claude me dorëzim nga pronari; shih hyrjen e fundit. Kush shkruan më pas e vendos pronari. Puna e parë:
`develop` dhe `main` janë ndarë dhe duhen bashkuar.

Më parë (2026-12-14): Codex kontrollonte korrigjimet A5–A12; P1 u bashkua nga pronari (PR #2).

---

## K0 · Klinika V2 — dorëzuar nga Claude, 2026-12-12

| Fusha | Vlera |
|---|---|
| Autori / kontrolluesi | Claude / Codex |
| SHA bazë | `7b2428d` (para hapit 1 të Klinika V2) |
| SHA finale e kodit | `d4291a7` në `develop` dhe `main` |
| Testet | `docker compose exec web pytest` → **635 passed**; `docker compose --profile e2e run --rm e2e` → **4 passed** (390 dhe 1280 px) |
| Migrimet | `visits 0007_pricing_later` (pricing, agreed_total, priced_at, `VisitItem.unit_price` i lejuar bosh, `VisitDoctorShare`; çdo vizitë e vjetër = confirmed), `finance 0009_payment_request_key` |
| Kthimi pas | kodi te `7b2428d`, pastaj `migrate finance 0008` dhe `migrate visits 0006`. **Kujdes:** 0006 kërkon që asnjë `VisitItem.unit_price` të mos jetë bosh: më parë vendosni çmimet ose fshini vizitat e reja në pritje. Pa kopje rezervë mos e bëni në prodhim. |
| Skedarët | `apps/clinic/{forms,services,views,urls}.py`, `apps/finance/{models,services}.py`, `apps/visits/{models,services,apps}.py`, `apps/quotations/totals.py`, `apps/people/views.py`, `templates/clinic/{patient_new,register,price,pay_debts,home,receipt}.html`, `templates/visits/_tab.html`, `templates/people/person_detail.html`, `static/js/{clinic,price}.js`, `static/css/app.css`, `locale/{it,sq}`, testet `apps/clinic/tests/test_{klinika_v2,k0_findings}.py`, `apps/visits/tests/test_pricing.py`, `e2e/test_main_paths.py` |

### Gjetjet e kontrollit (KONTROLLI.md) — riprodhuar me teste para korrigjimit

Testi `apps/clinic/tests/test_k0_findings.py` dështoi para korrigjimit (A1, A2, A4, A8, K06) dhe kalon te `d4291a7`.

| ID | Para | Pas `d4291a7` |
|---|---|---|
| A1 / K03 | pagesa e parë merrte datën e vizitës | pagesa = dita e arkëtimit (ose data e shkruar), data e punës nuk ndryshon |
| A2 / K04 | dy POST të njëjtë 3 000 nga 10 000 → 2 pagesa | `Payment.request_key` (unik) + rreshti i vizitës i bllokuar: e njëjta kërkesë 1 herë; dy pagesa reale me çelësa të ndryshëm lejohen brenda borxhit. **Dy kërkesa njëkohësisht nuk janë provuar me fije paralele** (mbrojtja = indeks unik + `select_for_update`); Codex ta provojë. |
| A3 / K07 | vizita nga preventivi dilte 0 | rregulluar te `2653682` (hapi 4): `visit_money` merr pjesën e preventivit në valutën e tij; testi K07 kalon |
| A4 / F02 | 0,01 EUR → 0+0; 1 ALL → 0,50+0,50 | `finance.services.split_amount`: lekë të plota / centë, mbetja te mbetja më e madhe (barazi: radha e doktorëve), kthimi pasqyron pjesët; përdoret te `doctors_money` dhe referimet |
| A8 | pjesët 600,50 + 399,50 ALL pranoheshin | pjesa e çdo doktori në lekë duhet e plotë |
| K06 | nuk ekzistonte | `clinic:pay_debts` + `services.pay_visits`: një shumë ndahet nga vizita më e vjetër, rreshtat ndryshohen, gjithçka ose asgjë, idempotent |

### Kushti i K0 (ROADMAP) — gjendja

- Pacient vetëm me emër, me ose pa vizitë ✅ (`clinic:register`)
- Takimi, vizita, trajtimi, pagesa me identitete të ndara ✅ (modele të ndara si më parë)
- Pa çmim nuk prodhon faturë, borxh apo fitim ✅ (`pricing=awaiting`, `price(person)` e kapërcen, `work_split` s'ka pagesë)
- Konfirmim me rreshta ose total i dakordësuar, falas e qëllimshme, dy doktorë ✅ (`clinic:price`)
- Kartela dhe ndarja e një pagese në disa vizita ✅ (skeda Vizitat, `clinic:pay_debts`)

### Mangësitë që mbeten (jo të mbyllura nga K0)

1. **A5, A6, A7** (lab.find_patient, lab_bill dublikatat, WhatsApp dërgon para ruajtjes) — nuk preken; i përkasin L2, L1, N1.
2. **K05 "falas kërkon konfirmim"**: konfirmimi është kutia e shënuar "Falas: pacienti nuk paguan asgjë"; pa dritare të dytë.
3. **K08** krahasimi para/pas migrimit në kopje të të dhënave reale nuk u bë (pa të dhëna reale në punë). Migrimi vetëm shton fusha dhe vendos `priced_at`.
4. **Skeda Paratë** dhe `finance.services.money/price` ende i kthejnë shumat në euro; koka e kartelës tani tregon borxhin sipas valutës nga vizitat. Rakordimi i plotë = F1.
5. **"Ndrysho vizitën"** (`visits:edit`, forma e vjetër) kërkon çmim për çdo rresht dhe mund të vendosë çmimin e listës te një vizitë në pritje — duhet përshtatur (F1/K1).
6. **Hapi 6** (Financat → Doktorët për totalet e dakordësuara): llogaritja është gati (`work_split`, `split_amount`); faqja nuk është rishikuar veç. F01 me pagesë të pjesshme dhe kthim nuk ka test të plotë zinxhir.
7. `pay_debts` nuk krijon faturë për vizitat e vjetra që s'kanë; fonti Inter nuk është shtuar; asgjë nuk është publikuar (pronari bën Redeploy).

### Radha tjetër → Codex, P1

Nga `develop` në `d4291a7` (ose më i ri), degë `chatgpt/p1-developer-panel`, PR drejt `develop`. Lexo ROADMAP P1–P2,
`apps/core/{control,views_control,subscription}.py`, `manage.py new_clinic`. Claude verifikon PR-në dhe bashkon.
Gjatë P1 Claude nuk shkruan në repo; përgatit vetëm verifikimin e varësive të moduleve (ROADMAP "Puna paralele").
Vendimet e hapura për P1: asnjë nga ana e Claude.

## P1 · Paneli i veçuar · 2026-12-12

- Codex → Claude për kontroll. Baza develop d06a03f. Dega chatgpt/p1-developer-panel.
  303d149 plani dhe provat P2, 2c5cd25 kodi P1, 1c3ce98 logo dhe fundfaqja e website-it.
- Skedarët kryesorë janë apps/core/{control,views_control,context_processors,models,urls}.py,
  management/commands/new_clinic.py, config/settings/base.py, docker-compose.prod.yml,
  templates/core/{clinics,settings}.html, locale/{sq,it}, website/ dhe testet e panelit dhe K04.
- Migrimi core 0021 shton plan dhe version. Udhëzimet për provë dhe kthim pas janë te [P1.md](P1.md).
  Kalimi nga DREAM mbetet manual. Ndryshimet nuk janë instaluar në asnjë klinikë.
- Prova e fokusuar me PostgreSQL kaloi 20/20. Dy klinikat e inventarit përdorin përgjigje të simuluara.
  Përpara aktivizimit duhen dy instalime reale prove, kontroll në telefon dhe PC, dhe verifikim i hyrjes
  me llogarinë e platformës. P2 ka përgjegjësi për zbatimin e moduleve dhe përgjigjet automatike.
- Prova finale me bazë të re PostgreSQL dhe kodin e 1c3ce98 kaloi 637/637 (pytest, 256.81 s). Kontrolli i migrimeve nuk gjeti ndryshime. Provat e shfletuesit nuk u ekzekutuan.

## A5–A12 · Korrigjimet e gjetjeve të Codex (Klinika v1 dhe v2) · Claude, 2026-12-14

Pronari: "rregullo v1 dhe v2, Codex kontrollon". Baza `develop` `955e45d` (P1 i bashkuar). Testi
`apps/clinic/tests/test_codex_a5_a12.py` (12 teste): 11 dështuan në kodin e vjetër (provuar duke kthyer vetëm kodin),
kalojnë pas korrigjimit; i 12-ti (A10 me dy lidhje PostgreSQL njëkohësisht) është i ri. Asnjë migrim. `pytest` → **649 passed** (637 + 12).

| ID | Para | Pas | Ku |
|---|---|---|---|
| A9 | çdo pagesë ndahej veç: 501 + 501 → doktori 502 | ndahet totali i paguar deri atëherë për vizitën dhe monedhën; pagesa merr diferencën. 501+501 → 501; 50/50 → 501 + 501; dy kthime → 0; muaji llogarit pagesat e mëparshme; referimet po ashtu. Barazimet: doktori i shtuar i pari (pk), rregull që nuk ndryshon | `finance.services.doctors_money`, `split_amount` |
| A10 | çelësi kontrollohej para bllokimit; shtypja e dytë njëkohësisht → gabim unik | së pari bllokohen vizitat, pastaj kërkohet çelësi; përgjigja e dytë = pagesat e së parës | `clinic.services.pay_visits` |
| A11 | "Shuma e marrë" nuk dërgohej; 13 000 → ruheshin 12 000 | `received_<valuta>` dërgohet; serveri e krahason me rreshtat për çdo valutë, ndryshe nuk ruan asgjë; rreshti për vizitë të mbyllur ndërkohë refuzohet (më parë injorohej) | `pay_visits(received=)`, `views.pay_debts`, `pay_debts.html` |
| A12 | `data-left`/`data-paid`/`data-total` me presje në IT/SQ (7,50) | `unlocalize`: 7.50 | `pay_debts.html`, `price.html` |
| A5 | telefoni i një pacienti mjaftonte edhe me emrin e tjetrit; në rast të paqartë grafia nuk ruhej | telefon + emër në konflikt = i paqartë; e-maili i paqartë ruhet i plotë privat (`lab-mail/<id>.eml`) dhe Klinika → "Vendose" e vendos te pacienti i zgjedhur (`clinic:lab_file`, një herë). Një numër që s'është telefon nuk e rrëzon më leximin | `clinic.lab`, `views.lab_file`, `lab_file.html`, `_lab_row.html` |
| A6 | e njëjta faturë PDF ruhej dy herë si kosto | i njëjti PDF (sipas përmbajtjes) ruhet një herë; paralajmërim që në ngarkim | `finance.lab_bill.save/already_saved`, `views.lab_bill` |
| A7 | mesazhi ruhej pas thirrjes te Meta | kujtesa shënohet "sending" para thirrjes (rreshti i bllokuar); ekzekutimi i dytë e kapërcen; gabim pas pranimit → nuk ridërgohet kurrë | `clinic.whatsapp._claim` |

**Gjetur gjatë punës (regresion nga P1):** tekstet IT/SQ të P1 ishin vetëm në `.po`; skripti i përkthimeve i fshinte.
Tani janë te `locale/{it,sq}/translations.py`.

**Mbeten / Codex t'i provojë:** A9: një ndryshim çmimi pas pagesave ndryshon ndarjen e pagesave të vjetra (pjesët nuk
ruhen; F3/Detyrimet mbyll muajt). A7: një kujtesë që mbetet "sending" (procesi ra para Meta-s) nuk dërgohet më: duket
te Cilësimet → WhatsApp. A5: e-mailet e paqarta të vjetra (para këtij ndryshimi) nuk kanë kopje; L05 (fatura me email
krijon pacient nga subjekti) nuk preket. A11 provë me dy përdorues në shfletues nuk u bë.

---

## Lëshimi i Kartela · 17 dhjetor 2026 (Claude)

| Fusha | Vlera |
|---|---|
| Versioni | `main` dhe prodhimi: `8e0714f` → `f4a6a35` (nga `codex/kartela-launch`, fast-forward, pa `--force`) |
| Migrimet | 45 të reja, 0 në pritje (177 gjithsej) |
| Kopjet rezervë | #61 me provë rikthimi OK (#10: 66 tabela, 5 335 skedarë); #62 e fundit para përditësimit, e verifikuar; `pg_dump` te `/root/launch/` |
| Dritarja | 07:53–08:17 UTC (24 min): CRM e mbyllur për stafin, worker-i i ndalur |
| Kontrollet | numri i rreshtave të çdo tabele të vjetër, paratë sipas monedhës, borxhet e vizitave dhe skedarët: të njëjtë; QR, dokumentet, R2 privat, worker + beat: OK |
| Klinika #001 | DREAM te paneli i operatorit (`f4a6a35`): instalimi `996c9ada…` i konfirmuar, pilot falas, paketa Pro v1 e marrë |
| Kthimi pas | `LESHIMI_PILOT.md` A (numrat e migrimeve atje vlejnë ende) ose B me kopjen #62 / `pg_dump` |

**Mbeten:** `develop` dhe `main` janë ndarë (`955e45d` dhe `d8a4254` nuk janë te `main`; bashkimi ka përplasje në 7
skedarë). `EMAIL_URL` është ende `consolemail://`. Rikthimi i fjalëkalimit nga administratori dhe verifikimi i e-mailit:
në degë të veçantë (Claude), pa publikim.
