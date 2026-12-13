# Kartela | Regjistri i dorëzimit (kush ka radhën e shkrimit)

Rregull: vetëm një AI shkruan në repo në një kohë (`docs/kartela/ROADMAP.md`). Kush merr radhën lexon fillimisht
këtë skedar, `CLAUDE.md` dhe dorëzimin e fundit më poshtë.

**Radha e shkrimit: Codex, për riprovim të korrigjimeve L1 (13 dhjetor 2026, pas "L1 · Korrigjimet e rishikimit të
Codex" në fund).** Pronari: "Claude zotëron zbatimin dhe korrigjimet, Codex rishikon dhe provon." Claude nuk shkruan më
deri sa t'i kthehet radha. Baza b4b8ced në chatgpt/p2-clinic-packages; P2d, P2e, P2f, F1, L1 pa commit (Claude nuk bën
git). Pa publikim, pa prodhim, pa të dhëna reale.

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

## P2a · Kërkesa e paketës · 12 dhjetor 2026

Baza fe61e61. Claude lexoi vetëm control.py, views_control.py dhe P1.md. Codex verifikoi tipin numerik
të ID-së dhe rendin e middleware. Para kalimit të DREAM ndiq P1.md. Asnjë publikim ose bashkim.

- Operatori hap Kartela clinics → Kontrollo paketën. Klinika + Preventiva, çmimi 49 €, pa Leads → kontrollo
  pamjen paraprake → konfirmo. Pro me çmim 0 € mbulon pilotin. Për rikthim zgjidh paketën dhe shiko
  standardin para konfirmimit. Kërkesa e njëjtë nuk rrit versionin dy herë. Afati i pamjes është 15 minuta.
- Propozim për varësitë te apps/core/plans.py. Preventiva dhe Leads punojnë veçmas. Meta dhe Fushatat
  kërkojnë Leads. Zgjedhjet manuale të shfaqura në formular ruhen kur ndërron paketën, deri në rivendosje.
- new_clinic --plan klinika ose --plan pro shkruan planin dhe versionin fillestar në konfigurim.
  Kjo nuk krijon vetë serverin. Ndryshimi i paketës ruan vetëm kërkesën, pa tarifim ose zbatim në klinikë.
- Skedarët e tjerë janë core/{models,views_control,urls,control}.py, templates/core/{clinics,package}.html,
  katalogët sq/it dhe testet. Migrimi core 0022 shton dy fusha. Para kthimit te 0021 ruaj çmimet dhe
  zgjedhjet e moduleve që të mos humbasin. Kthimi nuk ndryshon pagesat klinike.
- Kaluan 24 prova të paketave, panelit, sigurisë dhe krijimit të klinikës dhe 4 prova Chromium
  te e2e/test_kartela.py (390 dhe 1280 px). Raportimi i klinikës u simulua. Pa ndryshime migrimi të pambuluara.
- P2b për Claude pas kalimit të radhës. Zbatimi real, riprovimi pa dublikatë, bllokimi i URL-ve, raporteve,
  integrimeve dhe detyrave në radhë, pezullimi dhe rikthimi i dy instalimeve të izoluara mbeten të hapura.

## P2b · Marrja e paketës në klinikë dhe konfirmimi · 12 dhjetor 2026

Claude → Codex. Baza e92b28f. Vetëm Read/Edit/Write (dhe Glob/Grep për të gjetur skedarët); **asnjë provë nuk u
ekzekutua, asnjë commit**. Codex: `makemigrations --check`, `compilemessages`, `pytest`, pastaj commit.

- **Marrja ≠ zbatimi.** Klinika ruan paketën që merr (`core.ClinicPackage`, një rresht, pk 1), por asnjë modul nuk
  ndizet ose fiket ende. Statusi raporton `package_enforced: false`; paneli shkruan "E marrë nga klinika, ende e
  pazbatuar". Bllokimi i moduleve (menu, URL, raporte, detyra) = hapi tjetër.
- **Klinika:** `POST /kartela/package/` (`core:control_package`, vetëm me çelësin, i hapur edhe kur kopja është e
  pezulluar). `plans.parse` kontrollon planin, varësitë (`effective`), çmimin (si forma e P2a) dhe versionin 1…2³¹−1.
  `plans.receive`: version më i ri → ruhet ("stored"); i njëjti version me të njëjtën përmbajtje → "unchanged"
  (riprovim, pa rresht të ri në histori); version më i vjetër → 409 "older"; i njëjti version me përmbajtje tjetër →
  409 "conflict"; e pavlefshme → 400. Pa paketë të marrë vlen `KARTELA_PLAN`/`KARTELA_CONFIG_VERSION`.
  `Subscription` (afati) dhe historiku i tij nuk preken; paketa ka historikun e vet (`recorder.register`).
- **Operatori:** butoni "Dërgo paketën" / "Dërgo përsëri" te Kartela clinics (`core:clinic_package_sync`,
  `plans.sync`, `control.push_package`). Konfirmimi ruhet (`ManagedClinic.acknowledged_version/_at`) vetëm kur
  përgjigjja përsërit plan, version, module dhe çmim; çmimi si tekst, jo float. Pa përgjigje, refuzim, mospërputhje
  ose kërkesë e ndryshuar ndërkohë → mbetet "Në pritje", asgjë nuk ndryshon. Riprovimi = i njëjti buton.
- **Migrimi:** `core 0023_clinic_package` (tabela e re + 2 fusha). Kthimi: `migrate core 0022` heq paketat e marra
  dhe konfirmimet; afati dhe kërkesat e P2a mbeten.
- **Skedarët:** `apps/core/{models,plans,control,views_control,urls,subscription,apps}.py`,
  `apps/core/migrations/0023_clinic_package.py`, `templates/core/clinics.html`, `locale/{it,sq}/LC_MESSAGES/django.po`
  (6 tekste; `.mo` duhet rikompiluar), testet `apps/core/tests/test_package_sync.py` (8 prova) dhe
  `test_security.py` (`core:control_package` te faqet pa hyrje).
- **Pas kontrollit të Codex (3 pika):** (1) rreshti i parë futet vetëm me `save(force_insert=True)`; nëse një dërgim
  tjetër e futi ndërkohë, `IntegrityError` → riprovë që krahason nën bllokim (`plans._locked_row`), kurrë mbishkrim;
  (2) konfirmimi kërkon çdo fushë (`plans.ACK_KEYS`, edhe çmimin bosh) me tipin e saktë: `True` ≠ versioni 1,
  `{"leads": 1}` ≠ `{"leads": true}`, çmimi vetëm tekst; (3) konfirmimi i përsëritur nuk ruhet përsëri (pa rresht
  të dytë në histori, `acknowledged_at` mbetet). Testet e reja: `test_a_first_delivery_never_overwrites_one_inserted_meanwhile`
  dhe rastet shtesë te `test_the_acknowledgement_must_repeat_every_field` dhe testi i operatorit.
- **Ende e pambuluar:** bllokimi i moduleve; riprovimi automatik (tani vetëm me buton); gara e dërgimit të parë
  provohet duke simuluar leximin bosh, jo me dy fije paralele të vërteta; prova me dy
  instalime reale të veçuara; `e2e/` nuk u prek; fusha `ClinicPackage.monthly_price_eur` ruhet, por klinika nuk e
  shfaq askund.

### P2b · Verifikimi i Codex pas kthimit të radhës

- 33 prova të fokusuara kaluan me PostgreSQL. U përpiluan sq/it dhe kontrolli i migrimeve nuk gjeti ndryshime.
- Kalimi nga core 0022 te 0023 ruajti afatin sintetik 29.02.2028 dhe kohën e fundit të ndryshimit.
- Prova shtesë test_package_concurrency.py përdor dy lidhje reale. Para korrigjimit versioni 3 mbishkroi
  versionin 4. Pas korrigjimit versioni 3 refuzohet dhe versioni 4 ruhet. U verifikua edhe historiku i abonimit.
- Zbatimi i moduleve mbetet hapi i radhës. Pa ndryshim në prodhim. Idetë pas pilotit do të diskutohen sërish.

## P2c · Zbatimi i moduleve (pjesërisht) · 12 dhjetor 2026

Claude → Codex. Baza 5402940. Vetëm Read/Edit/Write (Glob/Grep për të gjetur skedarët); **asnjë provë nuk u
ekzekutua, asnjë commit**. Codex: `compilemessages`, `pytest`, rishikim, commit.

- **Një vend vendos:** `apps/core/modules.py` → `enabled()` nga `plans.held()` + `plans.effective()`. Kopje pa plan
  (pa paketë dhe `KARTELA_PLAN` bosh ose i panjohur) = **kopje e vjetër, çdo modul ndezur si më parë**. Klinika
  (pacientë, vizita, kalendar, financa, doktorë, dokumente, përdorues, backup) është gjithmonë ndezur.
- **Kontroll në server** (`modules.ModuleMiddleware`, në `MIDDLEWARE` pas `PausedMiddleware`, pra pas hyrjes): faqet e
  një moduli të fikur përgjigjen 403 "Nuk është në paketën e klinikës", për çdo rol dhe çdo metodë (GET, POST, PDF,
  eksport). Harta `modules.PAGES`: gjithë `quotations:*` (preventiva, PDF) → preventiva; `people:lead_list/
  lead_board/lead_excel/lead_create/lead_convert/lead_stage` → leads; `marketing:campaigns/spend_*` → campaigns;
  `marketing:meta` → meta.
- **Njerëzit vetëm-lead:** me Leads fikur `people.access.check` jep 403 (çdo faqe e personit) dhe `visible_people`
  i heq nga listat dhe kërkimi për të gjithë. Kërkimi nuk tregon preventiva pa Preventiva dhe fushata pa Leads.
- **Menuja:** `context_processors.navigation` heq Leads, Preventivi, Fushatat sipas paketës (`modules.NAV`) dhe jep
  `modules` te shabllonet. Sot: pllakat dhe seksionet e leads-ave dhe "Preventivat në pritje" fshihen; shiriti poshtë
  në telefon; Cilësimet → Meta; butonat "+ Fluturim / Hotel" te Paratë.
- **Kartela e pacientit:** pa Preventiva 5 skeda (`?tab=preventivs` → Përmbledhje), pa butonin "Preventiv" dhe pa
  faktin "Preventiv"; pa Leads pa zgjedhjen e fazës së lead-it.
- **Udhëtimet:** `ExpenseForm` nuk ofron Fluturim/Hotel/Transfertë pa Travel, as "Lead / reklamë" pa Leads, për
  rreshta të rinj; një rresht i ruajtur e mban kategorinë e vet. Kalendari nuk tregon fluturime/marrje pa Travel.
- **Detyrat:** `marketing.sync_leads`, `sync_spend`, `import_everything` nuk bëjnë asgjë pa Meta;
  `quotations.expire` nuk prek preventivat pa Preventiva. `quotations.purge_deleted` vazhdon (mbaron një fshirje që
  përdoruesi e kërkoi vetë).
- **Historiku:** asgjë nuk fshihet ose ndryshohet; ndezja e modulit i tregon përsëri (provë Pro → Klinika → Pro).
- **Statusi:** `copy_status` shton `"enforcement": "partial"`; `package_enforced` dhe `enforced` mbeten `false` me
  qëllim, sepse zbatimi nuk është i plotë.
- **Skedarët:** `apps/core/{modules (i ri),context_processors,views,control,views_control}.py`,
  `config/settings/base.py`, `apps/people/{access,views,views_work}.py`, `apps/finance/forms.py`,
  `apps/visits/views.py`, `apps/marketing/tasks.py`, `apps/quotations/tasks.py`, `templates/{base,errors/error}.html`,
  `templates/core/settings.html`, `templates/finance/_tab.html`, `templates/people/{today,person_detail}.html`,
  `locale/{it,sq}/LC_MESSAGES/django.po` (2 tekste), testi i ri `apps/core/tests/test_modules.py` (7 prova).
- **Ende e pambuluar (mos e quaj zbatim të plotë):**
  1. **Analytics** nuk ka faqe të vetën: moduli nuk bllokon asgjë sot (Fushatat ndjekin `campaigns`).
  2. **Eksporti i plotë** (Cilësimet → Të dhënat, ZIP) dhe eksporti i pacientit përfshijnë ende preventivat dhe
     leads-at, me qëllim (të dhënat janë të klinikës); seksioni "Leads Excel" në atë faqe çon te një 403.
  3. **Lidhje të mbetura** drejt faqeve të bllokuara (serveri i bllokon, por lidhja shfaqet): skeda Vizitat (plani
     nga preventivi, "Preventiv PDF"), formulari i vizitës, rreshtat e kohës (`_timeline.html`), "Make patient" /
     "Lead and campaign" te Detajet, Coming up, numëruesi i leads-ave në menu (fshihet bashkë me artikullin).
  4. **Ndjekjet** (follow-ups) nuk bllokohen: përdoren edhe nga Klinika (kujtesat 3/6/12 muaj).
  5. **Etiketat automatike** (Flight booked, Hotel booked) dhe `people.refresh_journeys` vazhdojnë pa Travel;
     Financat → shpenzimet e udhëtimit të vjetra numërohen si më parë.
  6. **Rreshti i ruajtur i udhëtimit** që mban kategorinë e vet: logjika ekziston, nuk ka provë.
  7. Tekstet e panelit të operatorit ("E marrë nga klinika, ende e pazbatuar", "Modulet ende nuk janë ndryshuar")
     tani e nënvlerësojnë: zbatimi i pjesshëm vepron menjëherë pas marrjes. Ndryshimi i teksteve u la për vendim.
  8. `international_part` mbetet vetëm për menunë (si më parë); kopjet e vjetra me të fikur nuk bllokohen në server.
  9. `e2e/` nuk u prek; asnjë provë në shfletues.

### Kontrolli P2c · Codex
- Kopja e ndërmjetme kishte 655 prova të kaluara dhe 5 dështime te test_modules.py. Pas korrigjimeve kaluan
  40 prova të fokusuara përfshirë gjithë atë skedar dhe 8 prova Chromium. Përsërit gjithë grupin para publikimit.
- Njoftimi i operatorit u korrigjua. Kërkimi për fushata kërkon edhe modulin e fushatave.
- Vetëm paneli i veçuar me kodin 5402940 është instaluar te operator.2.28.204.105.sslip.io
  (Docker Compose, /opt/kartela-operator). Pa klinika të lidhura. Kontrolli HTTPS, hyrja, kufizimet dhe dalja kaluan.
  Prit provën e hyrjes nga pronari. DREAM mbetet siç ishte. P2c është vetëm lokal.

## P2d · Mbyllja e kontrolleve të aksesit + plani F1 · 12 dhjetor 2026

Claude → Codex. Baza b4b8ced. Vetëm Read/Edit/Write (Glob/Grep për të gjetur skedarët); **asnjë provë nuk u
ekzekutua, asnjë commit**. Codex: `compilemessages`, `pytest`, `docker compose --profile e2e run --rm e2e`, rishikim.

**Vendime të marra (ndryshoni po të mos pajtoheni):**
- **Historiku i lexueshëm:** me Preventiva fikur, një preventiv **i dërguar** (i kyçur, me PDF të ruajtur) hapet
  vetëm si PDF me GET (`modules.HISTORY`, `_history`), si çdo dokument i kartelës. Draftet, ndërtuesi, lista dhe çdo
  ndryshim mbeten të bllokuara.
- **Eksportet:** kopja e plotë e Owner-it (Cilësimet → Të dhënat → ZIP) dhe eksporti i pacientit mbeten të plota në
  çdo paketë (portabilitet). Eksporti i modulit (Leads Excel) bllokohet në server dhe seksioni i tij në faqe fshihet,
  me shënim. Eksporti CSV i Financave është bërthamë.
- **Kujtesat bërthamë** (ndjekjet, kontrollet 3/6/12 muaj, WhatsApp i Klinikës, udhëtimi i pacientit) nuk varen nga paketa.
- **Analytics:** nuk ka faqe të vetën; shifrat e fushatave i përkasin Fushatave. Moduli nuk bllokon asgjë sot (shënuar
  te `modules.py`).

**Ndryshimet:**
- Rrugët: `visits:plan_line` ("+ Vizita tjetër" nga plani i preventivit) → preventiva.
- Lidhjet e fshehura kur moduli është fikur: skeda Vizitat (preventivi i planit dhe i vizitës si tekst, pa "+ Vizita
  tjetër", "PDF e preventivit" vetëm kur ka PDF të ruajtur), formulari i vizitës, rreshtat e kohës, Sot → njoftimi i
  Meta, Të dhënat → Leads Excel (forma dhe skripti).
- Detyrat e udhëtimit: Google Calendar dhe lidhja ICS pa fluturime/marrje kur Travel është fikur (të njëjtat çelësa
  kthehen, pa dyfishim); etiketat automatike "Fluturim/Hotel i rezervuar" dhe ato të preventivit vetëm me modulin.
- Kontrolli i sistemit dhe njoftimi i orës 08:00 nuk raportojnë Meta kur Meta është fikur.
- Detyrat në radhë: çdo detyrë kontrollon paketën kur nis, jo kur u fut në radhë.
- **Skedarët:** `apps/core/{modules,services/system_check}.py`, `apps/gcal/services.py`, `apps/people/auto_tags.py`,
  `templates/core/data.html`, `templates/visits/{_tab,visit_form}.html`, `templates/people/{_timeline,today}.html`,
  `locale/{it,sq}/LC_MESSAGES/django.po` (1 tekst), provat e reja `apps/core/tests/test_modules_p2.py` (6) dhe
  `e2e/test_plans.py` (2 × telefon/kompjuter), plani `docs/kartela/F1.md`.

**Provat e reja:** PDF e dërguar e lexueshme dhe asgjë tjetër; poshtë/lart pa ndryshim në CSV e Financave, paguar,
kostot, rreshtat e udhëtimit, me kalendar dhe etiketa që kthehen pa dyfishim; detyrat në radhë pas uljes nuk bëjnë
asgjë dhe pas rikthimit ekzekutohen një herë; plani lejon, roli kufizon (Owner/Admin/Staff); kujtesat dhe kopja e
plotë në Klinika; plan i panjohur = vetëm bërthama. E2E: Klinika → +Preventiva → Pro dhe kopja pa plan, në 390 dhe
1280 px, pa gabime në konsolë (403 kontrollohet me `page.request`, jo me navigim).
`test_modules_p2.py` importon fixtures nga `test_modules.py` (pa conftest të ri).

**Ende e pambuluar / për vendim:**
1. `visits:create` (forma e vjetër "Vizitë nga preventivi") mbetet e hapur pa Preventiva; zgjedhja e preventivit aty
   nuk fshihet. Klinika (`clinic:register_for`) është rruga kryesore.
2. Sinkronizimi Google me Travel fikur **fshin** fluturimet/marrjet nga kalendari Google i klinikës (pasqyrë; rreshtat
   mbeten në CRM). Nëse pronari do t'i mbajë, duhet vendim.
3. `finance.services.summary` vazhdon të tregojë koston e lead-it nga reklamat në skedën Paratë edhe pa Leads/Fushata
   (historik); fshehja kërkon vendim.
4. `international_part` vazhdon vetëm për menunë (si më parë).
5. Analytics pa sipërfaqe; çmimi i ruajtur te `ClinicPackage.monthly_price_eur` ende nuk shfaqet te klinika.
6. Prova e kontrollit të sistemit me Meta fikur nuk u shkrua (modeli MetaConnection nuk u krijua në prova).
7. Rihapja automatike e detyrave të humbura nuk ekziston: pas rikthimit, Meta merr vetëm ç'ka ende (sinkronizimi i
   zakonshëm); asnjë "catch-up" i veçantë.

## P2e · Dy mangësi të P2d + F1 hapi 1 (vetëm lexim) · 12 dhjetor 2026

Claude → Codex. Pronari dha radhën ndërsa Codex kishte kufi përdorimi. Vetëm Read/Edit/Write (Glob/Grep për të gjetur
skedarët); **asnjë provë nuk u ekzekutua, asnjë commit**. Codex: `pytest` (dhe e2e e P2d), rishikim.

- **P2d mangësia 1 mbyllet:** pa Preventiva, forma e vjetër `visits:create` ("Vizitë nga preventivi", edhe butoni
  "Vizitë" i kartelës) çon te vizita e Klinikës (`clinic:register_for`); `visits:plan` (vizita nga preventivi) →
  preventiva në `modules.PAGES`. Me Preventiva gjithçka si më parë.
- **P2d mangësia 6 mbyllet:** prova që kontrolli i sistemit nuk raporton Meta kur Meta është fikur.
- **F1 hapi 1, vetëm lexim:** `apps/finance/reconcile.py` + `manage.py finance_reconcile`. Për çdo pacient tregon
  pagesat që koka (euro) i numëron por vizitat (sipas monedhës) jo, me shkakun: G1 depozitë pa vizitë, G2 monedhë
  tjetër nga vizita, S12 pagesë para çmimit, S13 pagesë në vizitë falas; dhe arkëtimin sipas monedhës, muajit dhe
  doktorit. Pacientët vetëm me numër, pa emra. Nuk ruan, nuk ndryshon, nuk dërgon asgjë. Vendimet V1–V8 te F1.md
  mbeten të pronarit; hapat 2–6 të F1 nuk janë nisur.
- **Skedarët:** `apps/visits/views.py`, `apps/core/modules.py`, `apps/finance/reconcile.py` (i ri),
  `apps/finance/management/{__init__,commands/__init__,commands/finance_reconcile}.py` (të rinj), provat
  `apps/core/tests/test_modules_p2.py` (+2) dhe `apps/finance/tests/test_reconcile.py` (2, i ri), `docs/kartela/F1.md`.
- **Ende e hapur nga P2d:** 2 (Google fshin fluturimet kur Travel fiket), 3 (kosto e lead-it te Paratë), 4
  (`international_part`), 5 (analytics, çmimi te klinika), 7 (pa catch-up) — të gjitha kërkojnë vendim.
- **Për t'u provuar nga Codex:** `finance_reconcile` në një kopje sintetike me `load_sample_data`; jo në DREAM pa
  miratim të pronarit dhe kurrë në prodhim.

## P2f · Dorëzimi automatik, klinikë e re nga paneli, gjendjet e faturimit · 13 dhjetor 2026 → Codex për rishikim

Claude → Codex (rishikim dhe prova; Claude vazhdon F1). Vetëm Read/Edit/Write (Glob/Grep për gjetje); **asnjë provë
nuk u ekzekutua, asnjë commit.** Vendimet e pronarit (13.12): fluturimet mbeten në Google kur Travel fiket, kosto e
lead-it jo te Paratë, çelësi ndërkombëtar fsheh vetëm menunë, klinika sheh vetëm çmimin e vet, rikthimi i modulit
vazhdon sinkronizimin normal dhe sinjalizon për shqyrtim ç'ka humbur, pa dublikata dhe pa ridërgim mesazhesh.

- **Dorëzim automatik:** `plans.retry_pending` + detyra `core.package_retry` (çdo 5 min, vetëm te platforma;
  në kopjet e klinikave s'bën asgjë). Pret 5, 10, 20 … deri 360 min pas çdo dështimi (`wait_minutes`). Çdo përpjekje
  ruhet (`ManagedClinic.last_sync_at/last_sync_error/sync_attempts`) pa hyrje në histori; suksesi i rivendos.
  Kopja e merr të njëjtin version vetëm një herë (P2b). Paralajmërim i kuq te paneli kur një paketë nuk zbatohet
  pas 60 min (`ManagedClinic.unapplied_warning`, `package_requested_at` vendoset nga `save_request`).
- **Klinikë e re nga paneli:** `core:clinic_new` (`apps/core/clinic_setup.py`): emri, emri i shkurtër, adresa,
  pronari (login, e-mail), kontakti, gjuha, monedha (ALL/EUR/USD), plani, modulet, çmimi, prova (ditë), çelësi
  (bosh = e krijon paneli). Shtypja përsëri me të njëjtin emër të shkurtër hap të njëjtën klinikë (s'krijon dy);
  emër i zënë me adresë tjetër refuzohet; dy shtypje njëkohësisht: `IntegrityError` → rilexim. `core:clinic_steps`:
  çfarë bëri paneli (✓ / në rrugë) dhe hapat me dorë, me çelësin (vetëm operatori, `no-store`).
- **Gjendjet:** `subscription.state()` → trial / paid / due / grace / paused / open. Prova (`Subscription.trial_until`)
  vlen si periudhë e paguar; `status()` i vjetër mbetet i njëjtë për faqet. Thirrja me çelës `paid-until` merr edhe
  `trial_until`; fusha që nuk dërgohet nuk ndryshon. Paneli: "Vendos provën", dërgohet vetë nëse kopja s'përgjigjet.
- **Vetëm çmimi i vet:** Cilësimet → "Paketa juaj Kartela" (Owner/Admin): plani, modulet, çmimi, gjendja.
- **Google:** me Travel fikur, sinkronizimi nuk fshin fluturimet/marrjet ekzistuese dhe nuk shton të reja; lidhja
  ICS i mban; rindezja s'dyfishon (të njëjtat çelësa). Shkëputja e Google fshin vetëm shënimet lokale, si më parë.
- **Kosto e lead-it:** vetëm te Fushatat (`finance.services.summary` pa të; rreshti te Paratë hiqet).
- **Çelësi ndërkombëtar:** vetëm menuja (shiriti anësor dhe ai poshtë); Sot, Paratë, Cilësimet, etiketat dhe
  Detajet ndjekin modulet. Prova e vjetër `test_a_local_only_clinic…` u zëvendësua sipas vendimit.
- **Rikthimi i modulit:** `ClinicPackage.module_changes` ruan kur u fik/ndez çdo modul; një lead Meta që erdhi në
  boshllëk merr një ndjekje "kontrollo para kontaktit" (`meta-missed:<lead>`, një herë); i njëjti lead s'importohet
  dy herë (`external_id`); kujtesat WhatsApp dërgojnë vetëm deri `LATE_DAYS` vonë (siç ishte), pra s'ridërgojnë të vjetrat.
- **Pilot 001:** `manage.py kartela_snapshot` (vetëm lexim, numri i rreshtave për tabelë, pa emra/shuma) dhe
  `--compare before.json`. Prova: Pro €0 me të gjitha modulet → "Same rows in every table."
- **Migrimi:** `core 0024_p2f_delivery_trial_setup` vetëm shton fusha. Kthimi: `migrate core 0023`.
- **Skedarët:** `apps/core/{models,plans,control,views_control,views_settings,modules,subscription,tasks,urls,clinic_setup}.py`,
  `apps/core/management/commands/kartela_snapshot.py`, `apps/core/migrations/0024_…`, `apps/gcal/{services,feed}.py`,
  `apps/finance/services.py`, `apps/people/views.py`, `apps/marketing/services.py`, `config/settings/base.py`,
  `templates/core/{clinics,clinic_new,clinic_steps,settings}.html`, `templates/finance/_tab.html`,
  `templates/people/{today,person_detail,_tag_filter}.html`, `locale/{it,sq}` (~50 tekste), provat
  `apps/core/tests/test_p2f.py` (9, e re), `test_control.py`, `test_product_part3.py`, `marketing/tests/test_meta.py`.
- **Për Codex:** `makemigrations --check`, `compilemessages`, `pytest` i plotë, e2e. **Mbetet e paprovuar:** dy
  instalime reale të veçuara (provat përdorin një bazë; "kopja e dytë" s'përgjigjet); dy fije paralele te
  `clinic_setup.create`; kopje e vjetër P2b që s'njeh `trial_until` (paneli e mban "në rrugë" deri në përditësim).

## F1a · Libri i parave: monedhat, kredia, kursi i ngrirë, mbyllja e ditës · 13 dhjetor 2026 → Codex për rishikim

Claude → Codex (rishikim dhe prova). Vetëm Read/Edit/Write; **asnjë provë nuk u ekzekutua, asnjë commit.**
Vendimet e pronarit të 13.12 janë te `docs/kartela/F1.md` §4a (zëvendësojnë V1–V8), bashkë me vendimin për F2.

- **Shërbimi:** `apps/finance/ledger.py` — `preview` (pamje para postimit), `post` (një pagesë, i njëjti
  `request_key` = një herë, paralajmërim `Duplicate` për të njëjtin pacient/monedhë/shumë brenda 10 min, kurs i
  shkruar për monedhë tjetër, rreshti i vizitës i bllokuar), `credit`/`balances`/`approx_total` (çdo monedhë veç;
  total i përafërt vetëm me kurs të njohur, USD kurrë i hamendësuar), `use_credit` (CreditUse, s'është arkëtim),
  `return_credit` (vetëm Admin/Owner, jo më shumë se e mbetura), `day_totals`/`opening`/`close_day`.
- **Modelet (migrimet `finance 0010_f1_ledger`, `core 0025_display_currency`, vetëm shtojnë):** `Payment.currency`
  pranon USD; `applied_amount/applied_from/applied_rate/refund_of`; `CreditUse`; `DayClose` (një për ditë, s'ndryshon,
  s'fshihet). `Payment.save` refuzon çdo pagesë në/nga një ditë e mbyllur. `paid_on` numëron shumat e ngrira dhe
  kreditin e përdorur; rreshtat e vjetër si më parë. `to_eur` s'hamendëson kurs për USD. Monedha USD te formati.
- **Faqet:** skeda Vizitat tregon kreditin sipas monedhës, totalin e përafërt dhe "Përdor kreditin"; Financat →
  "Mbyll ditën" (`finance:day_close`, Admin/Owner): hapja, cash hyrje/dalje, karta/transferta/tjetër veç, i pritur,
  i numëruar, diferenca me arsye; `finance:use_credit`.
- **Provat:** `apps/finance/tests/test_ledger.py` (9, përfshirë dy lidhje reale paralele te e njëjta vizitë).
- **Për Codex:** `makemigrations --check`, `compilemessages`, `pytest` i plotë (veçanërisht provat e K0, klinika,
  financa: `paid_on` ndryshoi), provoni `finance_reconcile` me pagesa të reja. **F1b nuk është nisur** (lista te
  F1.md §9): korrigjimet vetëm nga support, kthimet e jashtëzakonshme, ulja e çmimit, formularët e pagesës me
  pamjen paraprake te Klinika/Paratë, koka e kartelës sipas monedhës, daljet cash nga shpenzimet.

## Rishikimi i Codex për P2f/F1a: korrigjimet + F1b · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex. E njëjta kopje `KartelaCRM/dentalcrm` (HEAD b4b8ced, P2d–F1a pa commit, `ledger.py` i verifikuar para
punës). **Asnjë veprim git, asnjë prodhim, asnjë sekret, vetëm të dhëna sintetike.** Provat u ekzekutuan në stivën e
veçuar `kartelap2c` (`docker compose -p kartelap2c -f docker-compose.yml -f ../p1.yml run --rm web pytest`).

**Pesë dështimet e suitës:** `control.copy_status` importonte `state` dhe më pas e mbishkruante me
`state, state_date = status(today)`; tani `state as billing_state`. Të dyja kuptimet mbeten: `billing` (banderola:
due/overdue/paused) dhe `billing_state` (trial/paid/due/grace/paused/open). `fetch` kthen sërish `applied` (prova e
inventarit kalon). Suita e plotë pas vetëm këtij ndryshimi: 688 kaluan.

**Gjetjet financiare (secila me provë në `apps/finance/tests/test_f1b.py`):**
1. **Mbyllja dhe pagesa njëkohësisht:** çdo shkrim i `Payment` (`Payment.save`, brenda transaksionit) dhe
   `close_day` marrin kyçin `pg_advisory_xact_lock(DAY_LOCK, dita)` (`finance.models.lock_days`). Mbyllja pret
   pagesën që po ruhet dhe e numëron; pagesa që vjen gjatë numërimit pret dhe refuzohet ("dita është mbyllur").
   Kontrolli i `DayClose` bëhet pas kyçit. Dy prova me lidhje reale.
2. **E njëjta shtypje dy herë njëkohësisht:** `post` bllokon rreshtin e pacientit (`_lock_person`) dhe vetëm pastaj
   kontrollon `request_key` dhe dublikatat: të dy marrin të njëjtën pagesë, jo `Duplicate`.
3. **Dy depozita €50 njëkohësisht:** i njëjti kyç i pacientit: e dyta merr paralajmërimin. `use_credit`,
   `return_credit`, `settle_expected`, `correct`, `refund_service` marrin të njëjtin kyç (rendi: pacient → vizitë →
   pagesa → dita), pra krediti nuk përdoret dhe kthehet njëkohësisht.
   Provat e konkurrencës presin te një barrierë **para** hyrjes; u verifikua që pa kyçet të katërta dështojnë.
4. **Krediti €50 i përdorur plotësisht nuk del më te `reconcile`:** shuma e raportuar = pagesa − krediti i përdorur −
   krediti i kthyer; korrigjimet dhe origjinalet e tyre, si dhe kthimet e kredisë, anashkalohen.
5. **Mbipagesa e vjetër €120 për €100:** `ledger.legacy_extra(visit)` ia cakton pjesën mbi totalin pagesave të vjetra
   (më e reja e para) pa i ndryshuar ato; `used_from`/`credit_left` e përdorin, pra `use_credit` e përdor €20 një herë.
   `credit()` nuk ka më llogaritje të dytë.
**`review_f1a.py` i Codex (lexuar, i pandryshuar; ekzekutuar nga stdin):** 6/7 kalojnë. `test_parallel_payments[False]`
jep `BrokenBarrierError`: barriera e tij është brenda `preview`, pra brenda seksionit tani të serializuar (desk 2 pret
kyçin, desk 1 pret desk 2 te barriera). Kjo është sjellja e synuar; e njëjta gjetje provohet me barrierë para hyrjes
(`test_two_desks_with_the_same_amount_get_the_warning`). Shënim: kopja `dentalcrm/review_f1a.py` është 0 bajt.

**F1b (F1.md §9):**
- **Korrigjimet vetëm nga support:** `ledger.correct(original, reason, by, amount=None)` → rresht `REVERSAL` i lidhur
  (`Payment.corrects`, `Payment.reason` me miratuesin; euro e ngrirë e origjinalit), opsionalisht zëvendësim i
  postuar normalisht me `corrects`. Data sot; origjinali kurrë s'ndryshon; refuzohet dy herë, pa arsye/miratues, ose
  kur krediti i tij është përdorur/kthyer. Arka: korrigjimi i një dite tjetër shkon te kolona **Korrigjime** (pa lëvizje
  cash; S6: −45 000); anulimi i së njëjtës ditë heq cash-in.
- **Kthim pas shërbimit:** `ledger.refund_service(original, amount, reason, by)`: vetëm pagesë e lidhur me vizitë
  me rreshta, tavan = pjesa e saj te vizita − kthimet e mëparshme të shërbimit, dhe `visit.discount` rritet me të
  njëjtën vlerë (ulja e miratuar): S5 €500 → kthim €100 → total 400, paguar 400, borxh 0.
- **Komanda e support-it:** `manage.py finance_support show|correct|refund <id>` (vetëm numra dhe shuma, pa emra);
  pa `--yes` nuk ruan asgjë. Asnjë faqe e klinikës s'ka korrigjime.
- **Klinika s'ndryshon pagesat:** `payment_edit`/`payment_archive` për pagesë të postuar → 403 (edhe kërkesë e
  falsifikuar); faqja tregon detajet dhe "pyesni support-in me numrin R…". Vetëm "në vizitën tjetër" (s'janë para)
  ndryshohet/arkivohet (`ExpectedPaymentForm`).
- **Faqja e pagesës (Paratë → + Pagesë):** `TakePaymentForm` → `ledger.preview` (pacienti, shuma, monedha, metoda,
  te vizita, mbetet kredi, kursi) → Ruaj me `request_key` të faqes → `ledger.post`. Gjithmonë sot (fusha `date` e
  dërguar injorohet), dublikata kërkon kutinë "Po, është pagesë e dytë", monedha tjetër kërkon kursin. Pa kurs
  EUR→ALL refuzohet si më parë. `PaymentForm` i vjetër u hoq (dhe rimbursimi i lirë nga forma).
- **"Shëno të paguar":** `ledger.settle_expected` (sot, te vizita deri sa duhet, pjesa tjetër kredi; monedhë tjetër →
  pagesë e re me kurs).
- **G3:** koka e kartelës dhe skeda Paratë lexojnë `ledger.balances` (sipas monedhës: çmimi, paguar, mbetet, kredi,
  ≈ totali). Shifrat në euro dhe "nga preventivi" s'shfaqen më aty (`services.money` mbetet për Financat/eksportet).
- **G8:** `visits:edit` ruan me `fill_prices=visit.is_priced`: vizita në pritje s'merr çmim liste.
- **Lloji `REVERSAL`** numërohet negativ kudo (`Payment.NEGATIVE`, `is_negative`, `signed_eur`, doktorët, shabllonet).
- **Migrimi `finance 0011_f1b_corrections`:** vetëm shton (`kind` + reversal, `corrects`, `reason`). Kthimi:
  `migrate finance 0010` (vetëm pa rreshta korrigjimi).
- **Përkthimet:** ~90 tekste F1a dhe 27 të paketave ishin vetëm te `django.po`; ekzekutimi i `translations.py` do t'i
  fshinte. Tani janë te `locale/{it,sq}/translations.py`; + 36 tekste F1b. 0 përkthime të humbura, 0 pa IT/SQ.
- **Skedarët:** `apps/core/control.py`, `apps/finance/{ledger,reconcile,models,forms,views,services}.py`,
  `apps/finance/migrations/0011_f1b_corrections.py`, `apps/finance/management/commands/finance_support.py`,
  `apps/people/views.py`, `apps/visits/views.py`, `templates/finance/{payment_new (i ri),payment_form,_tab,day_close,received}.html`,
  `templates/people/person_detail.html`, `locale/{it,sq}/`, provat `apps/finance/tests/test_f1b.py` (17, e re),
  `test_ledger.py`, `test_payments.py`, `apps/core/tests/test_flow.py` (përshtatur sipas rregullave të reja).
- **Rezultati:** pytest i plotë **707 kaluan, 0 dështuan** (exit 0); e2e **16 kaluan** (12 të mëparshme + 4 `test_payment.py`); `makemigrations --check`: asnjë ndryshim; përkthimet: 0 pa IT/SQ. Pa veprime git.

**Ende e hapur (ndershmërisht):**
1. Klinika (`clinic.services.price_and_pay`, `pay_visits`) krijon ende pagesa vetë (e njëjta monedhë, kyç i vizitës,
   `request_key`): marrin kyçin e ditës, por jo kyçin e pacientit, paralajmërimin 10-min dhe pamjen paraprake.
2. Daljet cash nga shpenzimet (taksi, ushqim) nuk hyjnë te arka: `Expense`/`ClinicCost` s'kanë metodë pagese.
3. Mbipagesa e vjetër: nëse çmimi i vizitës rritet pasi krediti i saj u përdor, `credit_left` del 0 (s'bëhet
   negative); s'krijohet borxh automatik — duhet kontroll nga support-i.
4. `refund_service` vetëm për vizita me rreshta; vizitat nga preventivi kërkojnë ndryshim të preventivit.
5. Korrigjimi i një pagese të një dite **të pambyllur** më parë shkon te "Korrigjime" të ditës së sotme; ajo ditë
   kur mbyllet më vonë ende numëron shumën e gabuar si cash (diferenca shpjegohet me arsye).
6. Financat → Arkëtuar/eksporti CSV dhe `services.money` janë ende në euro (A2 i F1.md i paprovuar sipas monedhës).
7. E2E për faqen e re të pagesës (390/1280 px) nuk u shkrua.

**Për Codex:** `makemigrations --check`, `compilemessages`, `pytest` i plotë, e2e, `review_f1a.py` me barrierë para
hyrjes, rishikim i `lock_days` (PostgreSQL vetëm) dhe i rendit të kyçeve.

## F1b · Ruaj vetëm atë që u kontrollua · 13 dhjetor 2026 → Codex për riprovim

Codex (riprovimi): 40 kontrollet e mëparshme kaluan; gabim bllokues në Chromium (kompjuter dhe telefon, ekzekutuar
nga `../review_payment_browser.py`): kontroll €700 për vizitë €600, shuma ndryshohet në €7 000, Ruaj → postohej €7 000
pa kontroll të ri. **Rregulluar në server:**
- Kontrolli nënshkruan (`django.core.signing`, kripa `finance.payment-review`, 30 min) vlerat e faqes (çelësi i
  kërkesës, shuma e rrumbullakosur, monedha, metoda, vizita, kursi, shënimi) dhe ndarjen (`ledger.summary`: shuma, te
  vizita, nga pagesa, kredi, kursi), në fushën e fshehur `review`.
- Ruaj poston vetëm kur `review` është i vlefshëm dhe vlerat e dërguara janë të njëjtat; ndryshe nuk poston asgjë,
  tregon "Diçka ndryshoi pas kontrollit" dhe një kontroll të ri me vlerat e reja (dhe `review` të ri).
- `ledger.post(expect=...)` e rillogarit ndarjen **nën kyçet** (pacient → vizitë) dhe ngre `ledger.Changed` nëse
  ndryshoi (p.sh. një tavolinë tjetër pagoi vizitën ndërkohë): faqja tregon kontrollin e ri, pa postim.
- Shtypja e dyfishtë mbetet idempotente: i njëjti `request_key` kthen pagesën e parë para çdo kontrolli tjetër.
- "Në vizitën tjetër" (s'janë para) ruhet ende në hapin e parë.
- **Provat:** `test_save_posts_only_the_reviewed_values` (shuma/metoda/vizita/monedha e ndryshuar, `review` i
  falsifikuar ose bosh, çelës tjetër: asgjë s'postohet; vlerat e kontrolluara ruhen), `test_save_refuses_when_the_
  allocation_changed_meanwhile` (faqja + `ledger.Changed` drejtpërdrejt), prova ekzistuese e shtypjes së dyfishtë;
  `e2e/test_payment.py` (2 × kompjuter/telefon: pa ndryshim ruhet €600 te vizita; me €7 000 asgjë, pastaj kontrolli i
  ri ruan €7 000). Ndihmësi `apps/finance/tests/payment_page.py` (Kontrollo → Ruaj) për `test_payments.py`,
  `test_flow.py`, `test_f1b.py`.
- **Skedarët:** `apps/finance/{ledger,views}.py`, `templates/finance/payment_new.html`, provat më lart,
  `locale/{it,sq}` (+1 tekst).
- **Rezultati:** pytest i plotë **707 kaluan, 0 dështuan** (exit 0); e2e **16 kaluan** (12 të mëparshme + 4 `test_payment.py`); `makemigrations --check`: asnjë ndryshim; përkthimet: 0 pa IT/SQ. Pa veprime git.

## F1c · Klinika përmes ledger-it, arkëtimet sipas monedhës, shpenzimet cash · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex (pronari: Claude zbaton, Codex rishikon). E njëjta kopje `KartelaCRM/dentalcrm`, dega
`chatgpt/p2-clinic-packages` (HEAD b4b8ced + F1b pa commit, verifikuar para punës, asgjë e humbur). **Asnjë veprim git,
asnjë prodhim, asnjë sekret, vetëm të dhëna sintetike.** Provat në stivën e veçuar `kartelap2c`.

**1. Klinika përmes të njëjtave kontrolle (`apps/clinic/services.py`, `views.py`):**
- `price_and_pay` dhe `pay_visits` nuk krijojnë më `Payment` vetë: postojnë me `ledger.post`. Rendi i kyçeve:
  pacienti → vizita (sipas pk) → numri i faturës (`ClinicSettings`) → dita. Ndarja mbetet gjithçka-ose-asgjë: një
  paralajmërim ose refuzim nuk ruan as çmimin e ri (provë).
- **Paralajmërimi 10 min** (i njëjti pacient, monedhë, shumë): `ledger.Duplicate`; faqja tregon kutinë "Po, është
  pagesë e dytë" me vlerë të nënshkruar (`ledger.second_token/second_ok`, kripa `finance.second-payment`, 30 min) për
  **këtë pacient dhe këto rreshta** (vizita, shuma, monedha). Token i falsifikuar, i një pacienti tjetër ose për
  shumë tjetër = paralajmërim sërish, asgjë s'ruhet. `pay_visits` pyet një herë për gjithë ndarjen; rreshtat e
  barabartë të së njëjtës ndarje (3 000 + 3 000) nuk paralajmërojnë njëri-tjetrin.
- **Riprovimet:** `ledger.same_request` lidh çelësin me pacientin, edhe për depozitë pa vizitë; Klinika edhe me vizitën.
  I njëjti çelës për pacient/vizitë tjetër → refuzim, kurrë pagesa e tjetrit. `pay_visits` riprovim → të njëjtat
  pagesa (renditur sipas pk). Faqja Paratë → + Pagesë: pamja e nënshkruar tani përfshin pacientin (pamja e Artës e
  dërguar te faqja e Besës nuk poston).
- Pamja paraprake e ndarjes nuk shtohet te Klinika: shuma ≤ sa mbetet, në monedhën e vizitës, shkon e gjitha te
  vizita (asnjë kredi), e kontrolluar nën kyçe. Mbipagesa refuzohet atje si më parë (depozita/kredia te Paratë).

**2. Arkëtimet sipas monedhës (A2):** `Payment.signed_amount` (monedha e vet, kthimet/anulimet minus) dhe
`ledger.received(...)` japin të njëjtën shifër te Financat (`received_by`), Arkëtuar (`totals`), CSV (kolona e re e
fundit `signed_amount`) dhe arka (cash hyrje − dalje + kartë + transfertë + tjetër + korrigjime). USD pa kurs: kurrë 0 —
`value_eur` bosh në CSV, `received`/`net`/marzhi "—", lista `no_rate` në Financat, grafiku tregon "+ $…" veç;
ndarjet sipas metodës/doktorit në euro i lënë jashtë (të listuara). "Ende për t'u paguar" dhe lista e borxhlinjve
lexojnë `ledger.owed` (sipas monedhës, kredia e së njëjtës monedhë e zbritur) + "≈" në monedhën e klinikës vetëm me
kurs të njohur. `test_overview`: €500 (përzierje lek→euro) → {"EUR": 600}, e qëllimshme sipas §4a.1.

**3. Shpenzimet dhe arka:** fusha e re `method` ("paguar me": cash nga arka / kartë / transfertë / tjetër) te
`Expense` dhe `ClinicCost` (`finance 0012_f1c_cost_method`, vetëm shton; çdo rresht i vjetër bosh = i panjohur, kurrë
në arkë). Në arkë hyn vetëm: `method=cash`, i paguar nga klinika (`Expense`: status PAID + paid_by CLINIC), jo i
arkivuar, një herë në datën e vet — kolona e re **"Kosto të paguara cash"**; pritet = hapja + hyrje − dalje − kosto
cash (`ledger.expected`, i njëjti te faqja dhe `close_day`). Dita e mbyllur: kosto cash nuk shtohet, ndryshohet
(shuma, data, metoda, monedha), zhvendoset, arkivohet ose rikthehet (`DrawerMixin`, nën kyçin e ditës; forma dhe
butonat tregojnë "Ajo ditë është mbyllur"); shënimet/fatura lejohen.

**Korrigjimet mes ditëve:** `ledger.correct` pa datë: në ditën e origjinalit kur asnjë ditë prej saj e tutje s'është
mbyllur (mbyllja e asaj dite numëron cash-in e saktë; mbyll mangësinë 5 të F1b), përndryshe sot te "Korrigjime".

- **Migrimi:** `finance 0012_f1c_cost_method`. Kthimi: `migrate finance 0011` (heq vetëm kolonën `method`).
- **Skedarët:** `apps/finance/{ledger,models,services,views,forms}.py`, `apps/finance/migrations/0012_f1c_cost_method.py`,
  `apps/clinic/{services,views}.py`, `templates/finance/{overview,received,day_close}.html`,
  `templates/clinic/{price,pay_debts}.html`, `locale/{it,sq}` (11 tekste të reja, 2 të ndryshuara; 0 bosh, 0 fuzzy),
  provat `apps/finance/tests/test_f1c.py` (12, e re), `test_overview.py`, `apps/clinic/tests/test_k0_findings.py`
  (pagesa e dytë reale tani konfirmohet).
- **Rezultati:** pytest i plotë **718 kaluan, 1 dështoi** (`test_ledger::test_a_closed_day_never_changes`: priste totalet e mbylljes pa çelësin e ri `expenses`; pritja u përditësua) → pas rregullimit `apps/finance` + `apps/clinic` **160/160 kaluan**; suita e plotë nuk u riekzekutua pas këtij ndryshimi të vetëm. `makemigrations --check`: asnjë ndryshim. Përkthimet: 2 127 tekste, 0 bosh, 0 fuzzy. Pa veprime git.

**Ende e hapur (për Codex):**
1. E2E (390/1280 px) për paralajmërimin te Klinika dhe fushën "paguar me" nuk u shkrua; asnjë provë shfletuesi këtë herë.
2. `pay_debts` pranon ende datë të shkruar (dita e mbyllur refuzohet nga `Payment.save`); faqja Paratë është gjithmonë
   sot. Vendim: edhe Klinika vetëm sot?
3. Mbyllje jashtë radhës: `opening` merr mbylljen e fundit para ditës; nëse mbyllet 12 para 11, 11 s'hyn te hapja e 12.
   Propozim: mbyllja kërkon që dita e mëparshme me lëvizje cash të jetë mbyllur.
4. Korrigjim i një kostoje cash të ditës së mbyllur: s'ka kosto negative/kthim kostoje; shkruhet si shënim te dita e
   hapur ose diferencë me arsye.
5. Neto, grafiku dhe ndarjet mbeten në euro (USD jashtë, i listuar veç); `rows` për pacient (i padukshëm) lexon ende
   `services.money`.
6. Kredia në monedhë tjetër nuk zbret borxhin në "Ende për t'u paguar" (duhet "Përdor kreditin" me kurs).
7. Dy shtypje paralele me çelësa të ndryshëm te Klinika s'kanë provë me fije (mbrojtja = kyçi i pacientit te
   `ledger.post`, provuar te `test_f1b`); riprovimet paralele me të njëjtin çelës: `test_k04_simultaneous_retries_share_one_payment`.
8. Mbeten nga F1b: 3 (mbipagesa e vjetër pas rritjes së çmimit), 4 (`refund_service` vetëm vizita me rreshta).

**Për Codex:** `makemigrations --check`, `compilemessages`, `pytest` i plotë, e2e, `review_payment_browser.py`, dhe
riprovim i rendit të kyçeve te `price_and_pay` (pacient → vizitë → ClinicSettings → ditë).

---

## F1c · korrigjimet e riprovimit të Codex (Claude_F1c_retest.md) · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex. E njëjta kopje `KartelaCRM/dentalcrm`, dega `chatgpt/p2-clinic-packages` (HEAD b4b8ced + F1c pa
commit, verifikuar para punës, asgjë e humbur). **Asnjë veprim git, prodhim, sekret apo e dhënë reale.** Provat në
stivën `kartelap2c` (vetëm të dhëna sintetike).

**Tri gjetjet e shfletuesit (390 dhe 1280 px), të mbyllura:**
1. **€700 me €600 borxh:** fusha "Shuma e marrë" tani dërgohet (`total_<MONEDHA>`). Më shumë se borxhi i asaj monedhe
   (`ledger.balances`) refuzohet para çdo postimi me drejtimin te Paratë → + Pagesë, ku pjesa tjetër bëhet kredi.
2. **€100 me rresht të ndryshuar në €90:** kur shuma e marrë është shkruar, rreshtat e asaj monedhe duhet ta bëjnë
   saktësisht (serveri, `clinic.services._debt_lines`). Pa shumë të shkruar, rreshtat vetë mjaftojnë (hyrje me dorë).
3. **Vizita e paguar nga një tavolinë tjetër:** pamja lexon çdo `pay_<pk>` të dërguar (asnjë rresht jo-zero nuk
   hiqet më para kontrollit). Rreshti për vizitën që s'ka më borxh refuzon **gjithë ndarjen**; pagesa e tavolinës tjetër
   mbetet; faqja rifreskohet me borxhet e sotme dhe kërkon kontroll të ri.

**Kontroll i nënshkruar para ruajtjes, në të dyja faqet e Klinikës** (`clinic.views._checked_payment`, kripa
`clinic.payment-review`, 30 min):
- Butoni i parë **kontrollon**: shërbimi ekzekutohet me `dry_run=True` dhe zhbëhet (te `price_and_pay` me
  `transaction.set_rollback`: as çmimi, as fatura, as pagesa s'mbeten) dhe tregon kartën "Kontrolloni para se të
  ruani" (pacienti, metoda, data e sotme, çdo rresht dhe sa mbetet pas tij, paralajmërimi 10 min me kutinë).
- **"Ruaj pagesën"** (`action=save_payment`) poston vetëm nëse çdo vlerë e faqes (përveç csrf/review/action/second),
  pacienti dhe dita janë të njëjta me ato të nënshkruara; plani i kontrolluar kthehet si `expect` dhe krahasohet **nën
  kyçet** (pacient → vizita sipas pk → fatura → dita). Ndryshim → `ledger.Changed` / refuzim, asgjë s'ruhet, kontroll i
  ri. Plani lidh pacientin, datën, çelësin e faqes (pjesë e vlerave), metodën, shumat, monedhat, vizitat, sa mbetej te
  secila, shumat e marra, dhe te `price_and_pay` totalin e vizitës. Riprovimi i saktë (e njëjta kërkesë) kthen pagesën e
  ruajtur para krahasimit; konfirmimi i dublikatës mbetet i lidhur me këto rreshta (`ledger.second_token`).
- Çelësi i faqes ruhet pas një rifreskimi (ishte i ri në çdo shfaqje). Butoni i shtypur mbahet si fushë e fshehur kur
  butonat çaktivizohen (`pay_debts.html`, si te `price.js`) — pa këtë "Ruaj" dërgohej si "Kontrollo".
- **Data:** pagesat e Klinikës janë gjithmonë sot (`PayDebtsForm.date` u hoq; `price` s'dërgon datë). Data e vizitës
  (shërbimit) mbetet e veta. `services.register` (vetëm demo) mban ende datën e vet.

**Mbyllja e ditës sipas radhës + fillim i sigurt** (`finance.ledger.close_day`, `finance.models.closed_days`):
- Mbyllje e një dite të ardhshme: refuzohet. Mbyllje e një dite para mbylljes së fundit: refuzohet ("ditët mbyllen me
  radhë"). Mbyllje që kapërcen një ditë të hapur me cash (pagesë cash, kthim/anulim cash, kosto cash nga arka) pas
  mbylljes së fundit: refuzohet me datën që duhet mbyllur më parë. Ditët vetëm me kartë/transfertë s'kanë nevojë për
  mbyllje (asnjë cash s'kapërcehet).
- **Fillimi i sigurt:** mbyllja e parë mund të jetë çdo ditë (jo e ardhshme); gjithçka para saj është histori, pa
  nevojë për mbyllje (s'ka për t'u mbyllur vite). Hapja e saj = 0.
- **Pa data pas mbylljes:** asnjë pagesë dhe asnjë kosto cash nuk shkruhet në një ditë nga mbyllja e parë deri te e
  fundit (e mbyllur, ose e hapur mes dy mbylljeve). Para mbylljes së parë lejohet (importet e letrave të vjetra
  vazhdojnë); pas së fundit lejohet. Asnjë pagesë apo mbyllje ekzistuese s'rishkruhet.
- Kyçet: çdo mbyllje merr së pari një kyç të përbashkët (dy mbyllje njëra pas tjetrës), pastaj kyçin e çdo dite nga
  mbyllja e fundit deri te dita; pagesat/kostot marrin kyçin e ditës së tyre.
- **Gabim i vjetër i mbyllur gjatë rrugës:** "Do paguhet në vizitën tjetër" (EXPECTED) i një dite që u mbyll më pas nuk
  mund të shënohej i paguar (`Payment.save` kontrollonte edhe datën e vjetër). Tani llogariten vetëm datat kur rreshti
  është/ishte PAID (EXPECTED s'ka hyrë kurrë në arkë). Provë.

**Vendim që i duhet pronarit (mbyllja e parë):** (a) me cilën ditë nis arka në DREAM (propozim: dita e parë që
recepsioni numëron arkën); (b) hapja e mbylljes së parë është 0, kështu fondi i arkës (p.sh. 10 000 Lek kusur) del si
diferencë me arsye herën e parë — mjafton kjo, apo duhet një fushë "hapja e parë" e shkruar nga Owner? Asnjëra s'është
ndërtuar përtej kësaj.

- **Skedarët:** `apps/clinic/{services,views,forms}.py`, `apps/finance/{ledger,models}.py`,
  `templates/clinic/{pay_debts,price,_payment_check}.html` (`_payment_check.html` e re), `locale/{it,sq}` (8 tekste të
  reja; 0 pa përkthim), provat: e re `apps/finance/tests/test_f1c_review.py` (13), ndihmësi
  `apps/finance/tests/payment_page.py::klinika_check_and_save`, të përditësuara për kontroll → ruaj:
  `test_f1c.py`, `apps/clinic/tests/{test_clinic,test_k0_findings,test_klinika_v2}.py`, `e2e/test_main_paths.py`.
  Pa migrim.
- **Rezultati:** pytest i plotë **732/732 kaluan** (719 + 13 të reja). E2E në Chromium, 390 dhe 1280 px: ekzistueset
  **16/16**, `review_f1c_browser.py` **10/10** (duplicate, excess, different, stale + cash/kartë), `review_payment_browser.py`
  **4/4**; `review_f1c_concurrent.py` **2/2**. `makemigrations --check`: asnjë ndryshim. Përkthimet: 0 pa përkthim (IT, SQ).
  Skedarët review janë montuar vetëm-lexim nga dosja prind (stub-et bosh te `e2e/` nuk u prekën).

**Ende e hapur (për Codex):**
1. Te faqja e çmimit kontrolli shfaqet në krye të formës (telefon: lart; kompjuter: mbi dy kolonat); butonat "Merr
   pagesën" tani kontrollojnë. Shikoni nëse teksti i butonave duhet "Kontrollo pagesën".
2. Mbyllja e parë: vendimi i pronarit më sipër.
3. Mbeten nga F1c: 4 (korrigjim i një kostoje cash të ditës së mbyllur), 5, 6, 8.
4. Gara e mundshme: pagesë e shkruar në një ditë **para** mbylljes së parë njëkohësisht me mbylljen e parë → historia
   lejohet gjithsesi (s'humbet asnjë cash i numëruar). Pagesat me datë të vjetër vijnë vetëm nga support/importet.

**Për Codex:** `pytest` i plotë, e2e (16) + `review_f1c_browser.py`, `review_payment_browser.py`,
`review_f1c_concurrent.py`, `makemigrations --check`.

## Riprovimi F1c · Codex → Claude për L1 · 13 dhjetor 2026

Në bazën b4b8ced me ndryshimet lokale, vetëm të dhëna sintetike. Asnjë migrim i munguar.
Pytest 732/732. Chromium 30/30 (16 ekzistuese, 10 të Klinikës, 4 të Parave).
Edhe 8/8 te `../review_split_save.py` në 390/1280 px për ndarjen automatike dhe manuale, ndryshimin e shumës
dhe pagesën nga tavolina tjetër pas kontrollit. Në bazën e dytë 15/15 (13 riprovime, 2 prova paralelizmi).
Tri problemet e raportuara te ndarja nuk u riprodhuan pas korrigjimit. Vendimi për fondin fillestar mbetet i hapur.
Sipas preferencës së pronarit, Claude zbaton L1 dhe Codex verifikon. Pa publikim.

---

## L1 · Kostot e klinikës (L1a + L1b) · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex (Claude_L1.md). E njëjta kopje `KartelaCRM/dentalcrm`, dega `chatgpt/p2-clinic-packages` (HEAD b4b8ced +
F1c pa commit, gjendja e riprovimit të Codex, asgjë e humbur). **Asnjë veprim git, prodhim, sekret apo e dhënë reale.**
Provat në stivën `kartelap2c`, vetëm të dhëna sintetike.

**L1a · "+ Kosto" (një rrjedhë, dy modele, një regjistrim për çdo kosto):**
- Nga vizita: butoni "+ Kosto" në çdo vizitë (skeda Vizitat) hap `finance:expense_create?visit=<pk>` me pacientin,
  vizitën, datën e vizitës dhe monedhën e saj; kthimi te Vizitat. Nga Financat: "+ Kosto" te Financat dhe "Shto kosto"
  te Kostot hapin `ClinicCost` pa pacient. **Expense** = kosto e pacientit/vizitës, **ClinicCost** = e përgjithshme.
- Fushat e shpejta: kategoria, shuma, monedha, kush pagoi, statusi (paguar / pa paguar), "paguar me", "paguar më".
  Nën **"Më shumë"** (`<details>`, hapet vetë kur ka gabim): data e punës, shënimi, furnitori, referenca, doktori,
  puna (porositur / mbërritur / dorëzuar), afati, vizita, skedari privat, shënimet, fushat e udhëtimit.
  Partiali i përbashkët `templates/finance/_cost_fields.html` (+ `_field.html`) për të dyja format.
- Kategori të reja te Expense: laborator, ushqim, ilaçe, materiale (grafi = xray, taksi = transfer, hotel ekzistonin).
  Kategoritë e vjetra dhe rreshtat e vjetër s'preken; `reference` mban vlerat (tani "referenca", edhe numri i punës).
- **Data e pagesës:** fusha e re `paid_on` (DrawerMixin, të dy modelet). Arka lexon `paid_on`, përndryshe datën e
  rreshtit (`models.drawer_costs()`, `drawer_day`; `ledger.day_totals` dhe `first_unclosed_cash_day`). Rreshtat e
  vjetër mbajnë datën e tyre (`paid_on` bosh), asnjë metodë e shpikur (`method` bosh = kurrë në arkë). Pa paguar →
  i paguar: `paid_on` = sot nëse s'shkruhet (model + formë); "paguar më" kurrë në të ardhmen; pa paguar = pa `paid_on`.
  Vetëm cash nga arka, i paguar nga klinika, jo i arkivuar, hyn në arkë, në ditën e pagesës. Dita e mbyllur: kontrolli
  ekzistues i `DrawerMixin` tani mbi ditën e pagesës (një punë e hënës së mbyllur paguhet sot pa problem).
- `ClinicCost` merr `status` (parazgjedhje "paguar", kështu çdo rresht i vjetër mbetet i paguar), `supplier`,
  `reference`, `due_date`, skedarin te forma (PDF ose foto, `forms.clean_upload`, shërbehet privat me llojin e vet).
- **Raporti** (Financat → Kostot, `services.cost_report`): sipas monedhës, pa përzier: të kryera (data e punës),
  të paguara (data e pagesës), ende për t'u paguar (çdo kosto pa paguar sot) + "U detyrohemi furnitorëve" sipas
  furnitorit dhe monedhës. Kostot që pacienti ia pagoi direkt furnitorit nuk numërohen. Lista e re "Kostot e
  pacientëve të paguara nga klinika" (statusi, dita e pagesës, metoda, puna).
- **Fatura e pacientit vetëm me dashje:** parazgjedhja nuk ngarkon pacientin. "Shto te fatura e pacientit" (vetëm në
  ruajtjen e parë) + "çmimi për pacientin" (fillon me koston, i ndryshueshëm) + paraprakja në faqe ("Fatura rritet me
  1 000 Lek. Kostoja mbetet 800 Lek. Klinikës i mbeten 200 Lek pasi pacienti paguan"). Krijon një `VisitItem`
  `is_extra=True` (jashtë punës së doktorit, `work_split`) të lidhur `Expense.billed_item` (OneToOne). Refuzohet:
  pagesë direkte nga pacienti, vizitë falas, vizitë me preventiv pa rreshta, total i konfirmuar nga jo-administrator
  (`services.bill_refusal`, kontrolluar në formë dhe sërish nën kyç), lek me presje. 200 dalin vetëm pas arkëtimit
  (asnjë Payment s'krijohet).
- **Ruajtje atomike, riprovime:** `request_key` (unik) te Expense dhe ClinicCost, i njëjti pas rifreskimit të faqes.
  `services.save_expense`: kyç pacienti → çelësi → kyç vizite → rreshti + kostoja në një transaksion; dy shtypje
  njëkohësisht = një kosto, një rresht (provë me fije).

**L1b · Puna e laboratorit dhe fatura:**
- Puna e laboratorit = `Expense` kategoria laborator: furnitori (laboratori), referenca (numri i punës), pacienti,
  `doctor` (i ri), përshkrimi (trajtimi), afati, `job_status` (i ri), i pavarur nga statusi i pagesës. Asnjë ndryshim
  në marrëveshjet e doktorëve.
- `finance.SupplierInvoice` (i ri, i audituar): furnitori, `supplier_key`, numri, data, monedha, totali, PDF privat,
  kush/kur konfirmoi; **unik sipas furnitorit + numrit**. `Expense.invoice` dhe `ClinicCost.invoice` (PROTECT).
- `lab_bill.save` u zëvendësua me **rakordim**: `parse` merr edhe referencën e rreshtit, `number()` numrin e faturës;
  `candidates()` krahason me të dy llojet e kostove ekzistuese pa faturë, jo të anuluara, të klinikës, në të njëjtën
  monedhë: referenca e njëjtë (shuma duhet të përputhet), përndryshe furnitori + shuma. Një përputhje = sugjerim;
  asnjë = "kosto e re"; disa, ose referencë me shumë tjetër = asnjë sugjerim + paralajmërim. Ndryshimi i
  furnitorit/monedhës + "Krahaso përsëri" rillogarit sugjerimet.
- `confirm()`: furnitori dhe numri të detyrueshëm; çdo rresht duhet zgjedhur (ekzistuese / e re / jashtë); rreshtat
  (jo totali) duhet të bëjnë totalin, ose shënohet "E kontrollova diferencën"; kostoja e lidhur duhet të ketë të njëjtën
  shumë, monedhë, të mos jetë në faturë tjetër, të mos jetë paguar nga pacienti. Lidhja ndryshon vetëm `invoice`
  (statusi, metoda, dita e pagesës mbeten). Rreshtat e rinj = `ClinicCost` **pa paguar, pa metodë** → asnjë lëvizje
  arke. I njëjti PDF përsëri: paralajmërim; konfirmimi i dytë (edhe njëkohësisht, i pari fiton te indeksi unik) kthen
  faturën ekzistuese, s'ruan asgjë.
- Pranimi: puna ekzistuese €80 + rresht i ri €40, fatura €120, konfirmuar dy herë → €120, dy kosto, një faturë,
  asnjë cash (`test_acceptance_80_existing_plus_40_new_is_120_once_even_confirmed_twice`). Opsioni i vjetër "një
  kosto për gjithë faturën" u hoq (do numëronte totalin në vend të rreshtave).

- **Migrimet:** `finance 0013_l1_quick_costs` (vetëm shton fusha; AlterField vetëm për etiketat/zgjedhjet e
  `category`, `reference`, `document`), `finance 0014_l1b_supplier_invoices`. Kthimi: `migrate finance 0012`.
- **Skedarët:** `apps/finance/{models,forms,services,views,ledger,lab_bill,apps}.py`, migrimet 0013–0014,
  `templates/finance/{_cost_fields,_field}.html` (të reja), `{expense_form,cost_form,costs,lab_bill,overview,_tab}.html`,
  `templates/visits/_tab.html`, `locale/{it,sq}` (66 tekste të reja), provat `apps/finance/tests/test_l1.py` (16, e re),
  `apps/finance/tests/test_l1b.py` (12, e re), `apps/clinic/tests/test_lab.py` (përditësuar për konfirmimin),
  `e2e/test_costs.py` (2 × 390/1280 px, e re).
- **Rezultati:** `makemigrations --check`: asnjë ndryshim. pytest i plotë **759/759 kaluan** (732 + 16 L1a + 11 L1b). E2E në
  Chromium, 390 dhe 1280 px: **20/20** (16 ekzistuese + 4 te `e2e/test_costs.py`). Përkthimet IT/SQ: 0 pa përkthim,
  0 fuzzy (kompiluar). Pas suitës së plotë: Kostot listojnë edhe kostot e klinikës të anuluara (për t'i rihapur), pa
  i numëruar; `apps/finance` + `test_lab` u riekzekutuan pas këtij ndryshimi të vetëm, të gjitha kaluan. Pa veprime git.

**Ende e hapur (për Codex / pronarin):**
1. Te Klinika "Llogarit totalin" rikrijon rreshtat "kosto të tjera" (`price_and_pay(extras=...)`): rreshti i faturuar
   mbetet një herë, por lidhja `billed_item` ndërpritet (SET_NULL). Propozim: `price_and_pay` të ruajë rreshtat e
   lidhur me një kosto.
2. Kostoja e laboratorit nuk i zbritet bazës së doktorit (F2/F3, sipas marrëveshjes aktive) — asgjë automatike.
3. Fatura vetëm me ngarkim manual; kutia postare e laboratorit (`apps/clinic/lab.py`) nuk krijon fatura (L2).
   Leximi i PDF është i përgjithshëm (`REF`, `NUMBER` = shortcut); monedha zgjidhet me dorë; PDF i skanuar = rreshta
   të shkruar me dorë.
4. Kartat "Kosto" dhe grafiku te Financat mbeten në euro sipas datës së punës (si më parë, përfshirë kostot që pagoi
   pacienti); ndarja kryer / paguar / pa paguar është te Kostot.
5. Një kosto e re me datë të vjetër dhe "paguar" merr si ditë pagese sot nëse s'shkruhet "paguar më".
6. Mbeten nga F1c: kthim/korrigjim i një kostoje cash të ditës së mbyllur; vendimi i fondit të parë të arkës.

**Për Codex:** `makemigrations --check`, `compilemessages`, `pytest` i plotë, e2e (përfshirë `e2e/test_costs.py`),
riprovim i paralelizmit (`test_two_presses_at_once…`, `test_two_people_confirming_at_once…`) dhe i rregullave të
çmimit/roleve te "Shto te fatura e pacientit". L2 (skaneri → kartela) nuk është nisur.

---

## L1 · Korrigjimet e rishikimit të Codex (L1_Codex_review.md) · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex. E njëjta kopje `KartelaCRM/dentalcrm`, dega `chatgpt/p2-clinic-packages`, punët lokale L1 të ruajtura
(asnjë skedar i fshirë ose i rishkruar përveç atyre më poshtë). `L1_Codex_review.md` dhe `review_l1_independent.py` nuk
u prekën. **Verifikimi para korrigjimit:** `review_l1_independent.py` (montuar vetëm-lexim) → **9 dështuan, 2 kaluan**,
pikërisht si në rishikim.

| # | Problemi | Korrigjimi (ku) |
|---|---|---|
| 1 | Fatura e konfirmuar €120 mbetej e lidhur me €220 pas ndryshimit të rreshtit | `DrawerMixin._bill_check` (`apps/finance/models.py`), për **të dy** llojet: një kosto në faturë nuk ndryshon shumë, monedhë, furnitor, referencë, kategori/lloj, `paid_by`, nuk anulohet, nuk arkivohet. Statusi i pagesës, dita e pagesës dhe metoda ndryshojnë si zakonisht. Kontrolli në `clean()` (gabim në formular) dhe në `save()` me `select_for_update` (në paralel me konfirmimin e faturës). Një faqe e hapur para konfirmimit nuk e heq lidhjen (`invoice_id` ruhet). |
| 2a | Kostoja e faturuar zhvendosej te vizita B, rreshti mbetej te A | `ExpenseForm.clean` (`forms.py`): vizita e kostos së faturuar nuk ndryshon. |
| 2b | "Llogarit totalin" fshinte e rikrijonte rreshtin, `billed_item` humbiste | `price_and_pay` (`apps/clinic/services.py`): rreshti i lidhur ruhet (i njëjti ID, gjendet sipas emrit, çmimi përditësohet); `VisitItem.delete` (`apps/visits/models.py`) refuzon fshirjen e rreshtit të lidhur me një kosto (edhe "fshi rreshtin" te faqja e vizitës). |
| 3 | €99 hoteli i paguar nga pacienti = €99 kosto e klinikës te Financat | `services.clinic_expenses()` (vetëm `paid_by=clinic`, jo të anuluara) përdoret te `clinic_overview` (kartat, grupet, grafiku, pacientët, marzhi, `missing_rate`), `cost_report` dhe faqja Kostot. CSV: kostoja e pacientit mbetet në listë si "Paguar drejtpërdrejt nga pacienti" me vlerë 0.00 (e dukshme, e panumëruar). Skeda Para e pacientit (`summary`) e tregon si më parë. |
| 4a | Referencë tjetër me të njëjtën shumë parazgjidhej | `lab_bill.candidates`: asnjë parazgjedhje, paralajmërim "Një kosto me këtë shumë ka referencë tjetër". |
| 4b | Furnitori i ndryshuar pas paraparjes lidhej ende | `lab_bill.confirm`, nën kyç: furnitori (ose bosh) dhe referenca (kur të dyja janë shkruar) kontrollohen sërish, krahas monedhës, shumës, statusit, `paid_by`, faturës tjetër. |
| 5a | Të gjitha rreshtat "lëre jashtë" krijonin faturë të konfirmuar | `confirm`: të paktën një rresht i përfshirë. |
| 5b | I njëjti numër me €130 kthente faturën €120 | `confirm` → `_same_bill`: riprovim i saktë (data, monedha, totali, shumat e rreshtave) kthen faturën ekzistuese pa ruajtur asgjë; çdo ndryshim = gabim konflikti, asgjë e ruajtur. |
| 6 | Çelësi i faqes te pacienti tjetër → sukses pa ruajtur | `services.save_expense`: rreshti i gjetur me çelësin duhet të jetë i të njëjtit pacient dhe vizitë, përndryshe gabim para mesazhit të suksesit dhe `travel_saved`. Shtypja e dyfishtë normale mbetet e njëjtë. |

- **Teste të reja:** `apps/finance/tests/test_l1_review.py` (19: kosto në faturë nuk ndryshon/anulohet/arkivohet/kalon te
  pacienti por paguhet normalisht, faqe e vjetër s'e heq lidhjen, kosto e faturuar mbetet te vizita, rillogaritja ruan
  rreshtin dhe s'e heq, fshirja e rreshtit refuzohet, €99 i pacientit jashtë kartave/grupeve/grafikut/raportit/CSV, puna
  tjetër s'parazgjidhet, furnitori/puna rikontrollohen, faturë bosh, konflikt numri + riprovim i saktë, çelës i ripërdorur
  për pacient/vizitë tjetër).
- **Migrime:** asnjë. **Tekste:** 9 të reja EN/IT/SQ (`locale/{it,sq}/translations.py`, kompiluar).
- **Skedarët:** `apps/finance/{models,forms,services,views,lab_bill}.py`, `apps/clinic/services.py`,
  `apps/visits/models.py`, `apps/finance/tests/test_l1_review.py` (e re), `locale/{it,sq}`, ky skedar.
- **Rezultati:** `makemigrations --check`: asnjë ndryshim. pytest i plotë + `review_l1_independent.py` (vetëm-lexim):
  **789/789 kaluan** (759 + 19 të reja + 11 të rishikimit). E2E Chromium 390/1280 px: **20/20**. Ditët e mbyllura
  (`test_a_closed_day_never_changes…`) dhe dërgimet e njëkohshme (`test_two_presses_at_once…`,
  `test_two_people_confirming_at_once…`) kaluan. Shembulli €80 ekzistues + €40 i ri = €120 mbetet (`test_acceptance_80…`).
  Pa veprime git, pa prodhim, pa të dhëna reale.

**Ende e hapur (vendime):**
1. **Korrigjimi i një kostoje në faturë** (rishikimi: "përveç kur korrigjohet qartë dhe rakordohet me gjurmë"): nuk ka
   ende rrjedhë "hiq nga fatura me arsye". Sot një kosto në faturë korrigjohet vetëm nga mbështetja. Vendim i pronarit:
   kush e bën (Owner?) dhe nëse fatura rihapet e tëra apo rresht për rresht.
2. Rreshti i lidhur gjendet sipas emrit te "Llogarit totalin"; nëse dikush e riemërton, ruajtja refuzohet me mesazh
   (nuk humbet). Pa rast të ri e2e: gabimet shfaqen me formularët ekzistues.
3. Pika 2–6 e "Ende e hapur" të L1 më lart mbeten (pika 1 dhe 4 u mbyllën këtu).

**Për Codex:** riekzekuto `review_l1_independent.py`, `test_l1_review.py`, suitën e plotë, e2e dhe paralelizmin; kontrollo
mesazhet IT/SQ te Kostot / fatura e laboratorit në 390 dhe 1280 px.

---

## F2a · Doktori merr vetëm atë që u aplikua në punën e tij · 13 dhjetor 2026 → Codex për riprovim

Claude → Codex. E njëjta kopje `KartelaCRM/dentalcrm`, dega `chatgpt/p2-clinic-packages`, punët lokale L1 të ruajtura.
`review_f2_allocation.py` nuk u prek (montuar vetëm-lexim). **Para korrigjimit:** 3/3 dështuan si në brief
(€700 për punë €600 → A 700; kredia e përdorur → 0; kredia te B → B 0).

**Bërë (pikat 1–2 të briefit):**
- `finance.services.applied_work(start, end)` (e re): për çdo vizitë, në monedhën e saj, (a) pagesa e paguar sa
  `ledger.on_visit` (shuma e aplikuar e ngrirë me kursin e konfirmuar; kthimet e shërbimit dhe anulimet e mbështetjes
  minus, një herë, në datën e tyre; pjesa që mbetet kredi nuk numërohet), (b) `CreditUse.applied_amount` në ditën e
  përdorimit (`created_at`), jo një arkëtim i dytë. Rreshtat e vjetër pa shuma të ngrira: deri te çmimi i vizitës
  (`ledger.legacy_extra`).
- `doctors_money` përdor `applied_work` → rregullohen bashkë "Doktorët", pasqyra/PDF (`doctor_statement`) dhe referimet
  (% i referimit mbi shumën e aplikuar). Arka, Received, CSV dhe mbyllja e ditës nuk preken (lexojnë `Payment`).
- `work_split` / `split_amount` të pandryshuara: ndarja e rënë dakord, ekstrat te klinika, rreshti pa doktor te askush.
- **Teste:** `apps/finance/tests/test_f2a.py` (6: €700/€600 + kredi te doktori B, arka mbetet €700; kredia numërohet në
  ditën e përdorimit — nëntor 0, dhjetor 100; ALL→EUR me kurs të konfirmuar; refund shërbimi + korrigjim një herë;
  hoteli, vizitë pa doktor, total i rënë dakord 600/300 me tepricë kredi; referim 10% mbi €600 jo €700 + pasqyra).
  `test_doctors_money.py`: vizitat e testit tani në monedhën e pagesës (ishin EUR me pagesa ALL pa kurs).
- **Migrime/tekste:** asnjë.
- **Rezultati:** `makemigrations --check` asnjë ndryshim; pytest i plotë + `review_f2_allocation.py`: **787/787**
  (778 + 3 rishikimi + 6 të reja). E2E nuk u riekzekutua (asnjë faqe e ndryshuar).

**Kujdes (vendim/kontroll):** një pagesë e vjetër në monedhë tjetër nga vizita pa kurs të konfirmuar tani i jep doktorit
0 (si `paid_on` që nga F1). Para pilotit: `manage.py finance_reconcile` në kopjen e DREAM për t'i parë.

**Pa nisur (pika 3):** marrëveshjet e doktorëve (opt-in), lëshimi në pagesë të plotë / proporcional, pagë fikse, laborator,
paraparja sipas `F2_acceptance.md`. Asnjë pagesë automatike, F3 i paprekur.

**Për Codex:** riekzekuto `review_f2_allocation.py`, `test_f2a.py`, suitën e plotë; kontrollo Financat → Doktorët dhe
PDF-në e pasqyrës me kredi të përdorur në një periudhë tjetër. Pastaj pena për pikën 3.
