# Verificare CaseGraph AI · 2026-10-29 02:13

Rezultat: **totul se reproduce**. Fără cheie API, fără rețea, fără cost. Cifrele cu agentul AI vin din răspunsurile înregistrate (`replay/`).

| Zonă | Ce se măsoară | Acum | Înregistrat | | Sursa |
|---|---|---|---|---|---|
| Teste | teste automate trecute | 342 trecute, 0 picate | — | ✓ | `tests/` |
| Teste | avertismente de lint (nume nedefinite, importuri nefolosite) | 0 | 0 | ✓ | `make lint` |
| Verificări încrucișate | acuratețea stării, held-out (șablon D, nefolosit la dezvoltare) | 99.9% | 99.9% | ✓ | `reports/bench_test.json` |
| Verificări încrucișate | rată de alarme false, held-out (șablon D, nefolosit la dezvoltare) | 0.2% | 0.2% | ✓ | `reports/bench_test.json` |
| Verificări încrucișate | recall pe probleme reale, held-out (șablon D, nefolosit la dezvoltare) | 100.0% | 100.0% | ✓ | `reports/bench_test.json` |
| Verificări încrucișate | explicații fără dovezi acceptate, held-out (șablon D, nefolosit la dezvoltare) | 0.0% | 0.0% | ✓ | `reports/bench_test.json` |
| Verificări încrucișate | acuratețea stării, validare | 100.0% | 100.0% | ✓ | `reports/bench_val.json` |
| Verificări încrucișate | rată de alarme false, validare | 0.0% | 0.0% | ✓ | `reports/bench_val.json` |
| Verificări încrucișate | recall pe probleme reale, validare | 100.0% | 100.0% | ✓ | `reports/bench_val.json` |
| Verificări încrucișate | explicații fără dovezi acceptate, validare | 0.0% | 0.0% | ✓ | `reports/bench_val.json` |
| Citirea documentelor | valori citite corect (held-out) | 1614/1614 | 1614/1614 | ✓ | `reports/extraction_test.json` |
| Citirea documentelor | tranzacții găsite (held-out) | 660/660 | 660/660 | ✓ | `reports/extraction_test.json` |
| Citirea documentelor | documente clasificate corect | 223/223 | 223/223 | ✓ | `reports/extraction_test.json` |
| Documente falsificate | falsuri detectate la nivelul așteptat | 179/179 | 179/179 | ✓ | `reports/forensics.json` |
| Documente falsificate | suma originală recuperată sub casetă | 45/45 | 45/45 | ✓ | `reports/forensics.json` |
| Documente falsificate | alarme mari pe documente curate generate | 0/179 | 0/179 | ✓ | `reports/forensics.json` |
| Documente falsificate | alarme mari pe extrase reale publice | 0/5 | 0/5 | ✓ | `reports/forensics.json` |
| Documente falsificate | alarme mari pe formulare reale de bancă RO | 0/2 | 0/2 | ✓ | `reports/forensics.json` |
| Rapoarte reale (Kleister) | agent AI + reguli, 50 rapoarte noi (270–320) | 226/249 (90.8%) | 226/249 (90.8%) | ✓ | `reports/kleister_heldout9_llm.json` |
| Rapoarte reale (Kleister) | doar reguli, aceleași 50 rapoarte | 203/249 (81.5%) | 203/249 (81.5%) | ✓ | `reports/kleister_heldout9_rules.json` |
| Agent coordonator | traseu pe dosar curat (8 pași) | clear | clear | ✓ | `tests/test_coordinator.py` |
| Agent coordonator | traseu pe tranzacții lipsă (10 pași) | request_evidence | request_evidence | ✓ | `tests/test_coordinator.py` |
| Agent coordonator | traseu pe adeverință falsificată (7 pași) | human_review | human_review | ✓ | `tests/test_coordinator.py` |
| Agent coordonator | traseu pe titular și codebitor (9 pași) | clear | clear | ✓ | `tests/test_coordinator.py` |
| Agent coordonator | traseu pe refinanțarea a trei credite (10 pași) | request_evidence | request_evidence | ✓ | `tests/test_coordinator.py` |
| Agent coordonator | traseu pe imobil cu date diferite între documente (10 pași) | human_review | human_review | ✓ | `tests/test_coordinator.py` |
| Agent coordonator | Claude alege pașii (rulare înregistrată): aceiași pași la reluare | 5/5 | 5/5 | ✓ | `reports/coordinator_ai.json` |
| Agent coordonator | reluarea rulării cu Claude e gratuită (0 apeluri plătite) | da | da | ✓ | `replay/` |

## Pași rulați

| Pas | Comandă | Timp |
|---|---|---|
| tests | `pytest -q` | 77.4 s |
| lint (pyflakes) | `python -m pyflakes src tests scripts` | 0.4 s |
| findings held-out (șablon D, nefolosit la dezvoltare) | `python -m casegraph.bench.findings data/heldout/test --out reports/verify/findings_test.json` | 9.9 s |
| findings validare | `python -m casegraph.bench.findings data/synthetic/val --out reports/verify/findings_val.json` | 4.9 s |
| extraction held-out | `python -m casegraph.bench.extraction data/heldout/test --out reports/verify/extraction_test.json` | 1.0 s |
| forensics | `python -m casegraph.bench.forensics --out reports/verify/forensics.json --kleister 0 --no-heldout-real` | 5.6 s |
| Kleister agent AI + reguli, 50 rapoarte noi (270–320) | `python -m casegraph.bench.kleister score --start 270 --n 50 --llm replay --vision auto --out reports/verify/k_kleister_heldout9_llm.json` | 13.8 s |
| Kleister doar reguli, aceleași 50 rapoarte | `python -m casegraph.bench.kleister score --start 270 --n 50 --out reports/verify/k_kleister_heldout9_rules.json` | 12.7 s |
| coordinator, șase dosare | `python -c <script>` | 12.5 s |
| coordonator cu Claude, din înregistrări | `python scripts/record_coordinator_ai.py --mode replay` | 20.2 s |
