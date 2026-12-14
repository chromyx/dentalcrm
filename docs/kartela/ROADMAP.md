# Kartela | Plani i përbashkët i zhvillimit

**Objektivi i përbashkët** — Një produkt i vetëm për klinikat dentare. Pronari i platformës hap dhe administron klinika të izoluara nga paneli. Çdo klinikë zgjedh si punon dhe si paguan doktorët. Të gjitha shumat mund të verifikohen nga pacienti deri te arka dhe likuidimi. DREAM është klienti pilot 001. Në dorëzim pronarit i mbeten prova e pranimit, pilotimi dhe marketingu.

[Hap 18 idetë me kërkim dhe filtra](Idete.html) në shfletues nga kopja lokale.

## Si punojmë

- Baza e planifikimit është përfundimi i gjashtë hapave të Klinika V2. Vetëm prova e shënuar në regjistrin e dorëzimit e bën një hap të verifikuar.
- Një AI shkruan në repo në një kohë. Tjetri lexon, riprodhon probleme në kopje prove, harton skenarë ose përgatit propozimin jashtë repos. Claude përfundon punën aktuale. Radha tjetër e shkrimit i takon panelit të developer-it.
- Codex punon në degë chatgpt/* nga develop i përditësuar dhe hap PR. Claude shqyrton dhe bashkon. Kur Claude shkruan, Codex kontrollon ndryshimin real dhe testet. Autori korrigjon, kontrolluesi riprovon. Asnjë ndryshim i drejtpërdrejtë në prodhim.
- Në kalimin e radhës shënojmë ID, autorin, SHA bazë/finale, skedarët, testet dhe rezultatin, vendimet e hapura, migrimin dhe kthimin pas. Kontrollo punën e pabashkuar para ndërrimit. Problemet që cenojnë historikun, izolimin ose paratë bllokojnë publikimin.
- Për çdo ndryshim vlejnë CLAUDE.md, testet në mjedis të izoluar, historiku i ndryshimeve, dokumentet private dhe EN/IT/SQ. Vetëm të dhëna sintetike në prova. Ruaj provat pa të dhëna pacientësh ose sekrete.

## Radha e punës

**Vendim i pronarit, 14 dhjetor 2026.** Pas verifikimit të K1a përditësohet vetëm faqja e izoluar e provës.
Para ridizenjimit mbyllen automatizimet e faturave të laboratorit, grafive, kujtesave dhe rrjedhave të kartelës.
Q1 mat një ditë të plotë pa rishkrim rutinë dhe provon rikuperimin. U1 është faza e fundit e zhvillimit.
Pas U1 përsëriten provat kritike, pastaj R1 kërkon miratimin e pronarit para çdo publikimi në prodhim.

| ID dhe prioriteti | Kush ndërton | Kush verifikon | Kushti i përfundimit |
|---|---|---|---|
| K0 · Klinika V2, dorëzuar për verifikim | Claude | Codex | Pacient vetëm me emër me ose pa vizitë. Takimi, vizita, trajtimi dhe pagesa kanë identitete të ndara. Pa çmim nuk prodhon faturë, borxh apo fitim. Konfirmimi me rreshta ose total të dakordësuar, falas e qëllimshme, dy doktorë, kartela dhe ndarja e një pagese në disa vizita funksionojnë bashkë. |
| P1 · Paneli i developer-it, prioriteti i parë pas K0 | Codex | Claude | Identitet platforme më vete. Pronari i DREAM nuk bëhet operator automatikisht. Inventari tregon klientin, planin, afatin, gjendjen, versionin, backup-in e fundit dhe konfigurimin në pritje ose të aplikuar. Asnjë kartelë apo financë klinike në panel. |
| P2 · Paketat dhe krijimi i klinikës | Claude | Codex | Krijo dy kopje prove, zgjidh planin që në fillim, provo një modul shtesë, rikthe standardin, ndrysho planin, provo pezullimin dhe riaktivizimin pa humbje të dhënash. |
| F1 · Burimi i përbashkët financiar | Claude | Codex | Pagesat e ndara, parapagimet, kreditë, kthimet, korrigjimet, pagesat në të njëjtën kohë dhe mbyllja ditore rakordohen me kartelën dhe raportet. |
| L1 · Kostot e klinikës | Codex | Claude | Nga vizita ose Financat shtohet një kosto me kategori dhe shumë. Fatura e furnitorit rakordon kostot ekzistuese. |
| F2 · Cilësimet e pagesës së doktorëve | Codex | Claude | Vetëm modelet e zgjedhura janë të dukshme. Provo secilin më vete, ndryshim kushtesh, kthim dhe periudhë të mbyllur. |
| F3 · Detyrimet | Claude | Codex | Sipas miratimit të pronarit, pacienti, klinika dhe doktorët dallohen si palë. Raportimi, konfirmimi, likuidimi i pjesshëm, anulimi dhe historiku rakordohen në të dyja anët. |
| K1 · Rasti klinik i plotë | Claude | Codex | Një pacient, shumë vizita. Plan trajtimi opsional me faza të propozuara, pranuara dhe realizuara. Asnjë faturim i dyfishtë. Provo importin, dublikatat, bashkimin me histori, dokumentet dhe kalendarin. |
| L2 · Nga skaneri te vizita | Claude | Codex | Me një PDF prove, kartela e saktë merr grafinë privatisht. Doktori hap kartelën nga radha dhe plotëson vizitën. Emrat e dyfishtë kalojnë në shqyrtim. |
| N1 · Kujtesa WhatsApp dhe SMS | Codex | Claude | Në simulim një takim dërgon vetëm një kujtesë për afat. Respektohen kanali, pëlqimi, ndryshimi i orarit dhe anulimi. |
| Q1 · Kontrolli para ridizenjimit | Codex | Claude | Verifikohen të gjitha hyrjet e programeve, llogaritjet, migrimet, rikthimi i backup-it dhe skenarët e tabelës së provave. Defektet riprodhohen dhe ritestohen. |
| U1 · Rrjedhat dhe pamja | Codex | Claude | Prototip sipas roleve, pastaj zbatim. Testim me telefon dhe kompjuter për secilën paketë. Ruajtja e punës funksionon edhe pas gabimit. |
| R1 · Kandidati për pilotim | Claude | Codex | Version i fiksuar, konfigurim i përsëritshëm, raport testesh, rikthim i provuar dhe udhëzues për pronarin. Publikimi bëhet me miratim. |

**Puna paralele pa konflikt.** Gjatë K0, Codex përgatit panelin dhe provat. Gjatë P1, Claude verifikon varësitë e moduleve. Gjatë P2 dhe F1, Codex përgatit rastet financiare. Gjatë F2, Claude përgatit migrimin e Detyrimeve. Gjatë F3 dhe K1, Codex harton rrjedhat reale. Q1 mbyllet përpara U1.

## P1–P2 | Paneli që përdor developer-i

Zgjero kontrollin aktual te `apps/core/control.py`, `views_control.py`, `subscription.py` dhe komandën `new_clinic`. Ruaj kopjet e izoluara. Së pari provo një operator të veçuar në mjedis prove dhe kalimin e administrimit nga DREAM. Shmang krijimin e një paneli të dytë me të njëjtat funksione.

1. **Klinikë e re** → emër, identifikues, domain, administrator, kontakt, gjuhë, valutë, plan, provë, çmim dhe module. Trego çfarë është automatike dhe çfarë bëhet ende me dorë. Provo rinisjen pas dështimit pa krijuar dy klinika.
2. **Klinika €39/muaj** → pacientë, vizita, kartelë dentare, kalendar, financa, doktorë, dokumente, kujtesa, përdorues dhe backup. **Pro €79/muaj** → shton Leads, ndjekje, preventivë, Meta, fushata, analiza, udhëtime, hotele, transferta dhe koordinim ndërkombëtar. Mbaj në përputhje emrin tregtar të faqes me emrin e planit në panel.
3. **Modulet** → trashëgo planin, aktivizo ose çaktivizo posaçërisht. Shfaq çmimin dhe varësitë para ruajtjes. Shembull prove, Klinika + Preventiva €49 me çmim manual. Preventiva punon pa Leads. Asnjë pagesë shtesë automatike.
4. **Zbatimi** → plani lejon funksionin, roli kufizon veprimin dhe klinika kufizon të dhënat. Kontrollo menutë, formularët, URL-të, eksportet, raportet, integrimet, njoftimet, detyrat e programuara dhe ato tashmë në radhë. Ulja e planit ruan historikun. Rikthimi i modulit nuk dyfishon sinkronizimin.
5. **Besueshmëria** → version i kërkuar dhe version i pranuar, përpjekje të përsëritshme pa dublikim, gjendje e fundit e verifikuar gjatë ndërprerjes, audit dhe sinjalizim kur konfigurimi nuk aplikohet. Afati i provës, pagesa, periudha e tolerancës dhe pezullimi janë të dallueshme.
6. **DREAM** → Pilot 001, Pro, €0, të gjitha modulet ekzistuese aktive. Pa rregulla të shkruara posaçërisht për emrin DREAM. Krahaso të dhënat përpara dhe pas. Pa ndërhyrje në instalimin real për këtë provë.

## F1–F3 | Paratë e klinikës dhe doktorëve

Përdor modelet ekzistuese të pagesave dhe rakordimit. Një ngjarje financiare regjistrohet vetëm një herë. Shfaq detyrimin e pacientit, arkëtimin real, kreditin e papërdorur dhe fitimin e doktorit veçmas. Para migrimit krahaso totalet historike sipas klinikës, valutës dhe doktorit. Çdo diferencë kërkon shpjegim.

**Cilësimet → Doktorët → Mënyrat e pagesës**. Pronari shënon vetëm opsionet që përdor klinika. Pa ndryshim zgjedhjesh ruhet sjellja ekzistuese.

- [ ] Përqindje e punës së arkëtuar
- [ ] Pagë fikse për periudhën
- [ ] Pagë fikse dhe përqindje
- [ ] 100% e punës së vet të arkëtuar
- [ ] Referim mes doktorëve, i kombinueshëm sipas politikës së klinikës

Për çdo doktor zgjidhet vetëm një metodë bazë për të njëjtën periudhë. Referimi është rregull shtesë. Shfaq vetëm parametrat përkatës, datën e fillimit, valutën, përqindjen dhe trajtimin e zbritjeve e laboratorit. Jep shembull me shifra para konfirmimit. Fiksja regjistrohet vetëm një herë për periudhë. Përjashto taksinë, hotelin dhe ushqimin nga puna klinike. Ndarja mes doktorëve vjen para formulës së pagesës. Kushtet e vjetra ruhen edhe kur opsioni çaktivizohet. Përcakto politikën për pagesat e vonuara dhe rimbursimet para aktivizimit.

**Vendim i miratuar për F3.** Doktori deklaron vetëm çfarë u detyrohet të tjerëve. Marrësi ose Owner konfirmon pagesën. Raportimi në pritje nuk ul detyrimin. Detyrimi i klinikës shfaqet më vete. Vetëm një konfirmim mund të prekë bilancin.

**Detyrimet** → shuma e pritshme nga pacientët, klinika më detyrohet, doktorët më detyrohen, u detyrohem doktorëve. Neto për çdo valutë dhe palë, pa përzier pritshmëritë me fitimin e arkëtuar. Filtra sipas afatit, periudhës, palës, statusit dhe valutës. Pagesat ekzistuese të vlefshme ruhen. Kompensimi pa lëvizje parash kërkon vendim të veçantë.

**Mbyllja e arkës** → hapja + hyrjet cash − daljet cash = gjendja e pritshme. Numërimi fizik, diferenca, arsyeja dhe personi përgjegjës ruhen për çdo valutë. Kartat dhe transfertat raportohen veç. Korrigjimet bëhen me veprim të kundërt të gjurmueshëm.

## L1 | Një buton “+ Kosto”

Nga vizita plotëso automatikisht pacientin, vizitën, datën dhe monedhën. Në Financat lejo kosto të përgjithshme pa pacient. Në rrjedhën e shpejtë zgjidh kategorinë, shkruaj shumën dhe ruaj. Trego qartë kush pagoi dhe a është paguar. Furnitori, foto/PDF, shënimi dhe afati janë në “Më shumë”. Kategoritë e shpejta janë laborator, grafi, ushqim, ilaçe, materiale, taksi, hotel dhe tjetër.

- Përdor Expense për pacientin ose vizitën dhe ClinicCost për shpenzimin e përgjithshëm. E njëjta kosto ka vetëm një regjistrim financiar. Përditëso importin e apps/finance/lab_bill.py. Një punë laboratori lidhet me laboratorin, pacientin, doktorin, trajtimin dhe afatin. Gjendja e punës (porositur, mbërritur, dorëzuar) është e pavarur nga gjendja e pagesës. Trego sa i detyrohemi secilit laborator sipas monedhës.
- Shembull: klinika paguan 800 Lek ushqim. Kostoja është 800 Lek. Pacienti nuk detyrohet automatikisht. Nëse zgjidhet “Shto te fatura e pacientit”, propozo shumën të redaktueshme, p.sh. 1 000 Lek, krijo një rresht të lidhur pa fitim për doktorin dhe trego diferencën 200 Lek pasi të arkëtohet. Pagesa direkte nga pacienti te furnitori nuk prek arkën e klinikës.
- Kur vjen fatura mujore PDF, paraqit rreshtat, krahaso furnitorin, numrin e faturës, referencën e punës, datën dhe shumën. Lidh kostot e regjistruara. Shto vetëm të rejat pas konfirmimit. Mos numëro edhe totalin edhe rreshtat. Nëse dokumenti nuk lexohet ose ka diferencë, kërko shqyrtim. Ruaj origjinalin privat.
- Kostoja e laboratorit i zbritet bazës së doktorit vetëm sipas marrëveshjes aktive, një herë. Për raportin e vizitës dallo çmimin, arkëtimin, kostot direkte dhe pagesën e doktorit. Mos e quaj fitim neto pa kostot e tjera.

## L2 | Skaneri → kartela → doktori

Zgjero apps/clinic/lab.py dhe punën periodike të Celery. Në Cilësimet e klinikës aktivizo laboratorin, adresat e verifikuara dhe formatin e dërgesës. Propozo kod unik kërkese pa emër në subjekt, p.sh. KT-4821-X, lidhur me porosinë dhe doktorin. Për pacient të ri pa porosi, kërko të dhënat minimale të strukturuara brenda dërgesës së autorizuar. Mos nxirr diagnoza nga PDF.

1. Merr PDF/grafinë, verifiko burimin dhe llojin, dallo faturën nga grafia. Ruaj origjinalin në hapësirën private të klinikës. Përdor identifikuesin e mesazhit dhe gjurmën e dokumentit për të parandaluar dublikatat, edhe kur emaili ridërgohet. Një gabim gjatë importit duhet të mund të riprovohet.
2. Me porosi të saktë ose identifikues të sigurt që përputhen, lidhe me pacientin. Për pacient të ri të identifikuar qartë krijo kartelë paraprake “Nga skaneri · verifiko”. Kur ka emra të njëjtë, numër familjar, të dhëna kundërthënëse apo vetëm emër, ruaje privatisht te “Për verifikim” pa e shfaqur në kartelën e gabuar.
3. Doktori caktohet nga kërkesa ose takimi i vetëm i konfirmuar. Pa lidhje të qartë, recepsioni zgjedh doktorin. Në listën “Grafi të ardhura” shfaq “Hap kartelën” dhe “Fillo vizitën”. Nëse ekziston vizita e planifikuar, përdore atë. Importi vetë nuk e përfundon vizitën, nuk faturon dhe nuk krijon borxh.
4. Ruaj burimin, kush e verifikoi, ndryshimet e lidhjes dhe mundësinë e korrigjimit. Provo me dy klinika dhe dokumente artificiale. Asnjë skedar real në shërbime të jashtme për testim.

## N1 | Kujtesat

Zgjero apps/clinic/whatsapp.py dhe tasks.py. Një ekran në Cilësime për WhatsApp përmes Meta dhe SMS me ofrues të konfigurueshëm. Ndërprerës të veçantë për takim, kontroll periodik dhe pagesë. Çaktivizuar derisa të konfigurohen dhe testohen. Zgjidh kanalin e preferuar, gjuhën, kontaktin e verifikuar, pëlqimin dhe tërheqjen e tij për çdo pacient.

- Parazgjedhje e propozuar 24 orë para takimit, kujtesë e dytë opsionale 2 orë përpara. Respekto zonën orare dhe orët e qetësisë. Shembull: “Keni takim te [klinika] më [data], në [ora]. Për ndryshime, na kontaktoni në [telefon].” Pa trajtime, diagnoza ose grafi.
- Ndryshimi i orarit zëvendëson kujtesën e vjetër. Anulimi, mbyllja e borxhit, çaktivizimi i modulit ose tërheqja e pëlqimit ndalojnë dërgimin. Kontrollo përsëri para nisjes. SMS rezervë vetëm pas dështimit të konfirmuar të WhatsApp dhe me leje për të dy kanalet.
- Një regjistër për takim, version orari dhe afat njoftimi. Dy punë njëkohësisht nuk dërgojnë dy herë. Dallo “në pritje”, “pranuar nga ofruesi”, “dorëzuar”, “dështuar” dhe “e panjohur”. Trego kostot, kufijtë dhe riprovimin. Përdor modele të miratuara për Meta. Testo me simulim, pastaj me numrin e autorizuar të provës. Pa SMS ose WhatsApp real për pacientët gjatë zhvillimit.

## Q1–R1 | Dorëzimi

- Verifiko Owner, Admin, recepsion, doktor, financë dhe operator me një matricë rolesh, përfshirë rastet kur veprimi duhet të refuzohet. Testo privatësinë e dokumenteve, skadimin e sesioneve, eksportet, kopjen rezervë dhe rikuperimin në një ambient tjetër.
- Regjistro rrugën, klikimet dhe gabimet për çdo rol. Nga kartela hap vizitë, pagesë, takim, preventiv dhe dokument pa kërkuar përsëri pacientin. Mat kohën për gjetje, regjistrim, vizitë, pagesë dhe takim. Synimet fillestare janë 3, 10, 20, 5 dhe 15 sekonda, për t’u matur me përdorues realë.
- Para pilotit provo edhe kalendarin, ndryshimin e terminit, anulimin, kujtesat, laboratorin ekzistues, importin Excel, PDF, sinkronizimin Meta dhe Google në kopje prove. Shëno çfarë mbetet pa verifikuar. Zgjerimet përtej L1, L2 dhe N1 renditen sipas rezultateve të pilotit. Inventari, rezervimet online, portali i pacientit dhe AI janë fazë e mëvonshme.
- **Paketa e pronarit** përmban versionin, llogaritë e provës të ndara sipas rolit, skenarët e pranimit dhe rezultatet, kufizimet, planin e rikthimit, mënyrën e raportimit të problemeve dhe demonstrimin me të dhëna fiktive. Asnjë sekret në dokument.
- **Pronari** provon një ditë pune në DREAM dhe kontrollon arkën. Pastaj pilotohet te një klinikë e vogël, një me disa doktorë dhe një me pacientë ndërkombëtarë. Regjistro kohën, gabimet, nevojën për Excel dhe kërkesat për ndihmë. Pas çdo raundi ekipi teknik korrigjon dhe riprovon. Marketingu përdor vetëm funksionet e provuara, çmimet e miratuara dhe demo fiktive. Çështjet fiskale dhe dokumentet ligjore ndiqen veç me profesionistët e pronarit.

## Shtesa të pronarit · 12 dhjetor 2026

K0 është dorëzuar për verifikim. P1 mbetet i pari. Këto janë propozime për provë, jo funksione të përfunduara.
Për çdo hap provo një ditë pune me të dhëna sintetike. Shëno rolin, veprimin ku ngeci, rezultatin e pritur,
atë real, zgjidhjen e përkohshme dhe provën pas korrigjimit te KONTROLLI.md.

### Para pilotit

- **P1 → P2.** Ndaj operatorin nga klinika. Në një instalim të pastër përdor emër neutral dhe lëre NIPT-in
  opsional e të fshehur kur mungon. Hiq emrin Denilda Turhani nga shembujt publikë dhe parazgjedhjet.
  Ruaj të dhënat ekzistuese dhe shabllonet fiskale të klinikës. Provo regjistrim bosh dhe përmirësim të një kopjeje.
- **P2 → K1.** Te Klinika, Sot është kalendari i vetëm me ditë/javë, doktor, karrige dhe kohëzgjatje.
  Lidhjet e vjetra hapin të njëjtën datë. Klikimi i emrit hap direkt kartelën dhe kthimi ruan orën e filtrat.
  Pesë skeda në paketën bazë — Përmbledhje, Vizita, Para, Dokumente, Detaje. Preventiva shtohet me modul,
  edhe pa Leads. Pro ruan pamjen e turizmit. Provo zhvendosje, përplasje orari dhe dy recepsionistë në të njëjtin orar.
  Kartela mban orarin zyrtar. Vlerëso Google Calendar më vonë me intervale të zëna pa emra dhe me provë konfliktesh.
- **F1 → F3.** Këstet, balanca dhe ecuria e trajtimit lidhen me vizitën. Në F2 simulo ndarjen e arkëtimit
  pas laboratorit dhe materialeve sipas marrëveshjes. Për punë 1 000 €, kosto 200 €, këst 500 €, nëse kostoja
  ndahet proporcionalisht baza është 400 €, doktori me 30% merr 120 €. Kësti tjetër zbret vetëm pjesën e mbetur.
  Provo kthim të pjesshëm, kosto të vonuar, asistent, dy doktorë dhe monedha të ndara. Pronari konfirmon formulën.
  Trego fitimin e klinikës me kostot e paplotësuara të sinjalizuara. Lidh faturën vetëm pas rakordimit.
- **L1/L2.** Furnitor → faturë me email → dokument privat në pritje → nxjerrje e numrit, valutës, shumës
  dhe rreshtave → kontroll për dublikatë sipas furnitorit e numrit → miratim → shpenzim dhe lidhje me laboratorin.
  Ridërgimi nuk poston sërish. Karantino bashkëngjitjet e dyshimta. Mbaj ngarkimin manual. Pas pilotit shqyrto
  partneritetin DEVpos me mjedis prove, anulime dhe rakordim para çdo fiskalizimi real.
- **N1a, të dyja paketat.** Simulo WhatsApp 24 orë para takimit me Po / Ndrysho orarin dhe SMS sipas pëlqimit.
  Kërkesa për ndryshim hap detyrë. Vetëm anulimi i konfirmuar liron orarin. Ofroja me afat listës së pritjes
  sipas doktorit dhe kohëzgjatjes. Vetëm një pranim fiton. Mat orët e rikuperuara nga vizitat e kryera.
- **N1b, Pro.** Preventiv i dërguar → në pritje → kontakt pas 7 e 30 ditësh → pranuar, shtyrë ose mbyllur.
  Fillo me detyra për recepsionin. Ndal kujtesat pas përgjigjes, rezervimit, refuzimit ose tërheqjes së pëlqimit.
  Mat pranimin dhe arkëtimin veçmas. Një radhë “Kërkon veprim sot” me përgjegjës dhe afat bashkon rastet.
- **Q1 → U1.** Kontroll me demo të autorizuar DentalSoft sipas listës së pronarit. Krahaso me hapa dhe kohë
  kalendarin, njoftimet, stafin (turne, mungesa, role), furnitorët, pacientët, progresin, balancat, këstet dhe fitimin.
  Regjistro boshllëqet. Pastaj pastro pamjen në telefon e PC. Përdor SVG nga Downloads/kartela logo,
  navy #0F1D2E, rozë #C4A3A3, Inter 600 si propozim. Për pritje mbi 400 ms trego progres të lehtë,
  respekto lëvizjen e reduktuar dhe ruaj formularin kur lidhja dështon.

### R1 dhe eksperimentet pas pilotit

1. **3–5 klinika.** Mat dy javë bazë dhe katër me Kartela për secilën paketë. Krahaso mungesat për 100 takime,
   orët e rimbushura, kohën deri te preventivi i miratuar, arkëtimet pas ndjekjes dhe minutat e mbylljes ditore.
   Kërko interes me shkrim dhe një rinovim me pagesë. Për grant përdor shifra të matura, kosto dhe provë eksporti.
   Kontrollo thirrjet dhe kushtet para aplikimit. Përqindjet në ide mbeten hipoteza.
2. **Demo pas U1.** Faqe e thjeshtë me çmime, dy rrugë sipas paketës dhe “Provoje për klinikën tënde”.
   Emër, gjuhë, paketë → ambient i përkohshëm vetëm me shembuj → cakto takim, mbyll vizitë, merr këst,
   shih bilancin. Pa dërgime reale. Skadim automatik dhe version i instalueshëm nga shfletuesi.
   Krahaso Meta, partnerët laboratorikë dhe rekomandimet sipas kostos për pilot me pagesë. Testo fillimisht
   një partner italishtfolës, pastaj treg të dytë pas shqyrtimit të gjuhës, privatësisë, faturimit dhe mbështetjes.
3. **Asistenti Kartela.** Fillo me rregulla, modele tekstesh dhe fjalor të klinikës. Klinika merr listën e veprimeve.
   Pro merr mesazh WhatsApp/Instagram, sinjalizon dokumentet që mungojnë dhe përkthen planin e futur nga mjeku
   në IT/DE/EN. Panoramën e shqyrton mjeku. Çmimet vijnë nga lista, hoteli dhe bileta veç. Syno draft në 5 minuta.
   Mjeku miraton përpara dërgimit. Provo 50 raste sintetike me kontroll të dhëmbëve, shumave dhe monedhave.
   Vlerëso trajnim të posaçëm vetëm nëse gabimet e përsëritura e justifikojnë, pa trajnim mbi kartela reale.
4. **QR dhe pasaporta.** Kod njëpërdorimësh me skadim → pacienti plotëson të dhënat → recepsioni verifikon
   përputhjen. Pastaj portal me markë, seri, garanci, grafi dhe kontroll të ardhshëm. Partneri jashtë vendit merr
   leje të kufizuar, të revokueshme dhe të regjistruar. Provo kod të kopjuar, akses të skaduar dhe emra të njëjtë.
   Financimi përmes abonimit të klinikës dhe shtesës Pro mbron privatësinë më mirë se reklamat te pacienti.
   Android/iOS vetëm kur përdorimi provon një nevojë që aplikacioni web i instalueshëm nuk mbulon.

### Ide për diskutim · 13 dhjetor 2026 · Kostoja dhe vendndodhja e hostimit

1. **Shqipëri.** Krahaso Hetzner + Coolify me [VPS në Tiranë](https://host.al/vps/). Verifiko çmimin në porosi,
   TVSH-në, rinovimin, kopjet rezervë dhe pagesën vjetore. Faqet shqip dhe anglisht shfaqin oferta të ndryshme.
2. **Jashtë Shqipërisë.** Për çdo treg të ri vlerëso hostimin në vendin e klinikës përkundrejt një rajoni të përbashkët.
   Kontrollo veçmas serverin, bazën e të dhënave, skedarët R2 dhe kopjet B2 para se të premtosh ruajtje vendore.
3. **Kosto për klinikë.** Ndaj pagesat e faturuara nga konsumi i muajit. Krahaso 1, 5 dhe 10 klinika në serverë
   të veçantë ose në një server me instalime të izoluara. Mat RAM, CPU, disk, vonesën, punët në sfond dhe rikthimin
   nga kopja rezervë me të dhëna sintetike. Përfshi IPv4, backup, R2, B2 dhe mirëmbajtjen.
4. **Ruajtja e skedarëve.** Ndiq GB-muaj dhe kërkesat A/B sipas [tarifave R2](https://developers.cloudflare.com/r2/pricing/).
   Vlerëso shmangien e ngarkimeve të dyfishta dhe koston e kopjeve të përkohshme pa prekur origjinalet.

5. **Prova e parë.** Krahaso CPX22 me [Hetzner CX33](https://www.hetzner.com/cloud/cost-optimized/)
   kur ka kapacitet në rajonin e kërkuar. Për të njëjtin disk 80 GB, mat kohën e gjenerimit të PDF-ve dhe
   përgjigjen me përdorues të njëkohshëm. Për Tiranën përdor [katalogun e porosisë](https://my.host.al/index.php?rp=/store/h-vps)
   për Alpha dhe Sun. Krahaso koston për 12 muaj me backup dhe rikthim të barasvlershëm.

6. **Përvoja e pilotit.** Pronari raporton se gjatë backup-it, regjistrimit të rreth 1 400 fotove me ndihmën
   e AI-së dhe punës me klientët nuk vuri re rritje të dukshme të ngarkesës. Nuk ka matje të ruajtura këtu.
   Preferenca është të mbajmë Hetzner. Krahaso edhe një instalim prove në CX23 nëse disku 40 GB mjafton
   bashkë me hapësirën për përditësime dhe rikthim. Përsërit ngarkesën me skedarë sintetikë dhe përdorues
   paralelë gjatë backup-it. Mat RAM-in maksimal, CPU-në, diskun, radhën e punëve dhe kohën e përgjigjes p95.
   Krahaso rezultatet me CPX22 përpara se të zgjedhësh planin ose numrin e klinikave për server.

Vendim i hapur. Përpara migrimit duhen krahasimi i kostos, prova e rikthimit dhe miratimi i pronarit.

## Kartela · Kushtet e pilotit për automatizimin

Vendim i pronarit, 13 dhjetor 2026. Shtojcë e planit L1, L2, Q1, U1 dhe R1. Zbatohet para pilotit. Pamja përfundimtare punohet veçmas në U1.

Pas konfigurimit të klinikës, për çdo rrjedhë normale synohen zero rishkrime dhe zero hapa për ta kaluar informacionin nga një modul në tjetrin. Çdo hap manual i mbetur duhet shënuar dhe arsyetuar në provën e pilotit.

### L1 · Laboratori → Financat

- Merr automatikisht faturën nga kanali i konfiguruar, ruaj origjinalin privatisht dhe nxirr furnitorin, numrin, datën, monedhën, rreshtat dhe totalin. Lidh porositë me referencë të saktë. Kur përputhja është e plotë dhe e verifikuar, rakordo automatikisht kostot ekzistuese dhe regjistro vetëm kostot e reja të identifikuara qartë.
- Fatura e ardhur krijon ose përditëson detyrimin ndaj laboratorit. Vetëm pagesa e konfirmuar prek arkën. Faturimi i pacientit dhe zbritjet e doktorit ndjekin rregullat e miratuara veçmas.
- Provë: punë ekzistuese 80 €, punë e re 40 €, faturë 120 € e dërguar dy herë. Pa ndërhyrje dalin dy kosto, një faturë, 120 € detyrim dhe zero dalje cash. Kur paguhet me transfertë, detyrimi bëhet zero dhe arka mbetet e pandryshuar.

### L2 · Skaneri → Kartela e pacientit

- Nga burimi i verifikuar, përdor kodin unik të porosisë brenda klinikës. Ruaj origjinalin privatisht, lidhe me pacientin dhe vizitën përkatëse, njofto doktorin dhe ofro hapjen direkt. Pa shkarkim, riemërtim ose ngarkim manual.
- Provë: dy pacientë me të njëjtin emër, dy klinika, një kod i vlefshëm. Vetëm kartela e duhur merr dokumentin një herë. Pa kod ose me të dhëna kundërthënëse, asnjë kartelë nuk ndryshon derisa stafi të verifikojë lidhjen.

### Q1 / U1 / R1 · Prova e një dite pune

- Një listë “Për verifikim” për paqartësitë. Shfaq arsyen, dokumentin burimor dhe veprimin e propozuar. Pas konfirmimit vazhdo automatikisht. Regjistro historikun dhe lejo korrigjim të gjurmueshëm.
- Në ndërprerje rrjeti riprovo pa dublikuar dokumente, kosto ose njoftime. Shfaq gabimet e pazgjidhura. Krahaso dokumentet e marra me ato të përfunduara dhe në pritje.
- Provo takimin, vizitën, dokumentet, laboratorin, pagesën, kreditin, raportin e doktorit, kujtesat dhe mbylljen e arkës në telefon e kompjuter. Mat hapat manualë dhe regjistrimet e përsëritura. Çdo kalim rutinë që kërkon kopjim ose rishkrim mbetet pengesë për pilotin.
