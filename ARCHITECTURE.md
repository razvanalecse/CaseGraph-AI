# Arhitectura CaseGraph AI

Pe scurt: **codul decide, AI-ul propune**. Fiecare valoare, explicație sau pas ales de un agent AI trece printr-o verificare deterministă înainte să conteze. Traseul final (*fără probleme deschise* / *cere documente* / *revizuire umană*) e calculat din dovezi, iar decizia de credit rămâne la analist.

## Fluxul unui dosar

```mermaid
flowchart TD
    U[Încărcare PDF-uri<br/>portal, analist, e-mail, teanc ZIP] --> V{Fișier valid?<br/>intake.pdf_problem}
    V -- nu --> R1[Refuzat cu motiv<br/>nimic rămas pe disc]
    V -- da --> A[Anonimizare locală<br/>anonymize.py]
    A --> P[(SQLite + documente<br/>store.py)]

    P --> X[Citire deterministă<br/>extract/pdf_parser.py<br/>valoare + pagină + poziție]
    X -->|câmpuri necitite| G{Poarta de confidențialitate<br/>privacy.llm_allowed}
    G -- date originale --> X2[Rămâne la parser<br/>HTTP 403 în audit]
    G -- anonimizat / fictiv --> F[Text marcat ca date<br/>injection.fence]
    F --> AI[Agent AI de citire<br/>extract/llm_extractor.py]
    AI --> CHK{Valoarea apare<br/>pe rândul citat?}
    CHK -- nu --> REJ[Respinsă]
    CHK -- da --> M
    X --> M[Entități: CNP/CUI/IBAN întâi, nume apoi<br/>resolve.py]
    M --> RU[15 reguli R01–R15<br/>rules.py]
    RU -->|fail / missing| INV[Catalog de explicații<br/>investigate.py]
    INV --> CR[Critic: dovezi existente,<br/>unități compatibile<br/>critic.py + agents.py]
    CR --> PL[Plan de acțiuni<br/>câștig de informație / efort<br/>plan.py]
    PL --> FO[Criminalistică PDF<br/>forensics.py]
    FO --> RT[Traseu calculat din dovezi]
    RT --> AN[Analist: acceptă, contestă,<br/>cere documente]
    AN -->|cerere| WF[Portal client<br/>workflow.py]
    WF -->|document nou| X
```

## Agentul coordonator

Fluxul de mai sus rulează mereu aceleași etape. `coordinator.py` le folosește ca **unelte** și alege, după fiecare pas, ce rulează mai departe:

```mermaid
flowchart LR
    S[Starea dosarului] --> POL{Cine alege}
    POL -- reguli, implicit --> T
    POL -- agent: Claude sau model local --> C[O conversație pe dosar<br/>tool use nativ]
    C -- cere o unealtă --> G{Codul: precondiție<br/>+ verificări obligatorii<br/>înainte de finish}
    G -- refuzată, cu motivul --> C
    G -- permisă --> T[Unealta rulează]
    C -- AI căzut / fără răspuns --> T
    T --> O[Observație = tool result<br/>pas înregistrat]
    O --> C
    O --> A[Auditorul motivelor:<br/>afirmații contrazise de dovezi]
    O -- finish --> RT[Traseu calculat de cod]
```

**Trei motoare, aceeași buclă.** `ToolUseAgent` ține o singură conversație pe dosar: uneltele sunt definite cu schemă strictă (`reason` obligatoriu), agentul cheamă una, codul îi verifică precondiția și o rulează, iar observația se întoarce ca *tool result*. Agentul alege pasul următor cu tot istoricul în față. Același cod merge cu Claude (SDK-ul oficial Anthropic, `llm.tool_turn`) și cu un model open-source pe calculatorul local prin Ollama (`llm._local_turn`, care traduce conversația în formatul Ollama și înapoi): gratuit, iar documentele nu pleacă de pe mașină. Fiecare tură e înregistrată în `replay/`, deci o rulare se reface identic, fără model.

**Ce controlează codul, nu agentul:**
- o unealtă cerută înainte să fie posibilă se întoarce la agent ca eroare, cu motivul, și agentul alege din nou (în traseu apare la pasul următor);
- `finish` nu rulează până nu s-au făcut autenticitatea, verificările încrucișate, documentele necesare și cererile către client (`missing_before_finish`): agentul alege ordinea și uneltele în plus, dar nu poate închide un dosar neverificat;
- traseul final e calculat de cod din dovezi;
- `audit_reason` citește motivele scrise de AI și marchează afirmațiile pe care dovezile le contrazic (de exemplu „documentele sunt autentice” când un document pare editat); afirmația rămâne vizibilă în traseu, marcată, și nu schimbă nimic;
- dacă modelul nu răspunde, regulile termină rularea.

Unelte: citire, citire cu AI, autenticitate, verificări încrucișate, documente necesare (`requirements.py`), credite de refinanțat (`refinancing.py`, doar dacă dosarul are documente de credit), documentele imobilului (`property.py`, doar dacă are documente de imobil), angajator la ANAF, sancțiuni UE, grad de îndatorare (limite BNR), cereri către client, încheiere. Fiecare unealtă are o precondiție: de exemplu, gradul de îndatorare nu rulează dacă un document pare editat. O unealtă care eșuează devine un pas cu eroare, iar analiza merge mai departe. Limita e de 14 pași.

**Rularea cu Claude** (`scripts/record_coordinator_ai.py`, `reports/coordinator_ai.json`): cinci dosare demo, 46 din 46 de pași aleși de Claude, 77 de fapte verificate și niciunul fals, același traseu ca regulile, $0,53; se reia exact din `replay/`, fără cost.

**Comparația motoarelor** (`scripts/eval_agents.py` → `reports/agent_eval.json`, înregistrări în `replay/agent_eval/`, panoul de pe pagina *AI agents*): aceleași 22 de dosare, regulile ca referință. Qwen 2.5 7B, Qwen3 14B și Qwen3 32B ajung la traseul regulilor pe toate 22, fără niciun „fără probleme” greșit, cu 614–668 de fapte verificate și niciunul fals; niciun model nu alege exact ordinea regulilor, iar cu uneltele oferite în ordine amestecată (14B) traseul rămâne corect pe toate 22: agentul decide, nu ia prima unealtă din listă. Echipa completă (14B, cu cititorul, investigatorul, criticul și raportorul AI pe același model local, 97 de răspunsuri din 101 cereri) e mai prudentă: pe 3 dosare cu o explicație legitimă (plată întârziată, plată în tranșe, primă), criticul local a ridicat o obiecție validă formal și a trimis dosarul la „cere documente”; nicio problemă ratată. Timp pe dosar: 22 s (7B), 50 s (14B), 150 s (32B), pe un laptop.

## Unde stau garanțiile

| Garanție | Cod | Test |
|---|---|---|
| AI-ul nu poate inventa valori | `extract/llm_extractor.py` | `tests/test_llm_agent.py` |
| AI-ul nu poate alege o unealtă nepermisă și nu decide traseul | `coordinator.py` (`allowed`, `_finish`) | `tests/test_coordinator.py` |
| Agentul nu poate închide un dosar înainte de verificările obligatorii | `coordinator.missing_before_finish` | `test_an_agent_cannot_finish_before_the_required_checks` |
| O afirmație falsă din motivul agentului e marcată, nu crezută | `coordinator.audit_reason` | `test_a_false_claim_in_the_reason_is_flagged_not_believed` |
| Agentul local (Ollama) rulează aceeași buclă și se reface din înregistrări | `llm._local_turn` | `tests/test_local_llm.py` |
| O valoare necitită sau citită prin OCR nu trece drept „în regulă”: analistul o confirmă | `refinancing.loans`, `property.sheet` (`unread`, `ocr`) | `tests/test_document_variants.py` |
| Explicațiile au nevoie de dovezi care există | `critic.py`, `investigate.py` | `tests/test_pipeline.py`, `tests/test_edge_cases.py` |
| Instrucțiunile ascunse în documente nu schimbă nimic | `injection.py`, `llm.fence` | `tests/test_hostile_inputs.py` |
| Datele originale nu ajung la AI extern | `privacy.py`, `routes/common._client` | `tests/test_privacy_gate.py` |
| Un document încărcat nu înlocuiește altul | `store.add_document` | `test_upload_with_an_existing_name_never_replaces_the_original` |
| Jurnalul de audit nu poate fi modificat pe ascuns | `security.py` (lanț SHA-256) | `test_audit_chain_detects_tampering` |
| Fiecare cifră din raport se poate urmări până la document | `evidence_pack.py` (dosar cu dovezi, linkuri E1… spre decupaje) | `tests/test_evidence_pack.py` |
| Imaginile de dovezi corespund fișierului analizat | `routes/cases._verified_doc` (SHA-256, altfel 409) | `tests/test_workflow.py` |
| Cheltuiala AI are plafon | `llm.py` (estimare pesimistă înainte de apel) | `test_live_call_over_budget_is_refused_before_any_request` |
| Cifrele raportate se pot reface | `scripts/verify.py` | `make verify` |

## Harta modulelor

| Strat | Module |
|---|---|
| **Motor** (determinist) | `extract/pdf_parser.py`, `resolve.py`, `rules.py`, `integrity.py`, `romania.py`, `investigate.py`, `critic.py`, `plan.py`, `pipeline.py`, `forensics.py`, `pdf_authenticity.py` |
| **Agenți AI** (propun) | `extract/llm_extractor.py` (citire), `agents.py` (investigator, critic, raportor), `services.py` (copilot), `coordinator.py` (`ToolUseAgent`: Claude sau model local prin Ollama) |
| **Acces AI** | `llm.py`: moduri `live` / `replay` / `off`, buget, înregistrare în `replay/` |
| **Agenți de rutină** (fără AI plătit) | `adjacent.py` (cash-flow, eligibilitate BNR, sancțiuni UE, ANAF), `automations.py`, `bulk.py`, `intake.py`, `learning.py`, `nlq.py`, `client_assistant.py`, `credit_form.py` |
| **Flux de lucru** | `workflow.py` (portal, cereri, reanaliză, diferențe), `requirements.py` + `config/requirements.yaml` (documente necesare pe produs, etapă și participant; codebitori), `refinancing.py` (creditele de refinanțat, grupate și comparate), `property.py` (fișa imobilului din documentele lui), `case_network.py`, `counterfactual.py` |
| **Guvernanță** | `security.py`, `privacy.py`, `anonymize.py`, `injection.py`, `integrations.py`, `monitoring.py`, `compliance.py`, `model_card.py`, `executive.py` |
| **Stocare** | `store.py` (SQLite), `models.py` (model tipizat, sume ca `Decimal`) |
| **Web** | `api.py` (aplicația, middleware de autentificare, CSRF și audit, pornire) + `routes/` |
| **Interfață** | `frontend/` (React, Tailwind, React Flow, Recharts) |
| **Date și măsurare** | `src/casegen/` (generator de dosare sintetice), `src/casegraph/bench/` (benchmark-uri), `scripts/verify.py` |

### Rutele HTTP (`src/casegraph/routes/`)

| Modul | Ce conține |
|---|---|
| `common.py` | căutarea dosarului, cache-ul de citire, clientul AI cu poarta de confidențialitate, primirea documentelor |
| `auth.py` | login, 2FA, delogare, setări, utilizatori, jurnal de audit |
| `operations.py` | coada de lucru, echipa, rețeaua de dosare |
| `integrations.py` | chei API, webhook-uri semnate HMAC, receptorul intern |
| `back_office.py` | previzualizare la intrare, confidențialitate, pregătire credit, învățare din corecturi, automatizări, eficiență, monitorizare, AI Act |
| `batch.py` | procesarea în lot, transmisă live |
| `case_workflow.py` | istoric, cereri către client, note, joburi, notificări, portalul clientului, Live Room |
| `checklist.py` | documentele necesare, profilul dosarului, confirmări, cererea consolidată |
| `cases.py` | dosare, investigație, agentul coordonator, documente și dovezi, scenarii, revizuiri, copilot, rapoarte |
| `datalab.py` | rezultatele benchmark-urilor și statisticile seturilor de date |

Autentificarea, rolurile, CSRF-ul și auditul sunt aplicate o singură dată, în middleware-ul din `api.py`, pentru toate rutele `/api`.

## Reproductibilitate

- **Fără AI:** totul e determinist. `make test` rulează peste 330 de teste.
- **Situații neprevăzute:** `resilience.py` strică live, pe copii temporare, câte un lucru (fișier, ANAF, AI, text ascuns, document editat, date originale) și își verifică singur rezultatul; pagina `#/resilience`.
- **Cu AI:** fiecare răspuns e salvat sub `replay/` după hash-ul cererii. În modul `replay`, aceleași cifre se refac fără rețea și fără cost.
- **`make verify`:** reface testele și benchmark-urile, compară fiecare cifră cu raportul înregistrat și scrie `reports/verify/VERIFY.md`.
- **CI** (`.github/workflows/ci.yml`, la fiecare push): pe macOS reconstruiește datele din seed și verifică amprenta setului held-out, apoi rulează testele, lint-ul și `make verify` (`scripts/ci/backend.sh`, care se poate rula și local pe o clonă curată); pe Linux construiește imaginea Docker și o pornește; verifică tipurile, traducerea și build-ul interfeței. Generatorul de date folosește fonturile macOS, de aceea jobul de backend rulează pe macOS; aplicația și imaginea ei merg pe Linux.
- **Rulări lungi ale agentului:** coordonatorul rulează ca job în fundal (`POST /api/cases/{id}/coordinate/jobs`), iar pașii vin live prin SSE (`/api/coordinate/jobs/{id}/stream`); o conexiune căzută se reatașează și primește pașii deja făcuți. Baza SQLite e în mod WAL, cu timeout de așteptare, ca mai mulți analiști și joburi să scrie fără „database is locked”.
- **Setul held-out:** dosarele de test folosesc un șablon de document (D) pe care parserul nu l-a văzut. Amprenta setului (`find data/heldout -type f | sort | xargs shasum | shasum`) e în `reports/heldout_D_frozen.sha`.
- **Datele dosarelor demo:** generatorul (`src/casegen/latent.py`, `GENERATED = 28.10.2026`) pune data fiecărui dosar în cele trei săptămâni de dinaintea generării și mută împreună toate datele documentelor lui, deci intervalele dintre ele (luna de plată, vechimea adeverinței, expirarea actului) rămân cele ale scenariului. Numele, sumele și scenariile vin din același seed. După o regenerare, `scripts/refresh_demo_db.py` aliniază baza de date a aplicației.
- **Interfața în engleză:** textele afișate trec prin catalogul `frontend/src/i18n/en.json`; `npm run check:english` verifică interfața, iar `npm run check:server-english` verifică toate textele trimise de server pe dosarele demo (lista vine din `scripts/collect_server_text.py`).
- **Configurare:** cote fiscale, toleranțe, limite și costuri de acțiune stau în `config/default.yaml`, fiecare marcată ca ipoteză.

## Unified local orchestration

`casegraph.analysis.run_analysis` is the shared B3 entry point for normal case
analysis, streaming execution, and document-delivery background jobs. The default
engine is `CASEGRAPH_ANALYSIS_ENGINE=local` (unless AI is explicitly off). Explicit
`rules` and `claude` alternatives remain available. The UI sends an explicit
engine: the free choice uses local AI; the paid checkbox selects Claude. A local
run never falls through to an external provider.

The coordinator exposes grounded document reading, payer attribution, evidence
review and reporting as callable specialist tools. All use the selected client.
Specialists return proposals to the coordinator; they are not independent A2A
peers. Attribution is numerically verified, objections require existing evidence,
and report citations are checked. Co-borrowers remain separated when constructing
the specialist evidence view. Required specialist work precedes checklist/request
creation, and the summary follows required checks. If model decisions fail, the
remaining run uses deterministic tools without further AI assistant calls.

Saved results contain `report.orchestration`, per-step assistant activity, provider,
model, live-call and replay counts, fallback and rejection history. The agents page
aggregates actual calls separately from historical paid API ledger totals and
stage events. Original documents may use the local model; the existing privacy
gate continues to block external AI for originals. Local reading operates on
parser/OCR text; it does not require a vision-capable Ollama model.
