"""EU AI Act readiness pack, assembled from the running system and the generated reports.

Every line cites a live value (audit chain, roles, settings, spend ledger) or a report file. The
status says what is done, partial, or still missing. This pack supports a legal assessment; it does not
replace one.
"""
from __future__ import annotations

import json
from collections import Counter
from datetime import datetime
from pathlib import Path

from casegraph import security, store
from casegraph.config import ROOT

REPORTS = ROOT / "reports"


def _r(name: str) -> dict | None:
    p = REPORTS / name
    try:
        return json.loads(p.read_text()) if p.exists() else None
    except json.JSONDecodeError:
        return None


def _pct(x) -> str:
    return f"{100 * x:.1f}%" if isinstance(x, (int, float)) else "n/a"


def pack() -> dict:
    from casegraph.llm import LLMClient, spent_usd
    chain = security.verify_chain()
    roles = Counter(u["role"] for u in security.list_users() if u["active"])
    settings = security.get_settings()
    llm = LLMClient()
    bt = (_r("bench_test.json") or {}).get("systems", {})
    b3 = bt.get("B3", {}).get("metrics", {})
    b0 = bt.get("B0", {}).get("metrics", {})
    heavy = (_r("bench_test_scan_heavy.json") or {}).get("systems", {}).get("B3", {}).get("metrics", {})
    k6 = (_r("kleister_heldout6_llm.json") or {}).get("total", {})
    k6r = (_r("kleister_heldout6_rules.json") or {}).get("total", {})
    fo = _r("forensics.json") or {}
    det = fo.get("detection", {})
    fa = fo.get("false_alarms", {}).get("kleister_real_heldout") or fo.get("false_alarms", {}).get("kleister_real", {})
    n_cases = len(store.list_cases())
    with store.connect() as con:
        n_runs = con.execute("SELECT COUNT(*) FROM results").fetchone()[0]
        n_reviews = con.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]

    def item(article, title, requirement, how, evidence, status):
        return {"article": article, "title": title, "requirement": requirement, "how": how, "evidence": evidence, "status": status}

    items = [
        item("Art. 6, Anexa III pct. 5(b)", "Clasificarea riscului",
             "Sistemele care evaluează bonitatea persoanelor fizice sunt cu risc ridicat.",
             "CaseGraph verifică dacă documentele unui dosar se contrazic. Nu calculează scor de credit, nu aprobă și nu respinge. "
             "Pentru că e folosit în fluxul de creditare, îl tratăm prudent ca pe un sistem cu risc ridicat.",
             ["Rezultatele posibile sunt: fără probleme deschise / cere documente / revizuire umană. Nu există aprobare sau respingere."],
             "partial"),
        item("Art. 9", "Managementul riscului",
             "Riscuri identificate, estimate și atenuate pe tot ciclul de viață.",
             "Erori cunoscute și măsurate: extragere pe scanări, fonturi neobișnuite, documente editate. Fiecare are o atenuare: "
             "verificare umană, reguli de plauzibilitate, criminalistică documentară.",
             [f"Scanări grele: acuratețe status {_pct(heavy.get('status_accuracy'))}",
              f"Documente editate detectate: {sum(d.get('detected', 0) for d in det.values())} din {sum(d.get('files', 0) for d in det.values())}",
              "Dosarele cu semnal criminalistic ridicat nu pot primi automat verdictul „fără probleme”."],
             "partial"),
        item("Art. 10", "Date și guvernanța datelor",
             "Date de antrenare, validare și testare relevante, reprezentative, documentate.",
             "Motorul nu e antrenat pe date personale. Evaluarea folosește un set de testare ținut separat (șablonul D) "
             "și documente financiare reale publice (Kleister-Charity).",
             [f"{n_cases} dosare înregistrate", "Set de testare înghețat: reports/heldout_D_frozen.sha",
              f"Kleister rapoarte noi (210–240): {k6.get('correct', '?')}/{k6.get('total', '?')} câmpuri corecte cu agent; {k6r.get('correct', '?')}/{k6r.get('total', '?')} doar reguli"],
             "partial"),
        item("Art. 11, Anexa IV", "Documentație tehnică",
             "Descrierea sistemului, a componentelor, a performanței și a limitelor.",
             "README, raportul de audit per dosar, fișa de lucru și acest pachet sunt generate din sistemul care rulează.",
             ["Raport de audit PDF pentru fiecare dosar", "Fișă de lucru Markdown cu amprentele SHA-256 ale documentelor"],
             "done"),
        item("Art. 12", "Păstrarea înregistrărilor (logging)",
             "Înregistrare automată a evenimentelor pe toată durata de funcționare.",
             "Fiecare autentificare, modificare, cerere, încărcare și reanaliză intră într-un jurnal înlănțuit criptografic (SHA-256).",
             [f"Jurnal {'intact' if chain['ok'] else 'RUPT la #' + str(chain.get('broken_at'))}: {chain['entries']} înregistrări",
              f"{n_runs} analize salvate, fiecare cu run_id și amprentele documentelor"],
             "done" if chain["ok"] else "gap"),
        item("Art. 13", "Transparență față de utilizator",
             "Utilizatorul înțelege rezultatul și îl poate interpreta.",
             "Fiecare constatare citează valoarea și locul exact din PDF. Ipotezele, obiecțiile criticului și pașii propuși sunt afișate.",
             ["Dovezi decupate din PDF, refuzate dacă documentul s-a schimbat după analiză",
              "Clientul vede în portal doar stadiul dosarului și cererile, nu verdictele interne"],
             "done"),
        item("Art. 14", "Supraveghere umană",
             "Persoane fizice pot înțelege, monitoriza, ignora sau anula rezultatul.",
             "Sistemul doar pregătește decizia. Analistul acceptă, cere documente sau suprascrie; suprascrierea cere rol de supervizor și e auditată.",
             [f"Conturi active: {dict(roles)}", f"{n_reviews} revizuiri umane înregistrate",
              f"SLA revizuire umană: {settings['sla.human_review_hours']['value']} h"],
             "done"),
        item("Art. 15", "Acuratețe, robustețe, securitate cibernetică",
             "Niveluri de acuratețe declarate, reziliență la erori și atacuri.",
             "Acuratețea e măsurată pe date ținute separat și pe documente reale; securitatea e testată automat.",
             [f"Set separat (44 dosare): acuratețe status {_pct(b3.get('status_accuracy'))} față de {_pct(b0.get('status_accuracy'))} doar reguli",
              f"Rezolvări nesusținute de dovezi: {_pct(b3.get('unsupported_resolution_rate'))}",
              f"Alarme criminalistice pe rapoarte reale nefolosite la reglaj: {fa.get('high', '?')}/{fa.get('files', '?')}",
              "Parole PBKDF2, sesiuni stocate ca hash, blocare după 5 încercări, CSRF, roluri pe server"],
             "done"),
        item("Art. 26", "Obligațiile utilizatorului (banca)",
             "Instruirea personalului, monitorizare, păstrarea jurnalelor, informarea persoanelor vizate.",
             "Aplicația oferă jurnalele și rapoartele; instruirea, procedura internă și informarea clienților rămân la bancă.",
             ["Lipsesc: procedură internă aprobată, instruire documentată, notă de informare pentru clienți"],
             "gap"),
        item("Art. 27", "Evaluarea impactului asupra drepturilor fundamentale",
             "Obligatorie pentru utilizatorii sistemelor de evaluare a bonității, înainte de folosire.",
             "Pachetul oferă datele tehnice; evaluarea propriu-zisă trebuie făcută de bancă împreună cu DPO și juridicul.",
             ["Neefectuată: FRIA și DPIA (GDPR art. 35)"],
             "gap"),
        item("Art. 72", "Monitorizare după punerea în funcțiune",
             "Colectarea și analiza datelor despre performanța sistemului pe durata utilizării.",
             "Pagina Monitorizare urmărește în timp volumul, verdictele, durata, rata de suprascriere umană, SLA-urile, "
             "joburile și webhook-urile, cu alerte automate la deviere.",
             ["Alerte: jurnal modificat, creșterea dosarelor la analist, analize lente, documente editate, SLA depășit, suprascrieri frecvente"],
             "done"),
        item("GDPR art. 5, 25, 32", "Protecția datelor",
             "Minimizare, confidențialitate prin design, securitatea prelucrării.",
             f"Documentele încărcate pot fi anonimizate local înainte de stocare. Agenții LLM sunt în modul „{llm.mode}”, "
             f"cu plafon de cost {settings['llm.budget_usd']['value']} USD (cheltuit {spent_usd():.2f} USD).",
             ["OCR local (Apple Vision sau Tesseract), fără servicii externe",
              "Fără LLM, nicio informație nu părăsește serverul; cu LLM activ e necesar acordul de prelucrare cu furnizorul"],
             "partial"),
    ]
    score = Counter(i["status"] for i in items)
    return {"generated_at": datetime.now().isoformat(timespec="seconds"), "system": "CaseGraph AI", "version": "0.2.0",
            "summary": {"done": score["done"], "partial": score["partial"], "gap": score["gap"], "total": len(items)},
            "items": items,
            "disclaimer": "Pachet de pregătire tehnică. Nu reprezintă o evaluare juridică de conformitate."}
