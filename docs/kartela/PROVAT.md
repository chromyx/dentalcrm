# Kartela | Provat e pranimit

Në çdo provë regjistro degën, SHA, datën, rezultatin e vëzhguar, kontrolluesin dhe provën. “Pritet” është kriter, jo pretendim se testi kaloi. Përdor vetëm kopje të izoluara me pacientë fiktivë. Testet me pagesa përdorin shuma dhjetore dhe kontrollojnë bazën e të dhënave, raportet dhe historikun, jo vetëm ekranin.

| ID | Veprimi | Pritet |
|---|---|---|
| K01 | Krijo pacientin Arta vetëm me emër, pa hapur vizitë | 1 kartelë, 0 vizita, 0 fatura. |
| K02 | Shto vizitë me një trajtim 2 000 ALL dhe një bosh | Vetëm punë e regjistruar, status në pritje, as të ardhura as detyrim. Çmimi i listës mbetet sugjerim. |
| K03 | Konfirmo më vonë totalin 10 000 ALL, arkëto 3 000 sot | 7 000 ALL të mbetura, 3 000 ALL në arkën e sotme. Data e trajtimit nuk ndryshon. |
| K04 | Përsërit të njëjtën kërkesë pagese pas humbjes së përgjigjes | Vetëm një pagesë 3 000. Dy pagesa reale me shuma të njëjta dhe identitete të ndryshme lejohen brenda borxhit. |
| K05 | Vendos 4 999,50 ALL, vlerë negative, mbi subtotal, falas dhe çmim bosh | Shumat e pavlefshme refuzohen. Falas kërkon konfirmim. Bosh mbetet në pritje. |
| K06 | Dy borxhe 7 000 dhe 5 000 ALL. Shpërnda 9 000 si 7 000 dhe 2 000 | Mbeten 0 dhe 3 000. Dështimi i një rreshti nuk ruan gjysmën e pagesës. |
| K07 | Vizitë nga preventivi 600 EUR në dy pjesë të barabarta, pa trajtime të shkruara | Pjesa 300 EUR nuk shfaqet si 0 e paguar. Preventiva vetë nuk është arkëtim. |
| K08 | Krahaso kopjen para/pas migrimit për vizita historike 0, me çmim, të planifikuara, të arkivuara dhe nga preventivi | Ruaj ID, bilanc, monedhë, dokumente, shumat e ngrira dhe historikun. Asnjë 0 historike nuk shpallet falas automatikisht. |
| P01 | Operator i veçuar, pronar klinike, doktor, recepsion dhe financë në dy klinika prove | Vetëm operatori ndryshon planin. Pa lexim të pacientëve nga paneli. Asnjë transferim ndërmjet klinikave. |
| P02 | Klinika €39 + Preventiva, pa Leads, çmim manual €49. Pro €79 → Klinika → Pro | Mbeten modulet e zgjedhura dhe historiku. Bllokohen raportet, detyrat në pritje dhe eksportet e moduleve të fikura. |
| P03 | Ndërprit lidhjen gjatë ruajtjes, dërgo një version të vjetër dhe riprovo | Trego në pritje derisa kopja ta konfirmojë. Pa kthim te konfigurimi i vjetër ose krijim të dyfishtë. |
| P04 | Provo afatin, tolerancën, pezullimin, riaktivizimin dhe Pilot 001 | Sillen sipas konfigurimit pa ndryshuar të dhënat. DREAM Pro €0 ruan modulet. |
| F01 | Dy doktorë 60/40, trajtime 10 000 ALL + taksi 2 000, paguar plotësisht | 6 000 dhe 4 000 për punën, 2 000 për klinikën. Provo edhe pagesë të pjesshme dhe kthim. |
| F02 | Dy doktorë në pjesë të barabarta ndajnë 0,01 EUR, pastaj 1 ALL | Asnjë cent i humbur dhe asnjë fraksion Leku. Përcakto rregull të qëndrueshëm për mbetjen dhe kthe pikërisht pjesët origjinale në rimbursim. |
| F03 | Parapagim 200 EUR, përdor 150 dhe kthe 50 | Kredit 0, arkëtim neto 150, pa të ardhur të dytë kur përdoret krediti. |
| F04 | Hape arkën me 10 000 ALL, cash +85 000, kartë +32 000, cash −12 000, numëro 82 500 | Priten 83 000 cash, diferenca −500, karta veç. Korrigjimi ruan gjurmën e origjinalit. |
| F05 | Për 10 000 ALL punë të arkëtuar provo 30%, fikse 20 000, fikse + 30% dhe 100% | Shumat për një periudhë me vetëm këtë arkëtim janë 3 000, 20 000, 23 000, 10 000. Fiksja nuk përsëritet me çdo vizitë. |
| F06 | 10 000 ALL punë, 2 000 laborator dhe 30% | 3 000 pa zbritje laboratori ose 2 400 kur aktivizohet. Ndryshimi i kontratës nuk prek muajt e mbyllur. |
| F07 | A detyrohet 10 000 ndaj B dhe B 7 000 ndaj A. A raporton pagesë 3 000 | Neto 3 000 deri në konfirmim, pastaj 0. Të dy detyrimet ruhen në histori. Arka e klinikës nuk ndryshon. |
| L01 | Ushqim 800 Lek dhe ilaçe 400 Lek të paguara nga klinika | Kosto 1 200, borxh pacienti 0 derisa të faturohet shprehimisht. Shtesa nuk është punë e doktorit. |
| L02 | Fatura laboratorike ka një punë të regjistruar 4 000 dhe një të re 6 000. Ngarkoje dy herë | Pas verifikimit kosto totale 10 000, shtesë vetëm 6 000. Asnjë kopje e dytë. |
| L03 | PDF me kod të vlefshëm për pacient ekzistues dhe doktor të caktuar. Ridërgo dokumentin me email të ri | Një grafi private në kartelën e saktë, një njoftim i brendshëm, asnjë vizitë e përfunduar automatikisht. |
| L04 | Pacient i ri i identifikuar qartë, pastaj dy raste me të njëjtin emër ose emër dhe telefon në konflikt | Kartelë paraprake vetëm në rastin e qartë. Në rastet e paqarta grafia ruhet për verifikim, pa lidhje të gabuar. |
| L05 | Laboratori dërgon faturë mujore, dokument të palexueshëm ose mesazh pa bashkëngjitje | Nuk krijohet pacient nga subjekti i faturës. Shfaqet kërkesë për kontroll dhe mundësi riprovimi. |
| N01 | Takim nesër, dy procese kujtesash njëkohësisht, pastaj ndrysho orarin dhe anulo | Vetëm një dërgim për afat dhe version. Orari i vjetër dhe takimi i anuluar nuk dërgojnë më. |
| N02 | Tërhiq pëlqimin, simulo dështim WhatsApp ose përgjigje të paqartë | Asnjë dërgim pa leje. SMS vetëm për dështim të konfirmuar dhe pëlqim SMS. Pa mesazh të dytë kur rezultati nuk dihet. |
| U01 | Provo 390 dhe 1280 px në SQ/EN/IT për klinikën e vogël dhe Pro | Asnjë buton i paarritshëm, asnjë modul bosh, asnjë humbje e të dhënave pas gabimit. |
| R01 | Rikthe kopjen rezervë në një ambient bosh me dërgesat e jashtme të çaktivizuara | Krahaso numrin e pacientëve, dokumentet private, pagesat dhe bilancet sipas valutës. Regjistro kohën dhe planin e kthimit. |

**Dalja në pilot** kërkon raportin e testeve të versionit konkret, rezultatet e mësipërme, kontrollin e roleve, rikthimin e provuar dhe asnjë problem të hapur që rrezikon pacientët, të dhënat ose paratë. Një kalim i testeve të automatizuara nuk e zëvendëson pranimin e pronarit.

## P2 · Skenarët e varësive nga rishikimi me Claude

1. Krijo Klinikën A me paketën bazë dhe B me Pro. Një takim dhe një vizitë pa çmim për secilën.
   Veprimi në A lë identike datat, radhën dhe konfigurimin e B.
2. Shto Preventiva në A pa Leads. Nga kartela krijo preventiv dhe PDF. Verifiko që raportet e Leads,
   eksportet dhe detyrat e Meta mbeten të mbyllura. Ktheje te plani bazë.
3. Në B regjistro një kontakt, preventiv, rezervim, pagesë në dy valuta dhe një detyrë të planifikuar.
   Para uljes së planit shfaq ndikimin. Regjistro një konfirmim me autor, kohë dhe version.
4. Pro → Klinika → Pro. Krahaso numrat e objekteve, dokumentet me lejet e tyre, afatin e abonimit,
   kurset historike dhe totalet sipas valutës. Gjatë kufizimit detyrat e vjetra nuk dërgojnë mesazhe.
   Pas rikthimit asnjë dublikatë. Radha dhe pagesat punojnë edhe gjatë pritjes.
5. Konfirmimi i njeriut dhe përgjigjja teknike e instalimit janë dy ngjarje të ndara.
   Ndërprit lidhjen, ridërgo, kthe përgjigje të vjetër, pastaj versionin e saktë dy herë.
   Vetëm i fundit shënohet i zbatuar, një herë. Njoftimi i versionit shfaqet vetëm një herë.
