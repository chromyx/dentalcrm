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
