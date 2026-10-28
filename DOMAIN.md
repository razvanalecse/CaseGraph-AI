# Harta domeniului

Ce verifică CaseGraph AI într-un dosar de credit pentru persoane fizice, de unde vine fiecare verificare și ce excepții legitime recunoaște. Trimiterile la lege arată **de unde vine cerința**. Nu sunt o opinie juridică: pragurile și cotele stau în `config/default.yaml` și trebuie confirmate de departamentul juridic și de conformitate al băncii înainte de folosirea reală.

## Cadrul

| Sursă | Ce cere | Unde apare în sistem |
|---|---|---|
| **BNR, Regulamentul nr. 17/2012** privind unele condiții de creditare (cu modificările ulterioare) | gradul de îndatorare (DSTI) plafonat: 40% pentru credite în lei, 20% în valută, plafon mai mare pentru prima locuință; venitul trebuie documentat | `adjacent.eligibility`, unealta *Grad de îndatorare* a coordonatorului, reguli R05–R07 și R15 |
| **Codul fiscal** (Legea 227/2015): CAS, CASS, impozitul pe venit, deducerea personală (art. 77) | netul rezultă din brut după contribuții (25% + 10%) și impozit (10%); deducerea depinde de salariul minim + 2.000 lei, de numărul de persoane în întreținere și de vârstă | `romania.payroll_breakdown`, `integrity.payroll_check`, R06 |
| **Hotărârile de Guvern** privind salariul minim brut pe țară | pragul pentru deducerea personală | `integrity.minimum_wage` (tabel pe perioade; o perioadă neacoperită nu e ghicită) |
| **Codul muncii** (Legea 53/2003) | contract individual de muncă, plata salariului cel puțin lunar, acte adiționale la modificarea salariului | R07–R09, explicația *mărire documentată* |
| **Legea 129/2019** (prevenirea spălării banilor) și **Regulamentul BNR 2/2019** | cunoașterea clientului: identificare, verificarea actului de identitate | R01, R02, R10, verificarea în lista de sancțiuni UE |
| **Regulamentele UE de sancțiuni** (lista consolidată) | interdicția de a pune fonduri la dispoziția persoanelor listate | unealta *Sancțiuni UE* (`adjacent.screen`) |
| **GDPR**, art. 5, 17, 22 | minimizarea și limitarea stocării; dreptul la ștergere; fără decizie exclusiv automată cu efect juridic | anonimizare locală, poarta de confidențialitate, ștergere cu certificat, traseu propus doar pentru analist |
| **AI Act** (Regulamentul UE 2024/1689), Anexa III pct. 5 lit. (b) | evaluarea bonității persoanelor fizice e un sistem cu **risc ridicat**: gestionarea riscului, jurnalizare, supraveghere umană, monitorizare după punerea în funcțiune | `#/compliance` articol cu articol, jurnal de audit SHA-256, `monitoring.py` (art. 72) |
| **Standardele de identificatori**: CNP (cifră de control), CUI (cifră de control), IBAN (ISO 13616, mod 97) | un identificator citit greșit nu trebuie să lege două persoane | `romania.py`; un identificator invalid nu creează nicio legătură |

## Documentele necesare, pe produs, etapă și participant

Lista de documente nu e fixă. Profilul dosarului (produs, etapă, titular și codebitori, tipul venitului fiecăruia) alege cerințele din `config/requirements.yaml`. Ele sunt transcrise neutru dintr-o listă publică de documente pentru credite garantate a unei bănci comerciale din România (consultată la 28.10.2026) și dintr-o pagină publică de produs. Fiecare cerință are sursa ei și trebuie confirmată cu banca înainte de folosirea reală.

| Grup | Cerințe | Pentru cine |
|---|---|---|
| Identitate | act de identitate valabil; convenție matrimonială (dacă există) | fiecare participant; titularul |
| Venit din salariu | adeverință de cel mult 30 de zile **sau** acord ANAF; venitul anului precedent; fluturaș și extras (recomandate, pentru verificările încrucișate) | fiecare salariat |
| Pensie | talonul din luna curentă sau precedentă **sau** extras cu încasarea; decizia de pensionare | fiecare pensionar |
| Activități independente, chirii | declarația unică, registrul de încasări; contractul de închiriere înregistrat | după tipul venitului |
| Refinanțare | contractul de credit sau adresa de refinanțare (IBAN de rambursare, titular, contract, creditor); soldul la zi de cel mult 30 de zile | dosarul |
| Ipotecar, achiziție | antecontract; la aprobarea finală: extras CF de cel mult 30 de zile, documentație cadastrală, certificat energetic | dosarul |

Fiecare cerință primește, pentru fiecare persoană, una dintre stările *îndeplinită*, *lipsă*, *incompletă* (lipsește un câmp, documentul e prea vechi sau expirat, ori verificările încrucișate îl găsesc incomplet), *necesită confirmare* (un document pe care parserul nu îl poate clasifica încă, sau unul al cărui proprietar e ambiguu) și *neaplicabilă*.

**Titular și codebitori.** Fiecare act de identitate cu alt CNP aduce o persoană. Documentele sunt atribuite după CNP, apoi după nume, în orice ordine a cuvintelor. Un document care nu poate fi atribuit sigur nu e dat nimănui automat. Documentele codebitorului sunt scoase din verificările titularului, ca veniturile unor persoane diferite să nu fie combinate. Dosarul demo `c01-00-m` arată un titular complet și un codebitor căruia îi lipsesc fluturașul și extrasul.

**Refinanțare.** Contractele de credit și adresele de refinanțare (adeverințele de sold) sunt recunoscute și citite automat: creditor, număr și dată contract, sumă, destinație, titular, CNP, cont de rambursare, sold și data soldului. Documentele aceluiași credit sunt grupate după numărul contractului. Pentru fiecare credit, un tabel centralizator arată fiecare câmp cu documentul și pagina de unde vine și semnalează:
- documente care se contrazic: număr de contract, creditor, titular, sumă, IBAN de rambursare;
- un sold mai vechi de 30 de zile la data dosarului;
- lipsa soldului, a IBAN-ului sau a numărului de contract;
- un credit pe numele cuiva care nu e participant în dosar.

**Alte machete și scanări.** Același credit și același imobil, dați într-o altă machetă (tabel cu două coloane, alte titluri și etichete: „Nr. contract”, „Rest de plată”, „Nr. CF”, „Încheiat la”), se citesc identic. Pe documente scanate, citite prin OCR, o valoare care nu a putut fi citită nu e tratată drept „concordă”, iar sumele, IBAN-urile și numerele cadastrale citite prin OCR sunt marcate „de confirmat pe original”: o cifră citită greșit (8.730,10 citit 8.730,00) nu trece neobservată. Statusul cerinței devine „necesită confirmare” și nu se cere nimic clientului (`tests/test_document_variants.py`; `python -m casegen.refinancing --template B --scanned`).

Dosarul demo `r01-00-m` (generat cu `python -m casegen.refinancing`) are trei credite: unul complet, unul cu soldul vechi de 59 de zile și unul la care contractul și adresa dau IBAN-uri diferite. Cererea către client le numește pe fiecare: „Banca Beta Test S.A., contract CC-778201: o adresă de refinanțare nouă, cu soldul la zi…”.

**Imobilul (credit ipotecar).** Antecontractul, extrasul de carte funciară, documentația cadastrală și certificatul energetic sunt recunoscute și citite automat: adresă, număr cadastral, număr de carte funciară, suprafață, proprietar, vânzător, cumpărător, preț, sarcini, clasa energetică și date. O fișă comună „Imobil” arată fiecare câmp cu documentul și pagina de unde vine; când documentele nu se potrivesc, apare fiecare valoare cu documentele care o dau. Semnalează:
- număr cadastral, număr de carte funciară, adresă sau suprafață diferite între documente;
- vânzătorul din antecontract nu e proprietarul din cartea funciară, ori cumpărătorul nu e participant în dosar;
- un extras de carte funciară mai vechi de 30 de zile, ori sarcini înscrise (o ipotecă existentă cere acordul creditorului actual, cum spune lista publică);
- un certificat energetic expirat (10 ani de la emitere dacă nu are dată de expirare) sau emis pentru altă adresă;
- un antecontract expirat.

Sistemul doar compară datele și pregătește verificarea. Interpretarea juridică rămâne la notar și la specialistul băncii. Dosarul demo `p01-00-m` (generat cu `python -m casegen.property_case`) are antecontractul cu alt număr cadastral decât cartea funciară, certificatul energetic pe altă adresă (nr. 16 față de nr. 14) și o ipotecă înscrisă în favoarea altei bănci.

**Cererea consolidată.** Tot ce lipsește devine un singur mesaj către client, grupat pe persoană, fără repetiții și fără coduri interne; se trimite în portal cu un click.

## Cele 15 verificări

Fiecare regulă dă *în regulă*, *contrazis* sau *dovezi insuficiente*. Lipsa unei dovezi nu e tratată niciodată drept contradicție.

| Regula | Ce compară | De ce contează | Sursa cerinței |
|---|---|---|---|
| **R01** CNP | cifra de control a CNP-ului și data nașterii din el, față de fișa de identificare | identificarea clientului | Legea 129/2019; structura CNP |
| **R02** Persoana | același solicitant pe toate documentele, legat prin CNP, nu doar prin nume | un fluturaș al altei persoane e o substituire | Legea 129/2019 |
| **R03** Angajatorul | același angajator în contract, adeverință, fluturaș și extras, întâi după CUI | o firmă cu nume asemănător și alt CUI e altă firmă | documentarea venitului (BNR 17/2012) |
| **R04** Contul | IBAN-ul extrasului e valid și e contul declarat | venitul trebuie să ajungă la solicitant | documentarea venitului |
| **R05** Salariul declarat | salariul din adeverință față de fluturaș | adeverința e principala dovadă de venit | BNR 17/2012 |
| **R06** Brut → net | netul de pe fluturaș față de netul calculat după Codul fiscal | un net care nu rezultă din brut indică o eroare sau o editare | Codul fiscal, art. 77 și contribuțiile sociale |
| **R07** Încasarea | netul apare ca încasare de la angajator în fereastra de plată | venit declarat, dar neîncasat | BNR 17/2012; Codul muncii (plata lunară) |
| **R08** Data angajării | aceeași dată în contract și în adeverință | vechimea la angajator | Codul muncii |
| **R09** Contract activ | contractul nu a încetat înainte de emiterea adeverinței | un venit care nu mai există | Codul muncii |
| **R10** Valabilitate | adeverința are cel mult 30 de zile; actul de identitate e valabil | dovezi actuale | Legea 129/2019; practica de creditare (30 de zile e o ipoteză din configurare) |
| **R11** Acoperirea extrasului | extrasul acoperă fereastra în care trebuia plătit salariul | fără acoperire, R07 nu poate fi decisă | documentarea venitului |
| **R12** Moneda | mai multe monede numai cu un curs documentat | comparațiile între lei și euro au nevoie de curs | BNR 17/2012 (limite separate pentru valută) |
| **R13** Luna de referință | adeverința și fluturașul vorbesc despre aceeași lună | sume comparate pe perioade diferite | documentarea venitului |
| **R14** Soldurile | sold inițial + tranzacții = sold final, pe fiecare rând | un extras din care lipsesc tranzacții sau unul editat | integritatea documentului |
| **R15** Istoricul venitului | lunile declarate pe adeverință se regăsesc în extras | stabilitatea venitului | BNR 17/2012 |

## Excepții legitime recunoscute

O neconcordanță nu înseamnă fraudă. Pentru fiecare regulă care nu trece, `investigate.py` testează explicațiile din catalog cu un test numeric, iar criticul verifică dacă explicația ignoră vreo dovadă. Fiecare excepție are în setul de dezvoltare **perechea ei**: un dosar unde explicația e adevărată și unul unde nu e.

| Excepție | Explicația testată | Dosar unde se aplică → rezultat | Dosar-pereche → rezultat |
|---|---|---|---|
| Salariu în două tranșe (avans + lichidare) | `multiple_payments`: o combinație de încasări de la angajator însumează netul | `s03-00-m` → explicat, *fără probleme* | `s03-01-t`: avansul cade înaintea extrasului → *cere documente* |
| Plată întârziată | `period_shift`: încasarea apare după fereastra obișnuită | `s05-00-m` → explicat, *fără probleme* | `s05-01-t`: plata cade după extras → *cere documente* |
| Adeverința arată brutul | `gross_net`: suma din adeverință e brutul de pe fluturaș | `s04-00-m` → explicat, *fără probleme* | `s04-01-t`: nici brut, nici net → *revizuire umană* |
| Mărire documentată | `salary_change_documented`: actul adițional explică diferența | `s02-01-t` → R05 explicat; R13 cere fluturașul lunii noi | `s02-00-m`: adeverința umflată → *revizuire umană* |
| Lună cu primă | `bonus_or_reimbursement`: diferența e o primă pe fluturaș | `s17-00-m` → explicat, *fără probleme* | `s17-01-t`: suma nu e nici salariul obișnuit → *revizuire umană* |
| Salariu în valută | `fx_conversion`: netul convertit la cursul tipărit dă suma din adeverință | `s11-01-t` → explicat, *fără probleme* | `s11-00-m`: fără curs → *cere documente* |
| Data semnării în loc de data începerii | `date_semantics`: adeverința folosește data semnării | `s07-01-t` → explicat, *fără probleme* | `s07-00-m`: altă dată → *revizuire umană* |
| Nume de firmă scris diferit | identificare după CUI | `s06-00-m`: patru forme ale numelui, același CUI → *fără probleme* | `s06-01-t`: nume asemănător, alt CUI → *revizuire umană* |
| Nume de persoană scris diferit | identificare după CNP | `s10-01-t`: ordine și diacritice diferite, același CNP → *fără probleme* | `s10-00-m`: fără CNP → *cere documente* |
| Rotunjire de 1 leu | toleranța R06 (`config/default.yaml`) | `s14-01-t` → *fără probleme* | `s14-00-m`: eroare de calcul → *revizuire umană* |
| Plată stornată și refăcută | potrivire care ține cont de storno | `s20-01-t` → *fără probleme* | `s20-00-m`: stornată, nerefăcută → *cere documente* |
| Cont comun | IBAN-ul declarat, cu doi titulari | `s16-00-m` → *fără probleme* | `s16-01-t`: alt IBAN → *revizuire umană* |
| Extras scurt, dar complet | soldurile se reconciliază | `s08-01-t` → *fără probleme* | `s08-00-m`: lipsesc tranzacții → *cere documente* |
| Același document încărcat de două ori | detectarea duplicatelor după SHA-256 | `s21-00-m` → ignorat, *fără probleme* | — |

**O limită spusă deschis:** salariul virat sub inițialele angajatorului (`s13-00-m`) nu e recunoscut de regulile singure, iar dosarul primește *cere documente*. Cu agenții AI porniți, investigatorul poate atribui încasarea, dar atribuirea e acceptată doar dacă trece același test numeric ca restul catalogului.

Tabelul de mai sus e fixat de `tests/test_domain_catalogue.py`, care rulează fiecare dosar și verifică traseul și explicația. Dacă o schimbare de cod modifică un rând, testul pică.
