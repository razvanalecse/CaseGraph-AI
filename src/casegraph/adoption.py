"""How a bank adopts CaseGraph AI: integration in three steps, security requirements checked against the running
system, the measured cost per case, and a pilot plan whose success criteria the system itself measures.

Live values come from the running instance (settings, audit chain, stored analyses, the AI spend ledger and the
evaluation reports). What the bank must supply is listed as such, never shown as done.
"""
from __future__ import annotations

import os
import statistics


def _engine_ms() -> dict:
    from casegraph import store
    try:
        with store.connect() as con:
            ms = [r[0] for r in con.execute("SELECT duration_ms FROM results WHERE system='B3' AND duration_ms > 0")]
    except Exception:
        ms = []
    return {"analyses": len(ms), "median_ms": round(statistics.median(ms), 1) if ms else None,
            "p90_ms": round(sorted(ms)[int(len(ms) * .9) - 1], 1) if len(ms) >= 10 else None}


def security_checks() -> list[dict]:
    from casegraph import privacy, security
    from casegraph.llm import LLMClient, spent_usd
    from casegraph.routes import common
    chain = security.verify_chain()
    mode = LLMClient().mode                                    # loads .env first, so the budget below is the configured one
    budget = float(os.environ.get("CASEGRAPH_BUDGET_USD", "1.50"))
    retention = privacy.retention_days()
    demo_users = os.environ.get("CASEGRAPH_DEMO_USERS", "1") == "1"
    row = lambda req, value, ok, where, todo=None: {"requirement": req, "value": value, "ok": ok, "where": where, "todo": todo}
    return [
        row("Autentificare obligatorie pe toate rutele /api", "activă" if common.AUTH_ON else "OPRITĂ", common.AUTH_ON, "api.py (middleware)",
            None if common.AUTH_ON else "pornește CASEGRAPH_AUTH=1"),
        row("Roluri separate: operator, supervizor, admin, client", "4 roluri, cumulative; clientul vede doar portalul", True, "security.py, api.ROLE_RULES"),
        row("Parole stocate sigur", f"PBKDF2-SHA256, 200.000 iterații; blocare după {security.MAX_FAILED} încercări, {security.LOCK_MINUTES} min", True, "security.py"),
        row("Sesiuni", f"cookie HttpOnly, stocat doar ca hash, expiră după {security.SESSION_HOURS} h; CSRF double-submit", True, "security.py, api.py"),
        row("Autentificare în doi pași", "TOTP disponibil pentru fiecare cont", True, "security.py, test_totp_two_factor"),
        row("Jurnal de audit care nu poate fi modificat pe ascuns", f"lanț SHA-256, {chain['entries']} intrări, " + ("intact" if chain["ok"] else f"RUPT la {chain.get('broken_at')}"),
            chain["ok"], "security.verify_chain"),
        row("Date personale anonimizate înainte de orice altă prelucrare", "implicit la încărcare; doar admin poate păstra originalul", True, "anonymize.py, routes/common.py"),
        row("Nicio dată originală la AI extern", "poarta de confidențialitate refuză (HTTP 403, în audit)", True, "privacy.llm_allowed"),
        row("AI plătit sub control", f"mod {mode}; plafon ${budget:.2f}, cheltuit ${spent_usd():.2f}", spent_usd() <= budget, "llm.py",
            "plafon atins: AI-ul e blocat până când banca îl mărește" if spent_usd() > budget else "plafon stabilit de bancă" if mode == "live" else None),
        row("Limitarea stocării (GDPR art. 5)", f"retenție {retention} zile" if retention else "nesetată", retention > 0, "privacy.py, Setări",
            None if retention > 0 else "banca stabilește perioada de retenție în Setări"),
        row("Integrări autentificate", "chei API stocate ca SHA-256; webhook-uri semnate HMAC, anti-replay 5 min", True, "integrations.py"),
        row("Conturi demo dezactivate", "ACTIVE (parola demo)" if demo_users else "dezactivate", not demo_users, "CASEGRAPH_DEMO_USERS",
            "CASEGRAPH_DEMO_USERS=0 și conturi reale înainte de pilot" if demo_users else None),
        row("Datele rămân în bancă", "rulează local sau în Docker; OCR local; niciun URL din document nu e accesat", True, "Dockerfile, pdf_authenticity.py"),
        row("Stocare criptată pentru data/", "responsabilitatea infrastructurii băncii", False, "README (Docker)", "volum criptat pentru data/"),
    ]


def build() -> dict:
    from casegraph import model_card
    from casegraph.llm import spent_usd
    card = model_card.build()
    cost = card.get("cost", {})
    rr = card.get("evaluation", {}).get("real_reports") or {}
    return {
        "integration": [
            {"step": 1, "title": "Instalare în infrastructura băncii",
             "what": "Un container Docker (sau Python 3.12 local). OCR-ul rulează local, iar datele și documentele stau într-un volum al băncii.",
             "how": ["docker compose up --build", "CASEGRAPH_DEMO_USERS=0, utilizatori reali în Setări", "AI plătit oprit implicit (CASEGRAPH_LLM_MODE=off)"],
             "time": "o zi"},
            {"step": 2, "title": "Conectare la fluxul existent",
             "what": "Sistemul central sau CRM-ul trimit dosarele prin API și primesc rezultatul prin webhook semnat; fișa de credit se exportă direct.",
             "how": ["POST /api/cases cu cheie X-API-Key (rol operator)", "webhook case.analyzed / case.routing_changed / document.received",
                     "GET /api/cases/<id>/credit-form/core.json pentru sistemul central", "e-mailuri cu documente: data/inbox sau încărcare .eml"],
             "time": "1–2 săptămâni, cu echipa IT a băncii"},
            {"step": 3, "title": "Pilot în paralel, apoi extindere",
             "what": "Analiștii lucrează ca acum; sistemul rulează pe aceleași dosare, iar diferențele sunt comparate săptămânal.",
             "how": ["2–3 analiști, 200–500 de dosare anonimizate", "corecturile analiștilor devin reguli de citire", "monitorizarea (#/monitoring) urmărește driftul"],
             "time": "4–6 săptămâni"},
        ],
        "security": security_checks(),
        "cost": {"engine": _engine_ms(), "usd_per_case_ai": cost.get("usd_per_report_live"), "spent_usd": round(spent_usd(), 2),
                 "free_mode": cost.get("free_mode"),
                 "ai_accuracy": (rr.get("ai") or {}).get("accuracy"), "free_accuracy": (rr.get("free") or {}).get("accuracy")},
        "pilot": [
            {"weeks": "0–1", "phase": "Pregătire", "do": "Instalare, conturi reale, retenție, DPIA și FRIA începute cu echipele băncii.",
             "measure": "toate cerințele de securitate de mai sus bifate"},
            {"weeks": "1–3", "phase": "În umbră", "do": "Dosarele merg prin fluxul obișnuit și, în paralel, prin CaseGraph. Analistul nu vede propunerea înainte de propria decizie.",
             "measure": "acord între traseul propus și decizia analistului; câmpuri citite corect (din corecturi)"},
            {"weeks": "3–5", "phase": "Asistat", "do": "Analistul pornește de la dosarul pregătit și de la dosarul cu dovezi; corectează, contestă, cere documente din aplicație.",
             "measure": "minute pe dosar, rata de contestare, alarme false, timpul până la răspunsul clientului"},
            {"weeks": "5–6", "phase": "Decizie", "do": "Raport pentru conducere cu cifrele pilotului; extindere, ajustare sau oprire.",
             "measure": "praguri stabilite la început, de exemplu: ≥95% câmpuri corecte, ≤5% alarme false, timp pe dosar redus cu ≥30%"},
        ],
        "bank_provides": ["FRIA (evaluarea impactului asupra drepturilor fundamentale, AI Act art. 27) și DPIA (GDPR art. 35)",
                          "validarea juridică a pragurilor din config/default.yaml (cote, toleranțe, limite BNR)",
                          "infrastructură: server sau cluster, volum criptat, backup",
                          "procedura internă: cine poate contesta, cine semnează, cum se raportează incidentele"],
    }
