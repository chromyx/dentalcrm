# Kartela | Regjistri i kontrollit të pavarur

**Baza e parë e verifikuar** — develop 2cc7b1f. PR #1 i website-it ishte bashkuar në 6222b18. Klinika V2 kishte modelin dhe migrimin e parë. Kontrolli i shërbimeve të reja vazhdoi në kopjen lokale të Claude. Këto janë prova të izoluara me objekte fiktive dhe lexim kodi. Testet Django të Claude raportohen veçmas.

| ID | Prioriteti | Evidenca dhe prova për mbyllje |
|---|---|---|
| A1 | I lartë | apps/clinic/services.py, price_and_pay. Në provën e parë, vizita e 1 janarit u çmua dhe u pagua më 5 janar. Funksioni regjistroi pagesën më 1 janar. Provo K03 me datën reale të arkëtimit dhe pa ndryshuar datën e punës. |
| A2 | I lartë | Te i njëjti funksion, dy kërkesa të njëjta prej 3 000 ALL kundrejt 10 000 ALL dhanë dy regjistrime. Bllokimi i rreshtit kontrollon kufirin, por nuk identifikon ripërsëritjen e të njëjtit veprim. Provo K04 edhe me dy kërkesa njëkohësisht. |
| A3 | Korrigjuar në 2653682 për llogaritjen | apps/finance/services.py, visit_money, rreshti 113 te 2cc7b1f. Vizita pa rreshta me pjesë preventivi 300 EUR ka amount 300 dhe total 0. Funksioni i izoluar ktheu paid dhe 0. Ritestimi me visit.amount dhe amount_currency dha 300 EUR detyrim. Pagesa 100 minus kthimi 20 dha 80 EUR neto dhe 220 EUR të mbetura. Ndërkohë 7 000 ALL mbetën veç dhe vizita pa çmim u numërua vetëm si në pritje. Prova nuk përfshiu ndërfaqen e plotë. |
| A4 | I lartë | apps/finance/services.py, _rounded dhe work_split, rreshtat 299 dhe 315. Në provë 50/50, 0,01 EUR rezultoi 0 + 0. Për 1 ALL rezultoi 0,50 + 0,50. Përdor rregull të qëndrueshëm për njësinë e mbetur. Provo F02 edhe për kthimet dhe raportet e referimeve. |
| A5 | I lartë | apps/clinic/lab.py, find_patient dhe file_message. Në bazën e kontrolluar një numër unik mjafton për ta zgjedhur kartelën edhe kur emri bie ndesh. Kur ka disa kandidatë, mesazhi shënohet para ruajtjes së grafisë. Provo L04 dhe rikuperimin nga posta. |
| A6 | Mesatar | apps/finance/lab_bill.py, keep_pdf dhe save. Emërtimi sipas përmbajtjes kursen kopjen e PDF-së, por save krijon sërish kostot kur e njëjta faturë importohet nga fillimi. Provo L02 edhe për faturë të ridërguar. |
| A7 | Mesatar | apps/clinic/whatsapp.py, send_due_reminders. Në bazën e kontrolluar thirrja e ofruesit vjen para ruajtjes së mesazhit. Dy procese mund të provojnë dërgimin për të njëjtën kujtesë. Provo N01 me ofrues të simuluar dhe gabim pas pranimit të mesazhit. |
| A8 | Mesatar | Te d4ef0c4, apps/clinic/services.py 132–137, pjesët e dy doktorëve kontrollohen për shumën e përbashkët, por jo për Lek të plotë. Shembull për ritestim: pjesët 600,50 dhe 399,50 për 1 000 ALL. Të dyja duhen refuzuar. |

## Riprovimi i hapave 5–6 në kopjen e punës

**A9 · Përparësi e lartë — Ndarja ndryshon kur pagesa vjen me këste.** Te apps/finance/services.py, doctors_money thërret split_amount mbi çdo transaksion veçmas. Provat përdorën funksionin e vërtetë me të dhëna të sajuara. 

| Rasti në ALL | Rezultati i riprodhuar | Rezultati i kërkuar |
|---|---|---|
| Trajtim 501 + taksi 501. Paguhen 501 dhe 501 | Doktori 251 + 251 = 502 | Doktori 501, klinika 501 |
| Dy doktorë 50/50. Paguhen 501 dhe 501 | 502 dhe 500 | 501 secili |
| Trajtim 501 + taksi 501. Arkëtohen 1 002, kthehen 501 dhe 501 | Doktorit i mbetet −1 | Të dy bilancet 0 |

**Prova e korrigjimit** — Ndaj vlerën neto të arkëtuar deri në atë çast për vizitën dhe monedhën. Për transaksionin aktual regjistro vetëm diferencën nga ndarja e mëparshme. Ruaj pjesët e aplikuara ose përdor rregull të pandryshueshëm për rendin e barazimeve. Raporti mujor duhet të ketë parasysh pagesat para fillimit të muajit. Provo edhe kthime në muaj tjetër. Një korrigjim nuk duhet të ndryshojë në heshtje historikun e mbyllur.

**A10 · Për test me bazën reale të provës** — pay_visits kontrollon çelësin e pagesës para bllokimit të vizitave. Dy kërkesa njëkohësisht mund ta kalojnë kontrollin fillestar. Uniciteti i çelësit në bazë mbron rreshtat e njëjtë nga dyfishimi. Verifiko që kërkesa e dytë të marrë rezultatin e parë pa gabim dhe provo edhe kur pas pagesës ndryshon lista e borxheve. Ky është rrezik nga leximi i kodit, pa riprodhim në PostgreSQL.

**A11 · Përparësi e lartë — Shuma e marrë mund të humbasë pjesërisht.** Në templates/clinic/pay_debts.html fusha e shumës së marrë nuk dërgohet me formularin. Prova me JS të faqes dhe dy borxhe 7 000 + 5 000 ndau saktë 9 000 si 7 000 dhe 2 000. Për 13 000, megjithatë, krijoi rreshta vetëm për 12 000. As formulari dhe as shërbimi nuk mund të shohin diferencën prej 1 000. Shuma që deklaron recepsioni dhe shuma e rreshtave duhet të rakordohen në server për çdo monedhë. Nëse nuk përputhen, ruaj asnjë pagesë derisa të sqarohet diferenca. Provo edhe një borxh që mbyllet nga përdorues tjetër ndërkohë.

**A12 · Formatimi lokal i vendit dhjetor.** Në të njëjtin skript, kur data-left përmban 7,00 dhe 5,00, vlera 9,50 i lë të dy rreshtat bosh. Verifiko HTML të prodhuar në IT dhe SQ. Përdor vlerë numerike të palokalizuar për të dhënat e lexuara nga JS. Prova u krye me vlera sintetike të DOM-it, jo me faqen e përkthyer në Django.

**Gjendja pas hapave 2–3** — Në d4ef0c4 u shtuan faqet pacient → vizitë → çmim, faturë një herë dhe pagesë e pjesshme. Tani ndërrimi i monedhës pastron çmimet manuale të trajtimeve. Testi te apps/clinic/tests/test_klinika_v2.py:83 ende priste datën e vizitës për arkëtimin e parë, ndaj A1 kërkon edhe ndryshim të asaj prove.

**Kontrolle pozitive** — Prova e funksioneve ndau 12 000 Lek në 6 000 dhe 4 000 për doktorët dhe la 2 000 për taksinë. Ndarja 60/40 për 100 EUR dha 60 dhe 40. Këto dy raste nuk vërtetojnë të gjithë zinxhirin deri te fatura ose arka.

**Provat pas korrigjimeve** — Për secilën pikë duhen lidhja e commit-it, testi që dështonte para korrigjimit dhe rezultati pas tij. Kontrollo përsëri kodin para ndërhyrjes. Mos zbato verbërisht gjetje nga kopja në punë.

## Verifikimi K0 gjatë P1 · 2026-12-12

Prova A2/K04 me dy lidhje PostgreSQL në të njëjtën kohë kaloi te 2c5cd25.
Dy thirrje të price_and_pay me të njëjtin çelës për 3 000 ALL nga 10 000 ALL dhanë një pagesë,
të njëjtën dëftesë dhe 7 000 ALL të mbetura. Prova është në nivel shërbimi.
Testet ekzistuese të A1, A3, A4, A8 dhe K06 kaluan në grupin prej 20 testesh me panelin.
A5–A7 mbeten te L2, L1 dhe N1. Krahasimi K08 me kopje reale mbetet i hapur.

## Q1 · 14 dhjetor 2026 (Claude, për kontroll nga Codex)

| ID | Roli / veprimi | Pritej | Ishte | Zgjidhja | Prova pas korrigjimit |
|---|---|---|---|---|---|
| Q1-1 | Recepsioni rezervon takim nga kartela | Pa kërkuar pacientin sërish | Kartela s'kishte lidhje; duhej Kalendari + kërkim | "+ Takim i ri" te Vizitat (`visits:book?person=`) | `test_q1_shift.py` §2 dhe `e2e/test_q1_shift.py`, 0 rishkrime |
| Q1-2 | Kopje e ndalur: Kartela pyet statusin, Coolify kontrollon `/health/` | 200 me JSON | 302 te lista e pacientëve (faqja "Klinikat e Kartelës" s'e lexon dot kopjen; `/health/` thotë "mirë" edhe kur baza ka rënë) | `core:control_status`, `core:health`, `core:manifest`, `core:app_icon`, `core:clinic_logo` te `OPEN_WHEN_PAUSED` (`apps/core/subscription.py`) | `test_q1_review.py::test_q1_2` (dështonte para) |
| Q1-3 | Kopje e ndalur: Staff hap kartelën | Kartela me foton e pacientit | Foto e thyer (`people:photo` 302) | `people:photo`, `documents:compare_image` te `PATIENT_READS` (vetëm GET) | `test_q1_3` (dështonte para); Chromium `e2e/test_q1_review.py` 390/1280 |
| Q1-4 | Recepsioni regjistron sot vizitën e rezervuar dje (data = dje) | Takimi i djeshëm mbyllet, 1 vizitë, 1 dëftesë | Lista e takimeve ishte vetëm për sot, fusha e fshehur "new" → vizitë e dytë, takimi i djeshëm mbetej "planifikuar" | Takimet sipas datës së formularit; pa listë = "auto" (merr të vetmin takim të asaj dite, pyet kur janë dy) (`apps/clinic/views.py`, `services._selected_booking`) | `test_q1_4` (dështonte para) |
| Q1-5 | Tekstet e reja të Codex në SQ/IT | Shqip/italisht | 5 tekste vetëm anglisht (banderola e pauzës, "Select an appointment." etj.) | `locale/{it,sq}/translations.py`, .po/.mo të rigjeneruara: 0 tekste pa shqip | `python locale/sq/translations.py` |
| Q1-6 | E njëjta faqe pagese (i njëjti `request_key`) dërguar sërish me shumë tjetër (butoni Prapa) | Refuzim, "hapeni sërish" | Kthente pagesën e parë dhe thoshte "Pagesa u ruajt" për shumën e re | `ledger.same_request` krahason shumën dhe valutën; `pay_visits` krahason rreshtat; `price_and_pay` shumën e paguar | `test_q1_6` (dështonte para) |
| Q1-7 | Pauzë → rinovim (dy herë) → punëtori dy herë | Asgjë për takimin që kaloi; takimi i ardhshëm konfirmim + kujtesë 24 orë, secili një herë | Kështu ishte (s'kishte provë) | — (vetëm provë) | `test_q1_7` |
| A9 (d8a4254) | Pagesa me këste, 501 + 501 për trajtim 501 + taksi 501; dy doktorë 50/50 | Doktori 501; 501/501 | 502; 500/502 (ndarja për çdo këst) | `finance.services.doctor_events` (ndarja e totalit deri atë ditë, çdo ngjarje merr diferencën), në `doctors_money` dhe `obligations.reconcile`; `applied_work` hiqet | `test_codex_a5_a12.py::test_a9_*` (dështonin para) |

**Q1 · kontrolli i Claude mbi ndryshimet e Codex (14 dhjetor 2026).** Q1-2…Q1-6 dhe A9 u riprodhuan me prova që dështuan në gjendjen e Codex (kopje e përkohshme: 6 dështuan) dhe kalojnë pas korrigjimit. Vazhdon te `DOREZIMI.md`, seksioni "Q1 · Rishikimi dhe bashkimi i Claude".

## Q1 mbyllja dhe S1 · 14 dhjetor 2026 (Claude, për kontroll nga Codex)

| ID | Roli / veprimi | Pritej | Ishte | Zgjidhja | Prova |
|---|---|---|---|---|---|
| Q1-8 | E njëjta faqe pagese, metodë tjetër | Refuzim | "U ruajt" me metodën e vjetër | `ledger.same_request(method)`, `pay_visits`, `price_and_pay` | `test_q1_closure.py` (dështonte para) |
| Q1-9 | E njëjta faqe, vizitë tjetër ose pa vizitë | Refuzim | Kthehej pagesa e vizitës A | `same_request(visit)` | po aty |
| Q1-10 | Kredi, pastaj i njëjti çelës për vizitën B (Codex) | Refuzim; riprovimi i vizitës së paguar plotësisht pranohet | Kthehej kredia | `Payment.request_visit` (finance 0020) | po aty |
| S1-1…5 | Gati me backup/hyrje në të ardhmen, hyrje para instalimit, `trial_until` që mungon, `paused` (Codex) | Jo gati | Gati | `clinic_setup.readiness` | `test_s1_onboarding.py` |
| S1-6 | Leximi i statusit krijonte rreshtin `Subscription` | Leximi s'shkruan | Shkruante (ID e ruajtur) | ID nga HMAC i `SECRET_KEY` | `test_control.py` (dështonte), `test_s1_onboarding.py` |

## Seat 1 · production check · 19 December 2026 (Claude, read-only, SSH + `manage.py shell`)

| What | Found | Needs |
|---|---|---|
| Running commit | DREAM (`dentalcrm-app`) and duka (`duka-app`): web + worker on `5bda2e9` (Redeploy 18 Dec 21:51 UTC; holds the IBAN window `5e4e484`). Operator panel: `kartela-operator:6735ecf`. Website: `26cb40c`. | Operator panel to `5bda2e9` (Claude, after this check) |
| Billing | DREAM: free pilot (not paused any more; a stored `paid_until` 2026-12-03 is overridden by the pilot), package **Pro v2 at €39.00**. duka: free pilot, Klinika v1, list price. | Owner: is €39 for DREAM's Pro intended? |
| Backups | DREAM nightly #64 and #65 OK (19 Dec 01:30–01:42 UTC, 5,339 files, **3.28 GB** media, up from 2.14 GB: the two WeTransfer ZIPs). duka nightly #3, #4 OK; its first manual #1 failed (bucket setting), #2 OK. | Watch R2/B2 size as scans arrive (~0.6 GB each) |
| Restore test | DREAM #10 OK 17 Dec (66 tables, 5,335 files; the weekly test runs Sunday). duka #1 OK 17 Dec. | Next Sunday's results |
| Reset e-mail | DREAM: `EMAIL_URL` is Gmail SMTP and the 08:00 alert reached the Owner (18 Dec), so reset mail can leave. duka: `consolemail://`, no e-mail at all (its reset page sends people to the Owner). Not sent to a test account here. | Owner: `EMAIL_URL` on duka if it should send |
| **Same device for everyone** | 195 of DREAM's last 200 logins carry the proxy's private address; `django-ipware` is not installed, so axes and the reset limit fall back to `REMOTE_ADDR`. Effect: 5 wrong passwords lock that username for 30 min **on every device** (anyone can lock reception out), the lock page wrongly says other devices are fine, and "10 resets per hour per device" is per clinic. | Code: `AXES_CLIENT_IP_CALLABLE = apps.core.middleware.client_ip` (last `X-Forwarded-For` entry, only when the sender is private), branch `claude/real-client-ip`, **Ready for review** in DOREZIMI |
| Leftover | `/tmp/kcheck.py` (the read-only check script) could not be removed inside the two web containers (owned by root, app runs as another user); it goes with the next deploy. | — |
