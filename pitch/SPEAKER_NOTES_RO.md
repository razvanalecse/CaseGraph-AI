# CaseGraph AI — Pitch · note pentru prezentator (română)

## 1. CaseGraph AI

Bună ziua, suntem echipa Profit of the Prompt, iar proiectul nostru se numește CaseGraph AI. Am construit o echipă de agenți AI care verifică un dosar de credit în câteva secunde. Agenții citesc documentele clientului, aplică regulile băncii, explică fiecare diferență și îi cer clientului doar ce lipsește cu adevărat. Principiul nostru are trei părți: AI-ul propune, codul verifică, iar analistul decide. Toate datele din demo sunt sintetice.

## 2. Analysts spend their day copying and comparing documents

Problema: un dosar de credit are cinci sau mai multe documente pentru fiecare persoană: buletin, adeverință, fluturași, extras, contracte. Toate trebuie să spună aceeași poveste. Când adeverința spune 8.500 și extrasul 5.200, analistul trebuie să afle dacă e fraudă sau doar un salariu plătit în două tranșe. Azi datele se copiază de mână, fiecare diferență se verifică manual, clientul primește mai multe mailuri, iar un document editat se prinde doar din noroc.

## 3. From a pile of PDFs to a decision-ready file

Soluția noastră transformă un teanc de PDF-uri într-un dosar pregătit pentru decizie. Intră documentele, scanate sau digitale, chiar și din email. Aplicația alege regulile după produs, etapă și fiecare persoană din dosar, iar fiecare regulă își citează sursa publică. Agenții citesc, compară, investighează diferențele și verifică autenticitatea. La final, dosarul are una din trei rute: fără probleme, cerere de documente sau revizuire umană, mereu cu dovezile atașate. Nimic nu aprobă sau respinge creditul automat.

## 4. Minutes of manual work, done in seconds

Aici e câștigul principal: viteza. Un dosar înseamnă cam 13 minute de muncă manuală repetitivă, după estimarea noastră pas cu pas: deschizi și sortezi documentele, copiezi datele, compari venitul, cauți salariul în extras, verifici datoriile, sancțiunile și angajatorul, scrii cererea către client. Agenții fac toți acești pași în aproximativ două secunde, fiecare cu dovada lui. Analistul vede doar ce a rămas deschis. Estimarea manuală se poate ajusta în aplicație, în pagina Manual vs. agenți, unde se vede și cursa în timp real.

## 5. Each agent has one job, a coordinator runs the case

Echipa de agenți. Coordonatorul conduce dosarul: după fiecare rezultat decide pasul următor și spune de ce. Agentul de citire extrage fiecare câmp și ține minte de unde din pagină l-a luat. Investigatorul caută explicația unei diferențe, de exemplu salariul în tranșe sau brut față de net. Criticul respinge orice explicație pe care documentele nu o dovedesc. Raportorul scrie rezumatul pentru analist, cu sursa fiecărei afirmații. Agenții folosesc instrumente sigure: potrivirea identității, verificările între documente, analiza extrasului, gradul de îndatorare după limitele BNR, lista de sancțiuni UE și ANAF.

## 6. The agents are free to decide, never free to invent

Cum ținem AI-ul cinstit: agenții sunt liberi să decidă, dar nu să inventeze. Fiecare pas citează faptele pe care se bazează, iar codul le verifică; o afirmație falsă blochează pasul. Un instrument rulează doar când are datele de intrare, iar dosarul nu se poate închide înainte de verificările obligatorii. Totul se vede în Arena: dosarul trece de la un agent la altul și lista de verificări se bifează live. Același agent merge pe trei motoare: Claude, pentru raționament puternic, cu plafon de buget; un model local gratuit prin Ollama, care rulează în bancă; și doar reguli, instant, folosit și când AI-ul nu răspunde. Pe toate trei, ruta finală a fost aceeași.

## 7. The checklist adapts to the product and the people

Validarea pe cerințe. Lista de documente se adaptează la produs și la oameni. La creditul de nevoi personale verificăm identitatea, angajatorul, salariul declarat față de fluturaș și față de ce intră în cont, plus gradul de îndatorare după limitele BNR. La refinanțare grupăm fiecare credit după contract: sold, IBAN, cât de vechi e adresa de sold. La ipotecar comparăm documentele imobilului câmp cu câmp: număr cadastral, adresă, proprietar. La codebitori, documentele sunt atribuite după CNP, iar fiecare persoană e întrebată doar de ale ei. Fiecare cerință are una din cinci stări și își citează sursa.

## 8. A page for every person in the process

Aplicația are câte o pagină pentru fiecare om din proces. Clientul vede ce mai trebuie, încarcă documentele, urmărește stadiul dosarului și întreabă asistentul. Operatorul primește dosarele cu ruta propusă, vede constatările și dovezile, rulează agenții și trimite cererea către client. Supervizorul împarte coada de dosare, urmărește monitorizarea, jurnalul de audit și raportul zilnic. Administratorul gestionează utilizatorii, plafonul de buget pentru AI, cheile API și webhook-urile către sistemele băncii. Toate paginile merg și pe telefon.

## 9. One entrance for everyone

Pagina de logare. Aceeași intrare pentru angajații băncii și pentru clienți. După logare, fiecare vede doar ce îi permite rolul: client, operator, supervizor sau administrator. Fiecare logare intră în jurnalul de audit.

## 10. The client always knows where the file stands

Portalul clientului. Clientul vede în patru pași simpli unde e dosarul, ce mai are de trimis și ce documente au fost deja acceptate. Are un istoric al tot ce s-a întâmplat și un asistent pentru întrebări. Aici, după un singur document încărcat, două întrebări deschise au devenit zero.

## 11. The analyst starts the day with the work already sorted

Pagina operatorului. Analistul începe ziua cu munca deja sortată: următorul dosar recomandat, cu motivul și termenul; documentele primite de la clienți; și cât au lucrat deja agenții: câmpuri citite, cereri redactate automat.

## 12. Every case explained in one sentence, with the evidence

Un dosar deschis de operator. Aplicația spune într-o frază ce s-a găsit: salariul a fost mărit cu 25% peste un dreptunghi alb, iar suma originală de sub el, 9.126, a fost recuperată. Pasul următor e scris clar, iar dosarul cu dovezi e la un click.

## 13. The supervisor sees the whole team at a glance

Pagina supervizorului. Vede toată echipa dintr-o privire: câte dosare are fiecare analist și cine e în urmă; dosarele pe stări: întârziate, nealocate, în lucru, în așteptarea clientului. Poate trage un dosar pe un analist sau poate aloca automat. Tot el are jurnalul de audit, monitorizarea și pachetul AI Act.

## 14. The bank changes the rules without changing the code

Pagina administratorului. Banca schimbă regulile fără să schimbe codul: toleranțele, vechimea maximă a documentelor și termenele se aplică imediat. Tot aici e plafonul de cost pentru AI-ul plătit, plus utilizatorii, cheile API și webhook-urile către sistemele băncii.

## 15. One request, one upload, the file re-checks itself

Drumul cu clientul. Planificatorul alege documentul care lămurește cele mai multe întrebări și scrie o singură cerere, pe înțelesul clientului, pe persoană și pe credit. Clientul încarcă documentul în portal, fără coduri interne, iar asistentul răspunde la întrebări ca „cât mai durează?” sau „ce lipsește?”. Documentul nou e analizat imediat, iar istoricul arată ce document a lămurit fiecare verificare. În demo-ul Live Room vedeți analistul și clientul unul lângă altul: după un singur document, dosarul trece de la două întrebări deschise la zero.

## 16. It catches fraud, and it doesn’t cry wolf

Excepții și anomalii. Criminalistica PDF găsește dreptunghiuri albe, text suprapus și fonturi străine, și recuperează suma originală ascunsă dedesubt. Diferențele legitime, cum ar fi salariul în două tranșe, brutul pe adeverință, luna cu bonus sau valuta, sunt testate numeric înainte de orice alarmă. Aplicația caută și legături în tot portofoliul: același cont sau același fluturaș la mai mulți solicitanți, plus verificarea pe lista de sancțiuni UE. Și rezistă când ceva merge prost: fișier deteriorat, registru indisponibil, AI căzut, instrucțiuni ascunse într-un PDF. Toate șase situațiile rulează live în aplicație.

## 17. Built for a bank’s rules, not around them

Încredere și conformitate. Dosarul cu dovezi leagă fiecare cifră de decupajul din pagina originală, iar un document modificat după analiză e refuzat. Datele sunt anonimizate înainte de orice, documentele originale nu ajung la un AI extern, iar totul poate rula în bancă. Analistul decide fiecare dosar, conform articolului 22 din GDPR; avem jurnal de audit care nu poate fi modificat și un pachet de pregătire pentru AI Act, generat din sistemul live.

## 18. More than a checker: a full working back office

Ce avem în plus față de ce s-a cerut. Arena agenților, în care vedeți dosarul trecând de la un agent la altul, cu lista bifându-se live. Live Room, cu analistul și clientul unul lângă altul. Aceiași agenți pe un model AI gratuit, local, prin Ollama. „Întreabă portofoliul”: întrebări în limbaj natural despre toate dosarele. Automatizări: mailurile cu documente ajung singure în dosarul potrivit, dosarele vechi se reverifică, iar șeful primește raportul zilnic. O cursă live manual contra agenți, cu calculator de economii. Șase situații neprevăzute care rulează live. Pachetul pentru AI Act și fișa modelului. Și totul merge pe telefon.

## 19. Measured on cases it never saw, and on real documents

Totul e testat, nu promis. 179 din 179 de documente editate prinse, cu zero alarme false pe fișierele curate. 91% din câmpuri citite corect pe rapoarte financiare reale, publice, pe care nu le-am văzut în dezvoltare. Și aceeași rută finală pe Claude, pe trei modele locale și pe reguli. O singură comandă, make verify, reface toate testele și benchmark-urile și verifică fiecare cifră, fără cheie API. Spunem și limita: majoritatea cazurilor de test sunt sintetice.

## 20. Faster files, fewer round trips, almost no cost

Ce câștigă banca. Analiștii judecă excepțiile în loc să copieze date, cu aceleași reguli de fiecare dată. Clienții primesc o singură cerere clară, un portal și un asistent, și un răspuns mai repede. Costul e de aproximativ trei cenți pe dosar cu Claude și zero pe un model local sau pe reguli. Adopția are trei pași: instalare în bancă cu Docker, conectare prin API și webhooks la sistemele existente, apoi un pilot în umbră, în paralel cu procesul actual.

## 21. Ready to run in a bank, and cheap to keep running

Cât de fezabil și sustenabil e totul. Fezabil azi: folosim o tehnologie standard, Python, FastAPI și React, livrată ca o singură imagine Docker care rulează în bancă. Merge pe un laptop; regulile nu au nevoie de placă video. Se conectează prin API și webhook-uri semnate. Și se adoptă treptat: întâi un pilot în umbră, cu analistul la conducere. Sustenabil în timp: regulile și limitele, de exemplu cele BNR, stau într-un singur fișier de configurare, fiecare cu sursa ei, deci o schimbare de regulament nu înseamnă cod nou. Nu depindem de un singur furnizor de AI. Nu antrenăm modele, deci nu avem ce reantrena. Costul are un plafon fix și e zero local. Iar make verify și CI-ul prind regresiile înainte de livrare; a prins deja una reală, la salariile în euro.

## 22. Seconds, not minutes. Proof, not guesses.

Pe scurt: secunde, nu minute; dovezi, nu presupuneri. Pasul următor pe care îl propunem e un pilot în umbră pe dosare anonimizate ale băncii, în care măsurăm acuratețea, alarmele false și timpul de procesare. Acum vă arătăm aplicația live. Mulțumim.
