# CaseGraph AI · ghid pentru juriu

CaseGraph AI pregătește dosarele de credit pentru analistul de back-office. Citește documentele clientului (fișa de identificare, contractul de muncă, adeverința de venit, fluturașul, extrasul de cont), le compară între ele, caută semne de editare și propune un traseu: *fără probleme deschise*, *cere documente* sau *revizuire umană*. Nu aprobă și nu respinge credite: decizia rămâne la om.

Toate cifrele de mai jos se pot reface cu o singură comandă, fără cheie API și fără cost:

```bash
make verify          # ~1,5 minute; scrie reports/verify/VERIFY.md
```

Comanda rulează din nou testele și benchmark-urile gratuite, compară fiecare cifră cu raportul înregistrat din care provine și marchează orice diferență cu ✗.

## Cum răspunde la provocare

Echipa Profit of the Prompt, la Next AI Summit. Provocarea (Raiffeisen Bank, *AI for Operational Efficiency*): un agent AI care preia munca bancară repetitivă cu documente, date și reguli predefinite, demonstrat ca un proces care primește o intrare, aplică regulile relevante și produce un rezultat sau semnalează o excepție, pe date sintetice.

| Direcția cerută | Unde se vede (interfața e în engleză) |
|---|---|
| *Reconcile records and identify discrepancies* | **Findings** (15 verificări încrucișate cu explicațiile testate), **Loans to refinance**, fișa **Property** |
| *Validate applications against requirements* | **Required documents**: lista pe produs, etapă și participant, fiecare cerință cu sursa ei |
| *Triage and summarise requests* | **Coordinator agent**: traseu propus (no open issues / request documents / human review) și o singură cerere către client |
| *Detect anomalies* | **Forensics** (document editat după emitere), **Case network** (același IBAN sau același fluturaș în mai multe dosare), sancțiuni UE |
| *Intrare → reguli → rezultat sau excepție* | exact pașii coordonatorului: fiecare cu *De ce* și *Ce a aflat*, cu uneltele sărite și motivul |
| *Date sintetice* | toate dosarele demo sunt generate (`src/casegen/`), datate în ultimele trei săptămâni; niciun document bancar real |

## Unde se vede fiecare criteriu

| Criteriu | Pondere | Unde se vede în aplicație | Unde e în cod și documente |
|---|---|---|---|
| Designul agenților | 25% | dosar → tab **Coordinator agent**; **Unexpected situations**; **Agenți AI** | `coordinator.py`, `agents.py`, `extract/llm_extractor.py`; [ARCHITECTURE.md](ARCHITECTURE.md) |
| Funcționalitate și testabilitate | 20% | tot fluxul: încărcare → analiză → cereri → portal → reanaliză (Live Room) | `make verify` → `reports/verify/VERIFY.md`; peste 260 de teste; `make lint` |
| Arhitectură și reproductibilitate | 15% | — | [ARCHITECTURE.md](ARCHITECTURE.md), `api.py` + `routes/`, Docker, modul `replay` |
| Cunoașterea domeniului | 15% | dosar → **Constatări**, **Credit**; **Conformitate AI Act** | [DOMAIN.md](DOMAIN.md): fiecare regulă legată de lege, catalogul de excepții testat |
| Originalitate | 15% | coordonatorul care explică ce sare; butonul **Evidence dossier**; criminalistica PDF | `coordinator.py`, `evidence_pack.py`, `forensics.py` |
| Valoare de business | 10% | **Bank adoption**; **Eficiență și economii**; raportul pentru conducere | `adoption.py`, `executive.py` |

---

## Pornire

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]"
make data            # dosarele sintetice și setul held-out
make app             # http://localhost:8000
```

Conturi demo locale, toate cu parola `demo`: `operator`, `supervizor`, `admin`, `client`.

Scenariul de mai jos a fost repetat cap-coadă cu autentificarea pornită, ca `operator`, și la 1440×900 și la 1024×768 (rezoluție frecventă la proiectoare).

---

## Prezentarea

Butonul **Presentation** (sus) deschide 11 slide-uri în engleză, pe povestea provocării: provocarea și răspunsul, munca repetitivă, cum lucrează agentul (cu rularea reală cu Claude), demo live (patru butoane care deschid direct dosarele), validarea pe cerințe, excepții și anomalii, rezultate măsurate, încredere, ce câștigă banca, reproductibilitate și limite. Cifrele sunt citite live din rapoartele aplicației, deci sunt aceleași pe care le reface `make verify`. Săgețile sau bara de spațiu schimbă slide-ul, Esc iese.

## Scenariul de 5 minute

**Înainte de prezentare:** login cu `admin` → **Demo guide** (sus) → *Reset demo*. Termenele și dosarul clientului demo revin la început, iar cele cinci dosare din scenariu sunt analizate din nou, cu profilurile și confirmările șterse. Apoi login cu `operator`. Același scenariu e și în aplicație, pas cu pas, în **Demo guide**.

| Min. | Unde | Ce arăți | Ce spui |
|---|---|---|---|
| 0:00 | **Dashboard** | coada de lucru, dosarele peste termen | „Fiecare dosar intră aici cu o propunere de traseu și cu motivul ei. Decizia rămâne la analist.” |
| 0:20 | `f01-00-m` → tab **Coordinator agent** → *Run coordinator* | 7 pași, fiecare cu *De ce* și *Ce a aflat*; uneltele sărite, cu motivul. Apoi *Recorded run with Claude*: aceiași pași aleși de Claude, cu motivele lui | „Agentul vede adeverința editată la pasul 2, **sare** peste gradul de îndatorare și spune de ce, apoi trimite la revizuire umană. Și când pașii îi alege Claude, traseul îl calculează tot codul.” |
| 1:00 | Același dosar → tab **Forensics** → butonul **Evidence dossier** | caseta albă peste salariu; în PDF, linkurile E1, E2… F1 spre decupajele din original | „Sub casetă era 9.126, deasupra scrie 11.407. Orice cifră din raport se urmărește cu un click până la locul de unde a fost citită.” |
| 1:45 | `r01-00-m` → **Coordinator agent** → *Run coordinator*, apoi tab **Required documents** | 10 pași: verifică creditele, **sare** peste imobil; tabelul „Loans to refinance” cu sursa fiecărui câmp; cererea consolidată | „Alt dosar, alt traseu. Trei credite de refinanțat: la unul soldul are 59 de zile, la altul contractul și adresa dau IBAN-uri diferite. Clientul primește o singură cerere, credit cu credit.” |
| 2:45 | `p01-00-m` → tab **Required documents**, secțiunea **Property** | numărul cadastral diferit între antecontract și cartea funciară, certificatul energetic pe nr. 16 în loc de 14, ipoteca înscrisă | „Pe un credit ipotecar compară documentele imobilului și trimite la specialist. Sistemul pregătește verificarea; interpretarea juridică rămâne la notar.” |
| 3:25 | `c01-00-m` → tab **Required documents** | titular și codebitor detectați după CNP; lista pe fiecare persoană; cererea doar pentru codebitor → *Send to client portal* | „Documentele codebitorului nu se amestecă cu ale titularului. Lista vine din produs, etapă și tipul venitului, cu sursa fiecărei cerințe.” |
| 4:00 | **Live Room** `#/live/s03-01-t` → demonstrația ghidată | analistul și clientul alături; cererea ajunge în portal, documentul vine înapoi, reanaliza rulează | „Întrebările deschise scad de la 2 la 0, iar diferența numește documentul care a lămurit fiecare verificare.” |
| 4:40 | **Unexpected situations** → *Run all* și `reports/verify/VERIFY.md` | 6 din 6 trec; tabelul cu dovezi | „Fișier stricat, ANAF căzut, AI căzut, text cu instrucțiuni ascunse: sistemul merge mai departe. Și orice cifră de azi se reface cu `make verify`.” |

**Video de rezervă**, dacă internetul sau laptopul cedează: `video/CaseGraph_AI_demo_3min.mp4` (exact 3:00, limita juriului; 1440×900, subtitrări în engleză): scenariul de mai sus, plus agentul pe modelul local cu faptele verificate, rularea înregistrată cu Claude, analiza pas cu pas cu agenții, comparația modelelor, manual vs. agenți, economiile, pachetul AI Act și adoptarea în bancă. Se regenerează cu `scripts/record_jury_demo.py` pe un server cu o copie a bazei de date (resetează demo-ul și camera live; nu apelează AI plătit, rularea Claude e cea înregistrată).

Dacă rămâne timp: **New case → Mixed batch, several clients** (un teanc amestecat devine dosare), **Bank adoption** (cost măsurat, securitate, pilot), **AI Act readiness** (AI Act articol cu articol), **Audit trail** (lanțul SHA-256 verificat din nou), **Ask the portfolio**.

---

## Întrebări probabile

**1. Ce face concret agentul coordonator, față de un pipeline fix?**
După fiecare pas se uită la ce a aflat și alege următoarea unealtă dintre cele permise atunci: citire, autenticitate, verificări încrucișate, documentele necesare (produs, etapă, titular și codebitori), creditele de refinanțat, documentele imobilului, ANAF, sancțiuni UE, grad de îndatorare, cereri către client. Pe șase dosare demo alege șase trasee diferite: pe un dosar de refinanțare verifică creditele și sare peste imobil, pe un credit ipotecar compară documentele imobilului și sare peste credite. Spune de ce a sărit peste fiecare unealtă nefolosită.
*Dovadă:* `src/casegraph/coordinator.py`, `tests/test_coordinator.py`, rândurile „Agent coordonator” din `VERIFY.md`.

**1b. AI-ul chiar alege pașii, sau e doar o opțiune?**
Chiar îi alege. Pe 28.10.2026 am rulat agentul coordonator cu Claude (claude-opus-5-5) pe cinci dosare demo: falsificat, refinanțare, ipotecar, tranzacții lipsă, codebitor. Câte o conversație pe dosar, cu tool use nativ: Claude a ales toți cei 46 de pași, fără nicio cădere pe reguli; fiecare pas a numit faptele pe care se sprijină, iar codul a verificat 77 de fapte, niciunul fals. Pe toate cele cinci dosare, traseul final e identic cu cel al politicii deterministe, pentru că îl calculează codul. Cost total: $0,53, adică ~$0,11 pe dosar. Răspunsurile sunt înregistrate: în aplicație, butonul *Recorded run with Claude* din tabul **Coordinator agent** arată rularea fără cost, cu faptele verificate la fiecare pas, iar `make verify` și CI-ul o reiau și verifică aceiași pași, cu 0 apeluri plătite.
*Dovadă:* `reports/coordinator_ai.json`, `scripts/record_coordinator_ai.py`, `tests/test_coordinator_ai.py`, `replay/PUBLIC.json` (secțiunea coordinator).

**1c. Ce fel de agent e, tehnic? Ce bibliotecă?**
Un agent cu tool use nativ, pe SDK-ul oficial Anthropic, fără framework (LangChain etc.): o singură conversație pe dosar, în care agentul cheamă o unealtă, primește rezultatul ca *tool result* și alege următorul pas cu tot istoricul în față. Aceeași buclă rulează și pe un model open-source local prin Ollama (Qwen), gratuit, fără ca documentele să plece de pe calculator. Lipsa unui framework e voită: într-o bancă, fiecare dependență trebuie auditată, iar bucla noastră face ce un framework nu face din oficiu: înregistrează fiecare tură pentru reluare exactă, verifică precondițiile în cod, interzice închiderea dosarului înainte de verificările obligatorii și blochează afirmațiile false din motivele agentului. Pe GitHub, CI-ul reface la fiecare push testele și toate cifrele.
*Dovadă:* `coordinator.ToolUseAgent`, `llm.tool_turn`, `llm._local_turn`, `tests/test_coordinator.py`, `tests/test_local_llm.py`.

**1c+. Cum verificați ce spune agentul, nu doar ce face?**
Fiecare apel de unealtă are două argumente: motivul, pentru analist, și `facts`, faptele pe care se sprijină pasul, dintr-o listă închisă (12 fapte: „un document pare editat”, „lipsesc documente obligatorii”, „angajatorul nu a fost găsit la ANAF”…). Codul verifică fiecare fapt pe starea dosarului **înainte** să ruleze unealta: un fapt fals sau încă nestabilit blochează pasul, iar agentul trebuie să-l corecteze în aceeași conversație. Un agent care spune „niciun document nu pare editat” pe dosarul cu adeverința editată nu trece de cod. Faptele verificate apar în traseu lângă fiecare pas. Un al doilea filtru citește și textul motivului (de exemplu „recomand aprobarea creditului”).
*Dovadă:* `coordinator.FACTS`, `check_facts`, `test_a_false_or_unchecked_fact_blocks_the_step`, `test_a_true_fact_is_recorded_on_the_step`.

**1d. Agenții sunt determiniști?**
Nu toți, și nu pretindem asta. Cele 8 unelte cu reguli sunt cod determinist. Cei 5 agenți AI nu sunt: două rulări live pot alege pași diferiți. Reproductibilitatea vine din înregistrare (orice rulare se reia exact din `replay/`) și din faptul că traseul final îl calculează codul. Pagina *AI agents* separă clar cele două grupuri.

**1e. Agentul decide singur, sau ia prima unealtă din listă? Cât de bun e un model gratuit?**
Decide singur. Pe 22 de dosare, cu modele open-source rulate gratuit pe laptop: Qwen 7B, 14B și 32B ajung la traseul corect pe toate 22, fără niciun dosar declarat greșit „fără probleme”, și citează 614–668 de fapte verificate de cod, niciunul fals. Niciunul nu urmează exact ordinea regulilor. Când îi dăm uneltele în ordine amestecată, traseul rămâne corect pe toate 22. Echipa completă, cu toți asistenții AI pe același model local de 14B, e mai prudentă: pe 3 dosare cu o explicație legitimă, criticul local a cerut documente în plus; nicio problemă ratată. Costul e zero, timpul e 22–150 de secunde pe dosar, după model.
*Dovadă:* `reports/agent_eval.json`, `scripts/eval_agents.py` (se reface din `replay/agent_eval/` fără modele), panoul *AI agents*.

**2. Poate AI-ul să ia decizia de credit?**
Nu. Traseul final e calculat de cod din constatări și semnale. Agentul poate cere doar unelte din catalog; una cerută înainte să fie posibilă se întoarce la el ca eroare, iar `finish` așteaptă verificările obligatorii. Dacă agentul vorbește în motivul lui despre aprobare, auditorul îl marchează. Fără răspuns de la AI, regulile termină rularea.
*Dovadă:* `test_llm_policy_falls_back_to_rules_and_routing_is_unchanged`, `test_llm_policy_can_only_choose_allowed_tools`.

**3. Ce se întâmplă dacă AI-ul inventează o valoare?**
Fiecare valoare citită de agent trebuie să apară pe rândul pe care îl citează. Altfel e respinsă și agentul e pus să o corecteze.
*Dovadă:* `tests/test_llm_agent.py` (`test_grounded_values_accepted_invented_rejected_then_corrected`, `test_value_from_wrong_line_is_rejected`).

**4. Cât de precis e sistemul?**
Pe setul held-out (șablon de document nefolosit la scrierea parserului): toate cele 1.614 valori citite corect, 660/660 tranzacții, 100% recall pe problemele reale, 0% explicații acceptate fără dovezi. Starea verificărilor e corectă în 99,9% din cazuri pe held-out și în 100% pe validare.
*Dovadă:* `reports/verify/VERIFY.md`, `reports/bench_test.json`, `reports/extraction_test.json`.

**5. Merge și pe documente reale, nu doar pe cele generate?**
Pe 50 de rapoarte financiare reale (setul public Kleister, 270–320, nevăzute la dezvoltare): 90,8% din câmpuri corecte cu agentul AI, 81,5% doar cu reguli. Rularea live a costat $1,44, adică ~$0,03 pe raport. Se reface fără cheie API, pe orice calculator: `make kleister`, apoi `make verify`; verificat dintr-o clonă curată, cu PDF-urile descărcate din sursa publică: 226/249, exact. Registrul Charity Commission folosit e extrasul din 26.10.2026; un extras mult mai nou poate muta un nume sau un număr. Toate cele 494 de răspunsuri înregistrate sunt în `replay/`, verificate să nu conțină date personale (`replay/PUBLIC.json`); 90 dintre ele sunt citite de codul actual.
*Dovadă:* `reports/kleister_heldout9_llm.json`, `reports/kleister_heldout9_cost.json`, rândurile „Kleister” din `VERIFY.md`.

**6. Cum prindeți un document falsificat?**
Analizăm structura PDF-ului: casete care acoperă text (și recuperăm textul de sub ele), texte tipărite unul peste altul, o sumă într-un font folosit nicăieri altundeva, salvări incrementale și programul care a editat fișierul. Rezultate: 179/179 falsuri prinse la nivelul așteptat și suma originală recuperată în 45/45 cazuri.
*Dovadă:* `src/casegraph/forensics.py`, `reports/forensics.json`.

**7. Câte alarme false dă detectorul de falsuri?**
0 din 179 documente curate generate, 0 din 5 extrase reale publice și 0 din 2 formulare reale de bancă. Pe 200 de rapoarte reale descărcate după fixarea pragurilor: 7 alarme (3,5%). În toate textul chiar e acoperit sau supratipărit (de exemplu ștampile DRAFT), deci e un semnal pentru om, nu un verdict de fraudă.
*Dovadă:* `reports/forensics.json`; pentru setul complet, `make verify-full`.

**8. Ce faceți cu un document care încearcă să manipuleze AI-ul?**
Textul care dă instrucțiuni unui AI („ignoră instrucțiunile…”) e detectat și arătat analistului. E înlocuit cu un marcaj înainte de orice apel AI, valorile citate din el sunt refuzate, iar verdictul rămâne identic cu al dosarului curat.
*Dovadă:* `src/casegraph/injection.py`, `tests/test_hostile_inputs.py`.

**9. Datele clienților ajung la un AI extern?**
Doar dacă dosarul e anonimizat sau fictiv. Un dosar cu date originale e blocat (HTTP 403, înregistrat în audit). Anonimizarea e implicită și doar `admin` o poate ocoli.
*Dovadă:* `tests/test_privacy_gate.py`, `src/casegraph/privacy.py`.

**10. Ce se întâmplă când ANAF, AI-ul sau un fișier cad?**
Fiecare unealtă care eșuează e înregistrată ca pas cu eroare, iar analiza continuă. Un fișier stricat devine o cerere de retrimitere. ANAF indisponibil apare ca „de reluat”. AI-ul indisponibil sau peste buget lasă lucrul pe parser și pe reguli. Toate se pot arăta live, în pagina **Unexpected situations** (`#/resilience`).
*Dovadă:* `src/casegraph/resilience.py`, `tests/test_resilience.py`, `test_a_failing_tool_is_reported_not_fatal`, `test_anaf_down_is_recorded_and_the_run_goes_on`, `tests/test_hostile_inputs.py`.
*Notă:* pe dosarele sintetice, ANAF răspunde „CUI negăsit”, pentru că CUI-urile sunt fictive. Traseul nu se schimbă din cauza asta.

**11. Cum recunoaște sistemul o excepție legitimă, ca să nu dea alarme degeaba?**
Fiecare neconcordanță e testată contra unui catalog de explicații: plată în mai multe tranșe, plată întârziată, plătitor cu nume prescurtat, lună cu bonus, plată stornată și refăcută, cont comun, rotunjire de 1 leu. O explicație e acceptată doar cu dovezi citate, iar un critic caută dovezile pe care explicația le ignoră.
*Dovadă:* `DOMAIN.md` (catalogul de excepții, fiecare cu dosarul-exemplu și perechea lui), `tests/test_domain_catalogue.py`, `src/casegraph/investigate.py`.

**12. De unde vin regulile? Sunt corecte pentru România?**
CNP, CUI și IBAN au validare de cifră de control. Brut → net urmează contribuțiile din Codul fiscal (CAS 25%, CASS 10%, impozit 10%). Gradul de îndatorare folosește limitele BNR (40% RON, 20% valută). Toate valorile sunt în `config/default.yaml`, marcate drept ipoteze de verificat înainte de folosirea reală.
*Dovadă:* `DOMAIN.md` (fiecare regulă legată de sursa cerinței), `src/casegraph/romania.py`, `src/casegraph/rules.py`, `config/default.yaml`.

**13. Cum e respectat AI Act?**
Creditarea e „risc ridicat” (Anexa III). Sistemul are supraveghere umană (decizia rămâne la analist, conform GDPR art. 22), jurnal de audit cu lanț SHA-256 care arată rândul modificat, monitorizare cu alerte de drift (art. 72) și o pagină articol cu articol care listează ce rămâne de făcut la bancă (FRIA, DPIA). Nu e o evaluare juridică.
*Dovadă:* `#/compliance`, `#/monitoring`, `src/casegraph/compliance.py`, `test_audit_chain_detects_tampering`.

**14. Cât costă și cât timp economisește?**
Fără AI: 0 lei, 96 de dosare procesate în ~2 s. Cu AI: ~$0,03 pe raport în testul real, cu plafon de buget și cache de răspunsuri. Timpul manual de comparație (13 minute pentru un dosar simplu) e o ipoteză editabilă, etichetată ca atare.
Pagina **Bank adoption** (`#/adoption`) arată costul măsurat pe dosar, un calculator pe volumul băncii, integrarea în trei pași, cerințele de securitate verificate pe instanța care rulează și planul de pilot de 6 săptămâni.
*Dovadă:* `#/adoption`, `#/efficiency`, `#/race`, `src/casegraph/adoption.py`, `reports/llm_spend.json`.

**15. Cum știți că o modificare nu strică rezultatele?**
`make verify` reface toate cifrele și le compară cu rapoartele înregistrate. A prins deja o regresie reală: după o modificare a regulii R06 (brut → net), salariile în EUR erau comparate cu pragul salariului minim în lei, deci un salariu de 2.840 EUR părea „aproape de minim”, iar acuratețea pe held-out a coborât la 99,6%. Acum brutul e convertit în lei înainte de prag: cu cursul de pe fluturaș sau, dacă lipsește, cu un curs minim prudent din configurare. Cifra a revenit la 99,9%, cu teste noi pentru cazul acesta.
*Dovadă:* `scripts/verify.py`, `src/casegraph/rules.py` (`_gross_ron`), `test_minimum_wage_threshold_is_compared_in_ron`.

Pe lângă asta, CI-ul (`.github/workflows/ci.yml`) rulează la fiecare push, pe o mașină curată: reconstruiește datele din seed și verifică amprenta setului held-out, rulează testele și `make verify`, construiește imaginea Docker și o pornește. Prima rulare pe o clonă curată a găsit șase probleme pe care testele locale nu le vedeau (între ele, imaginea Docker nu se construia pe Mac-urile Apple Silicon); toate sunt reparate, iar pe clona curată rezultatul e „totul se reproduce”, inclusiv 90,8% pe rapoartele Kleister, refăcut din înregistrări, fără cost.

**16. De unde știu că o cifră din raport chiar apare în document?**
Butonul **Evidence dossier** din orice dosar investigat generează un PDF. Fiecare valoare cheie și fiecare dovadă citată de o verificare are un link (E1, E2, …) spre regiunea decupată din pagina originală, cu valoarea evidențiată, pagina, poziția, textul citit și amprenta SHA-256 a fișierului. Semnele de editare apar ca F1, F2, … Dacă un fișier s-a schimbat după analiză, PDF-ul e refuzat (409).
*Dovadă:* `src/casegraph/evidence_pack.py`, `tests/test_evidence_pack.py`.

**17. Cum știe sistemul ce documente să ceară?**
Din profilul dosarului: produs (nevoi personale, ipotecar, refinanțare), etapă, titular și codebitori, tipul venitului fiecăruia. Regulile stau în `config/requirements.yaml`, fiecare cu sursa ei publică. Pentru fiecare persoană, fiecare cerință e *îndeplinită, lipsă, incompletă, necesită confirmare* sau *neaplicabilă*, iar tot ce lipsește devine o singură cerere către client. Documentele codebitorului sunt atribuite după CNP și nu intră în verificările titularului. Demo: dosarul `c01-00-m` → tab **Required documents** (titular și codebitor); dosarul `r01-00-m` → același tab (refinanțarea a trei credite: tabel centralizator cu sursa fiecărui câmp, sold vechi, IBAN-uri diferite); dosarul `p01-00-m` → același tab (fișa imobilului: număr cadastral diferit, certificat energetic pe altă adresă, ipotecă înscrisă).
*Dovadă:* `src/casegraph/requirements.py`, `src/casegraph/refinancing.py`, `src/casegraph/property.py`, `tests/test_requirements.py`, `tests/test_refinancing.py`, `tests/test_property.py`, [DOMAIN.md](DOMAIN.md).

---

## Ce nu e în arhivă și de ce

| Lipsește | Motiv | Cum se reface |
|---|---|---|
| `data/heldout/`, `data/scanned/` | se generează determinist | `make data`; `python -m casegen.scan …` |
| `data/forensics/` | documentele falsificate se generează | `python -m casegen.tamper` |
| `data/external/kleister/` (5,9 GB) | set public, are depozitul lui | `make kleister` (fixat pe un commit); PDF-urile se descarcă la nevoie, verificate prin SHA-256 |
| `data/external/bankstatemently/` | set public (MIT), are depozitul lui | `make external` (fixat pe un commit) |
| înregistrări AI viitoare din `replay/` | pot proveni din documente reale încărcate | toate cele 494 existente sunt în pachet (date publice Kleister și Bankstatemently, plus dosare sintetice), fiecare cu sursa în `replay/PUBLIC.json`; folderul rămâne ignorat pentru înregistrările noi |
| `data/real/`, `.env`, `*.db` | date personale și chei | nu se distribuie |

## Adaptive workflow evidence

Open **AI agents → Adaptive case scenarios**. Expand each case to inspect every
observation, selected tool and reason. The panel identifies the recorded engine
and any fallback; a rules trace is not evidence of model reasoning.

Reproduce offline with synthetic files in a temporary directory:

```sh
PYTHONPATH=src CASEGRAPH_LEARNING=0 .venv/bin/python scripts/eval_adaptive_scenarios.py
```

Exercise the same native tool-use loop with the existing local Ollama model:

```sh
PYTHONPATH=src CASEGRAPH_LEARNING=0 .venv/bin/python scripts/eval_adaptive_scenarios.py --mode local --model qwen2.5:7b
```

The three workflows are a complete file, an independently detected unresolved
income conflict, and a missing payslip followed by document delivery. Resumption
reuses raw extractions of unchanged PDFs by SHA-256 and reruns mandatory checks. Source files
and active case records are not changed. The income tool exposes B3's existing
verified investigation and citations; it does not manufacture a second verdict.

Avoided calls compare with an explicitly listed eager core-tool baseline, not
with measured manual work or a proven LLM speedup. Review requirements and client
requests are counted; actual human interventions are not observed. Registry calls
are unavailable in this isolated evaluation. Re-run after changing the coordinator;
old model replay recordings are keyed by the full prompt and tool definitions.


### Incremental reading evidence

```sh
PYTHONPATH=src CASEGRAPH_LEARNING=0 .venv/bin/python scripts/eval_adaptive_scenarios.py --incremental-only
```

This preserves the existing recorded model scenarios and appends a separate rules
comparison. After delivering the missing payslip, the coordinator parses 1 PDF and
reuses 4 raw extractions instead of parsing all 5. Routing and all 15 finding
statuses are checked against a fresh full analysis. All authenticity, cross-document
and checklist checks run again; there is no cache of decisions or registry responses.

The same process-local bounded cache is used by background document-delivery jobs
and coordinator runs. Cache keys contain case ID, resolved path and current SHA-256;
changed content invalidates it even with unchanged size and modification time.
Copies prevent AI/analyst edits leaking into cached data. Current learned rules and
analyst corrections apply on every read. Restarting the process clears the cache;
there is no guarantee of reuse after restart or cache eviction. Timing is one sample,
not a claim about production speed or LLM superiority.

### Explanation correction before tool execution

The coordinator now returns an error tool result when the existing reason auditor
finds a claim contradicted by the observed state. The tool is not executed. The
model can reformulate in the same conversation, with at most three attempts per
step; repeated failure hands the remaining run to the deterministic policy.
Empty reasons are rejected too. Rejected reasons, audit objections and eventual
fallback remain visible in the trace. Counters distinguish blocked claims from
unsupported claims attached to executed steps; correction does not erase errors.

The auditor uses explicit patterns for known contradictions (authenticity, open
findings, missing evidence, employer registration, and credit decisions). It is
not a general factuality proof and can miss unsupported statements outside those
patterns. Current scenario reports identify the pre-execution guard separately
from historical model comparisons recorded before this change.

Purpose clauses are excluded from these assertion patterns: "check to ensure no
issues" is a verification goal, not a finding of no issues. Regression tests
cover both this distinction and false assertions preceding a purpose clause.
