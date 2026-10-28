# Verificările de integritate

Cele șase funcții sunt disponibile în dosar → **Criminalistică**, respectiv în **Rețea de dosare**. Rulează o analiză nouă pentru componentele salariale, calendar, soldurile pe rând și amprentele de conținut. Rapoartele istorice nu sunt rescrise.

## Semnături PDF

pyHanko verifică semnătura criptografică, certificatul semnatarului, acoperirea fișierului și modificările după semnare. Rezultatul separă „integră” de „lanț de încredere valid”. Un certificat inclus de un solicitant nu devine automat certificat de încredere.

Administratorul poate configura certificatele rădăcină aprobate, în PEM/DER:

```sh
CASEGRAPH_SIGNATURE_TRUST_ROOTS=/cale/radacina1.pem:/cale/radacina2.pem
```

Fără rădăcini configurate, o semnătură poate fi criptografic integră, dar încrederea rămâne neconfirmată. Validarea nu accesează internetul, nu confirmă online revocarea și nu este validare calificată eIDAS. O salvare ulterioară permisă (de exemplu adăugarea unei semnături) este distinctă de o modificare nepermisă. Rezultatele memorate pentru fișierele existente se revalidează zilnic și la schimbarea rădăcinilor.

Semnăturile și QR-urile sunt verificate înaintea anonimizării la încărcarea unui dosar nou. Pentru fișiere anonimizate anterior acestei funcții, originalul nu poate fi recuperat: interfața cere reîncărcarea originalului. Un raport păstrat înainte de anonimizare este o verificare la primire, nu o revalidare curentă a certificatului original.

Documentație: [pyHanko](https://pyhanko.readthedocs.io/en/latest/cli-guide/validation.html).

## Solduri pe rând

Parserul păstrează soldul tipărit în coloana Sold. Verificarea folosește Decimal, rândurile aceluiași document și aceeași monedă, cu toleranță de 0,01. Arată soldul anterior + tranzacția, soldul tipărit, diferența și pagina. După o diferență, următorul calcul pornește de la soldul tipărit, pentru a localiza ruptura fără a repeta artificial aceeași alarmă.

Extrasele fără solduri pe rând rămân „date insuficiente”. Ordinea descrescătoare a datelor este inversată; o ordine amestecată rămâne neconfirmată. O citire incompletă sau o tranzacție omisă poate produce o diferență, deci se verifică originalul. Nu este un verdict automat de fals.

## Componente salariale

Sunt comparate CAS 25%, CASS 10%, impozitul de 10% din baza după contribuții și deduceri, netul și aritmetica sumelor tipărite. Calculele folosesc lei întregi și Decimal. Deducerea de bază folosește grila art. 77, venitul și salariul minim al lunii, pentru perioadele 2023–2026 explicit suportate. Sunt prevăzute numărul de persoane în întreținere, funcția de bază, vârsta din CNP și numărul de copii școlarizați pentru deducerile suplimentare.

Lipsa contextului nu înseamnă deducere zero: o deducere explicit tipărită poate fi folosită la verificarea formulei, fără a confirma dreptul legal la ea. Formula standard R06 își declară limitele. Veniturile apropiate de minim, facilitățile de 300/200 lei, bazele distincte, alte deduceri și regimurile speciale necesită verificarea contextului. Nu se aplică automat un regim standard unui caz declarat special. Diferențele sunt trimise spre verificare, nu etichetate drept fraudă.

Surse: [ANAF — deduceri și D112](https://static.anaf.ro/static/10/Anaf/legislatie/OPANAF_299_2025.pdf), [ANAF — facilitatea 2026](https://static.anaf.ro/static/3/Galati/20260123122801_suma%20neimpozabila%20in%202026.pdf), [Inspecția Muncii — salariul minim din iulie 2026](https://www.inspectiamuncii.ro/mass-media/-/asset_publisher/PVHBHFB3bupz/content/comunicat-de-presa-30-06-2026).

## Calendar

Sunt afișate operațiunile în weekend și în sărbători legale din România (calendar ortodox pentru sărbătorile mobile, interval 2023–2099). Este context informativ, fără escaladare: plățile instant funcționează 24/7, iar operațiunile intrabancare și cardurile pot apărea în zile nelucrătoare. Alte culte și zilele-punte administrative nu sunt presupuse.

Surse: [Codul muncii](https://reges.inspectiamuncii.ro/informatii-utile/codul-muncii/), [TRANSFOND — Plăți Instant](https://www.platiinstant.ro/).

## Reutilizarea documentelor

Pe lângă fișierele identice octet cu octet, rețeaua grupează conținutul textual identic după normalizarea diacriticelor și spațiilor. Sumele și identificatorii sunt păstrați. Formularele scurte/fără date suficiente nu intră în comparație. Aceasta nu compară imaginile scanate și nu este o metodă de similitudine semantică.

Același aspect de pagină și același CUI valid în cel puțin trei dosare formează o grupă „Șablon comun”, explicit informativă: este normal ca o firmă să folosească un șablon comun. Un șablon comun nu este un document personal reutilizat. Analizele vechi trebuie reluate pentru a include amprentele noi.

## QR și coduri de verificare

zxing-cpp citește QR-uri din PDF-uri text sau scanate. Pentru JSON și parametri URL recunoscuți, valorile CNP, IBAN, brut, net și cod de verificare sunt comparate cu câmpurile etichetate pe pagină. Codurile de verificare tipărite sunt afișate și separat. Un link sau un token opac este numai o referință. Linkurile nu sunt accesate automat; concordanța QR-text nu autentifică emitentul. Lipsa unui QR sau a unei semnături nu este un semnal de fals.

## Comparația timpilor

„Manual vs. agenți” pornește de la **13 minute**, un scenariu editabil pentru un dosar simplu, cu documente lizibile. Este o ipoteză de lucru, fără pretenția unui studiu de productivitate. Se pot elimina pașii neaplicabili prin valoarea 0. Durata software include apelul de analiză și cererea fișei de credit; cache-ul, datele externe simulate/memorate și verificarea umană finală sunt explicate în interfață. Nu se mai afișează un multiplicator de viteză între două mărimi care nu reprezintă același flux complet.

Pagina Eficiență și raportul pentru conducere folosesc de asemenea ipoteze reduse și le etichetează ca estimări. Calibrarea utilă este cronometrarea câtorva dosare reprezentative din echipa utilizatoare, cu aceeași definiție a începutului și sfârșitului procesului.

## Validare

`tests/test_integrity_extensions.py` construiește independent PDF-uri, QR-uri și certificate de test. Verifică semnături valide/neconfirmate, alterarea octeților semnați, adăugarea unei pagini după semnare, localizarea unei diferențe în extras, contribuții modificate, deduceri, calendar, conținut duplicat și șabloane. Certificatele de test nu sunt folosite ca rădăcini pentru documentele utilizatorului. Aceste teste nu constituie un benchmark pe documente bancare reale.

## Demonstrație gratuită a lanțului de încredere

```sh
.venv/bin/python scripts/setup_signature_demo.py --configure
```

Comanda generează local o autoritate CA fictivă și trei dosare demonstrative:

- `demo-sig-valid`: fluturaș semnat, intact, legat de rădăcina DEMO configurată.
- `demo-sig-modificat`: aceeași semnătură, dar netul a fost modificat în octeții semnați, de la 8.792 la 9.792 lei.
- `demo-sig-necunoscut`: fluturaș intact, semnat printr-o altă autoritate CA fictivă, care nu este configurată ca fiind de încredere.

Certificatul public se află în `data/synthetic/signature_demo/demo-root.pem`. Cheile private nu se salvează pe disc. Configurarea modifică numai `.env` al aplicației; nu instalează certificate în macOS sau în browser. Scriptul poate fi rulat din nou fără a regenera certificatele existente. După prima configurare se repornește serverul și se înregistrează datasetul. Verificările rulează gratuit, local, fără LLM sau servicii externe. Certificatele fictive sunt marcate explicit în interfață și nu oferă încredere documentelor reale de la bănci sau ANAF.
