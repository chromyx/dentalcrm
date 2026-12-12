# Shtojca 1 — Marrëveshja për përpunimin e të dhënave personale

**DRAFT për t'u lexuar nga një jurist (PLAN_TO_SELL 5.1, 2026-12-13).** Bazuar në ligjin nr. 124/2024 "Për mbrojtjen e
të dhënave personale" dhe, për pacientët nga BE-ja, në Rregulloren (BE) 2016/679 (GDPR), neni 28. Juristi kontrollon
nenet e sakta të ligjit shqiptar që duhen cituar. Fushat në [KLLAPA] plotësohen para nënshkrimit.

---

Kjo marrëveshje është pjesë e Kushteve të përdorimit të Kartelës ndërmjet **[EMRI I KLINIKËS]** ("Klinika",
**kontrolluesi**) dhe **Denilda Turhani**, NIPT M11524019A ("Kartela", **përpunuesi**).

## 1. Çfarë përpunohet

| | |
|---|---|
| **Qëllimi** | Vetëm ofrimi i programit Kartela për Klinikën: ruajtja, shfaqja, printimi dhe eksporti i të dhënave që Klinika fut; kopjet rezervë; mbështetja. |
| **Personat** | Pacientët e Klinikës dhe kontaktet e mundshme (leads); stafi dhe doktorët e Klinikës që përdorin programin. |
| **Të dhënat** | Emri, telefoni, e-maili, adresa, datëlindja, kombësia; historia mjekësore (alergji, ilaçe, sëmundje), trajtimet sipas dhëmbit, shënimet klinike, fotot dhe radiografitë, pëlqimet e nënshkruara; preventivat, pagesat dhe borxhet; takimet; për stafin: emri i përdoruesit dhe historia e veprimeve. |
| **Kategori të veçanta** | Po: **të dhëna shëndetësore**. |
| **Kohëzgjatja** | Sa zgjat kontrata, plus 30 ditët e pikës 8.2 të Kushteve. |

## 2. Detyrimet e Kartelës

Kartela:

1. i përpunon të dhënat **vetëm me udhëzimet e Klinikës**, që janë: këto kushte dhe ajo që Klinika bën në program.
   Nëse një udhëzim i duket i paligjshëm, e njofton Klinikën;
2. nuk i përdor të dhënat për qëllimet e veta dhe nuk ia jep askujt, përveç nënpërpunuesve të pikës 4 ose kur e
   kërkon ligji (në këtë rast e njofton Klinikën, kur ligji e lejon);
3. siguron që çdo person i Kartelës që ka qasje në to ka detyrim konfidencialiteti;
4. merr masat e sigurisë të pikës 3;
5. ndihmon Klinikën t'u përgjigjet kërkesave të pacientëve (qasje, korrigjim, kufizim, fshirje, transferim), kryesisht
   me mjetet që ka programi (eksporti i kartelës së pacientit, korrigjimi, arkivimi);
6. ndihmon Klinikën me vlerësimet e ndikimit dhe me pyetjet e Komisionerit për të Drejtën e Informimit dhe Mbrojtjen
   e të Dhënave Personale;
7. në fund të kontratës i fshin ose ia kthen të dhënat Klinikës (pika 8.2 e Kushteve);
8. i jep Klinikës informacionin e nevojshëm për të treguar se këto detyrime respektohen, dhe lejon një kontroll të
   arsyeshëm, të njoftuar 30 ditë përpara, një herë në vit.

## 3. Masat e sigurisë (ato që Kartela ka sot)

- **Ndarje:** çdo klinikë ka bazën e vet të të dhënave, hapësirën e vet për skedarët dhe kopjet e veta rezervë.
- **Hyrja:** çdo faqe kërkon hyrje; bllokim pas 5 fjalëkalimeve të gabuara; seanca mbyllet pas mosveprimi; role
  (Pronar, Administrator, Staf) me të drejta të ndryshme; kode personale për paratë e doktorëve.
- **Transmetimi:** vetëm HTTPS; skedarët privatë nuk kanë kurrë adresë publike, lidhjet e drejtpërdrejta skadojnë pas
  5 minutash.
- **Kodimi:** kopjet rezervë të koduara me çelësin e Klinikës; çelësat e shërbimeve të lidhura (Meta, Google, etj.) të
  koduar në bazën e të dhënave.
- **Gjurmueshmëria:** historia e çdo ndryshimi, hyrjeje dhe daljeje, që nuk mund të ndryshohet; fjalëkalimet dhe
  çelësat nuk shkruhen kurrë në të.
- **Vazhdimësia:** kopje rezervë çdo natë (14 ditë) dhe çdo muaj (12 muaj) te një kompani tjetër; rikthim i provuar
  automatikisht çdo javë; e-mail paralajmërues kur një kopje ose lidhje dështon.
- **Serveri:** vetëm portat e nevojshme të hapura, hyrje administrative vetëm me çelës SSH, përditësime të rregullta.
- **Mbështetja:** Kartela ka qasje teknike në kopje; e përdor vetëm për mbështetje, riparime dhe rikthime, dhe për
  sa më pak të dhëna që të jetë e mundur.

## 4. Nënpërpunuesit

Klinika jep leje të përgjithshme për nënpërpunuesit më poshtë. Për një nënpërpunues të ri, Kartela e njofton Klinikën
**30 ditë** përpara; Klinika mund të kundërshtojë dhe, nëse nuk gjendet zgjidhje, ta mbyllë kontratën pa penalitet.

| Nënpërpunuesi | Çfarë bën | Ku |
|---|---|---|
| Hetzner Online GmbH | Serveri ku punon programi dhe baza e të dhënave | Gjermani (BE) |
| Cloudflare, Inc. (R2) | Ruajtja e fotove, radiografive dhe dokumenteve (private) | BE (juridiksioni EU) |
| Backblaze, Inc. (B2) | Ruajtja e kopjeve rezervë **të koduara** (Backblaze nuk mund t'i lexojë) | BE (EU Central) |
| [Ofruesi i e-mailit, p.sh. Google] | Dërgimi i e-maileve paralajmëruese te Pronari dhe i shënimeve për Kartelën | [—] |

**Vetëm nëse Klinika i lidh vetë** (ajo është kontrolluesi i këtyre lidhjeve):

| Shërbimi | Çfarë dërgohet |
|---|---|
| Google Calendar | Takimet; si parazgjedhje vetëm inicialet e pacientit dhe trajtimi (pa telefon, shënime, çmime) |
| Meta (Facebook/Instagram) | Programi vetëm **lexon** kontaktet nga formularët e reklamave të Klinikës |
| Meta WhatsApp Cloud API | Kujtesat për kontroll ose pagesë, te numri i pacientit |

Kartela nuk transferon të dhëna jashtë BE-së/Shqipërisë, përveç atyre që lidhjet e mësipërme mund të bëjnë sipas
kushteve të tyre, të cilat Klinika i pranon kur i lidh.

## 5. Shënimet për Kartelën dhe mbështetja

Një "Shënim për Kartelën" ruhet në kopjen e Klinikës dhe i dërgohet Kartelës me e-mail, me emrin e përdoruesit dhe
faqen. Formulari kërkon të mos shkruhen të dhëna shëndetësore; Klinika e udhëzon stafin për këtë.

## 6. Kontrolli i pagesës dhe shëndetit të kopjes

Faqja e kontrollit e Kartelës merr nga çdo kopje **vetëm** shifra dhe data (sa kartela, vizita, fatura dhe hyrje në
javë; hyrja e fundit; gjendja e kopjeve rezervë dhe e lidhjeve; data deri kur është paguar), **pa emra dhe pa të dhëna
të pacientëve**, me një çelës të veçantë për çdo kopje.

## 7. Cenimi i të dhënave

7.1. Kartela e njofton Klinikën **pa vonesë, dhe jo më vonë se 48 orë** pasi merr dijeni për një cenim të sigurisë
që prek të dhënat e Klinikës, që Klinika të mund të njoftojë Komisionerin (dhe kur duhet pacientët) brenda afateve
ligjore.

7.2. Njoftimi përmban: çfarë ndodhi, cilat të dhëna dhe sa persona preken (aq sa dihet), pasojat e mundshme, çfarë
është bërë dhe çfarë do të bëhet, dhe kontaktin e Kartelës për këtë çështje.

## 8. Kontaktet

| Për Kartelën | Për Klinikën |
|---|---|
| Denilda Turhani, +355 68 303 3333, [E-MAILI] | [EMRI], [TELEFONI], [E-MAILI] |

Bërë në [VENDI], më [DATA].

| Për Kartelën (përpunuesi) | Për Klinikën (kontrolluesi) |
|---|---|
| Nënshkrimi: | Nënshkrimi: |
