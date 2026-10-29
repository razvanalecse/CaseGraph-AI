"""The client's assistant in the portal: which documents to upload, how to obtain each one, where the
case stands, and a hand-over to an analyst.

Answers come from the case state (open requests, received documents, stage) and from a written guide.
No language model is called: the assistant costs nothing per client and cannot invent anything. It never
reveals the bank's internal checks, only what the client is asked for and why in plain words.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime

from casegraph import security, store, workflow

SCHEMA = """CREATE TABLE IF NOT EXISTS portal_chat (id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, username TEXT,
  role TEXT, text TEXT, actions TEXT, at TEXT)"""

# how to obtain each document, in the client's words
GUIDE = {
    "bank_statement": {
        "name": "extrasul de cont",
        "how": ["Deschide aplicația sau internet banking-ul băncii unde îți intră salariul.",
                "Caută secțiunea „Extrase” sau „Istoric tranzacții” și alege „Generează extras”.",
                "Alege perioada cerută (de obicei ultimele 2–3 luni, inclusiv ziua în care primești salariul).",
                "Descarcă extrasul în format PDF, așa cum îl generează banca, fără să-l modifici, și încarcă-l aici."],
        "tip": "Extrasul trebuie să conțină numele tău și IBAN-ul. Capturile de ecran nu sunt acceptate.",
    },
    "salary_certificate": {
        "name": "adeverința de venit",
        "how": ["Cere adeverința de la departamentul de resurse umane sau de la contabilitatea angajatorului.",
                "Spune-le că e pentru o bancă: trebuie să conțină CNP-ul tău, salariul net și brut și data angajării.",
                "Trebuie să fie semnată și emisă de cel mult 30 de zile.",
                "Scaneaz-o sau fotografiaz-o clar, în format PDF, și încarc-o aici."],
        "tip": "Multe firme o trimit și pe e-mail ca PDF; aceea e cea mai bună variantă.",
    },
    "payslip": {
        "name": "fluturașul de salariu",
        "how": ["Îl găsești în portalul de salarizare al angajatorului sau îl primești pe e-mail la fiecare plată.",
                "Dacă nu îl ai, cere-l de la resurse umane pentru luna cerută.",
                "Încarcă-l ca PDF, întreg, cu toate paginile."],
        "tip": "Trebuie să fie pentru luna menționată în cerere.",
    },
    "employment_contract": {
        "name": "contractul de muncă",
        "how": ["Folosește exemplarul tău de contract individual de muncă sau cere o copie de la resurse umane.",
                "Dacă salariul sau funcția s-au schimbat, adaugă și actul adițional.",
                "Scanează toate paginile într-un singur PDF și încarcă-l aici."],
        "tip": "",
    },
    "id_record": {
        "name": "datele de identificare",
        "how": ["Ai nevoie de buletin (carte de identitate) valabil.",
                "Scanează sau fotografiază clar ambele fețe, într-un PDF.",
                "Încarcă-l aici; datele se folosesc doar pentru verificarea dosarului."],
        "tip": "",
    },
}
REQUEST_KIND_DOC = {"request_full_statement": "bank_statement", "request_payslip": "payslip",
                    "request_certificate_reissue": "salary_certificate", "request_employer_letter": "salary_certificate",
                    "request_fx_proof": "bank_statement", "request_missing_documents": None}
DOC_WORDS = {"bank_statement": ("extras", "banca", "tranzact", "cont"), "salary_certificate": ("adeverint", "venit"),
             "payslip": ("fluturas", "stat de plata"), "employment_contract": ("contract", "act aditional"),
             "id_record": ("buletin", "identitate", "carte de identitate", "ci ")}
CHIPS = ["Ce documente trebuie să încarc?", "Cum obțin extrasul de cont?", "Cum obțin adeverința de venit?",
         "În ce stadiu e dosarul meu?", "Cât durează verificarea?", "Ce format acceptați?",
         "Datele mele sunt în siguranță?", "Vreau să vorbesc cu un analist"]


def _fold(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def init() -> None:
    with store.connect() as con:
        con.executescript(SCHEMA)


def _save(case_id: str, username: str, role: str, text: str, actions: list) -> None:
    import json
    with store.connect() as con:
        con.execute("INSERT INTO portal_chat (case_id, username, role, text, actions, at) VALUES (?,?,?,?,?,?)",
                    (case_id, username, role, text, json.dumps(actions, ensure_ascii=False), datetime.now().isoformat(timespec="seconds")))


def history(case_id: str, limit: int = 100) -> list[dict]:
    import json
    init()
    with store.connect() as con:
        rows = con.execute("SELECT * FROM portal_chat WHERE case_id=? ORDER BY id DESC LIMIT ?", (case_id, limit)).fetchall()
    return [dict(r) | {"actions": json.loads(r["actions"] or "[]")} for r in reversed(rows)]


def _doc_for_request(req: dict) -> str | None:
    kind = REQUEST_KIND_DOC.get(req.get("kind"))
    if kind:
        return kind
    low = _fold(req.get("message", ""))
    return next((d for d, ws in DOC_WORDS.items() if any(w in low for w in ws)), None)


def _how(doc: str) -> str:
    g = GUIDE[doc]
    steps = "\n".join(f"{i}. {s}" for i, s in enumerate(g["how"], start=1))
    return f"Cum obții {g['name']}:\n{steps}" + (f"\n\nBine de știut: {g['tip']}" if g["tip"] else "")


def greeting(case_id: str, name: str) -> dict:
    view = workflow.client_view(case_id)
    open_reqs = [r for r in view["requests"] if r["status"] == "open"]
    first = name.split()[0] if name else ""
    if open_reqs:
        text = (f"Bună, {first}! Sunt asistentul tău pentru dosarul {case_id}. Mai avem nevoie de "
                f"{'un document' if len(open_reqs) == 1 else f'{len(open_reqs)} documente'} de la tine. "
                "Te pot ghida pas cu pas cum îl obții și cum îl încarci.")
    else:
        text = (f"Bună, {first}! Sunt asistentul tău pentru dosarul {case_id}. {view['headline']}. "
                "Te pot ajuta cu întrebări despre dosar și documente.")
    return {"role": "assistant", "text": text, "actions": _upload_actions(open_reqs), "chips": CHIPS}


def _upload_actions(open_reqs: list[dict]) -> list[dict]:
    out = []
    for r in open_reqs:
        doc = _doc_for_request(r)
        out.append({"type": "upload", "req_id": r["req_id"], "label": f"Încarcă {GUIDE[doc]['name'] if doc else 'documentul'}"})
    return out


def answer(case_id: str, username: str, name: str, text: str) -> dict:
    """Reply to one client message and record both sides of the exchange."""
    init()
    q = _fold(text.strip())[:500]
    _save(case_id, username, "client", text.strip()[:500], [])
    view = workflow.client_view(case_id)
    open_reqs = [r for r in view["requests"] if r["status"] == "open"]
    actions: list[dict] = []

    asked_doc = next((d for d, ws in DOC_WORDS.items() if any(w in q for w in ws)), None)
    is_format = re.search(r"format|pdf|poza|fotograf|scan|marime|dimensiune|jpg|png|word", q)
    if not is_format and re.search(r"analist|\bom\b|persoan|operator|suna(ti)?[- ]?ma|ma suna|telefonati|numar(ul)? de telefon|"
                                   r"contact|vorbesc|ajutor uman", q):
        workflow.notify_staff(case_id, "client_contact", f"Clientul dosarului {case_id} cere să fie contactat: „{text.strip()[:140]}”")
        security.audit(username, "client_contact_request", case_id, {})
        reply = ("Am transmis cererea ta unui analist. Te contactează în cel mai scurt timp, de obicei în aceeași zi lucrătoare. "
                 "Între timp poți continua să încarci documentele cerute.")
    elif re.search(r"cum (obtin|fac|scot|iau|descarc|gasesc)|de unde|ce trebuie sa (fac|cer)", q) and asked_doc:
        reply = _how(asked_doc)
        req = next((r for r in open_reqs if _doc_for_request(r) == asked_doc), None)
        if req:
            actions = [{"type": "upload", "req_id": req["req_id"], "label": f"Încarcă {GUIDE[asked_doc]['name']}"}]
    elif re.search(r"ce document|ce (mai )?trebuie|ce (sa )?incarc|ce lipseste|ce mai am|ce cereti|ce acte", q):
        if open_reqs:
            lines = []
            for r in open_reqs:
                doc = _doc_for_request(r)
                lines.append(f"• {GUIDE[doc]['name'].capitalize() if doc else 'Document'}: {r['message']}")
            reply = ("Mai avem nevoie de:\n" + "\n".join(lines) +
                     "\n\nÎți pot explica pas cu pas cum obții fiecare document; scrie, de exemplu, „cum obțin extrasul de cont”.")
            actions = _upload_actions(open_reqs)
        else:
            have = ", ".join(d["name"].lower() for d in view["documents"]) or "niciun document încă"
            reply = f"Momentan nu ai nimic de trimis. Avem deja: {have}. Te anunțăm aici dacă mai e nevoie de ceva."
    elif re.search(r"stadiu|status|unde (e|este)|ce se intampla|aprobat|respins|gata|rezultat", q):
        steps = ["documente primite", "verificare automată", "clarificări", "revizuire analist"]
        reply = (f"{view['headline']}. {view['text']}\n\nEtapa: {view['stage']} din 4 ({steps[view['stage'] - 1]}).")
        if view.get("progress") and view["progress"]["open_after"] < view["progress"]["open_before"]:
            reply += f"\nDocumentele tale au clarificat deja {view['progress']['open_before'] - view['progress']['open_after']} întrebări."
        reply += "\n\nDecizia privind creditul o ia banca; verificarea documentelor doar o pregătește."
        actions = _upload_actions(open_reqs)
    elif re.search(r"dureaza|cand|termen|cat timp|repede|atat de mult|de ce (atat|inca)|intarzi|astept", q):
        steps = ["documente primite", "verificare automată", "clarificări", "revizuire analist"]
        reply = ("Verificarea automată a unui document durează câteva secunde după ce îl încarci. "
                 "Dacă e nevoie de un analist, de obicei primești răspuns în cel mult o zi lucrătoare. "
                 f"Acum dosarul e la etapa {view['stage']} din 4 ({steps[view['stage'] - 1]}): {view['text']} "
                 "Primești notificare aici la fiecare pas.")
    elif is_format:
        reply = ("Acceptăm fișiere PDF de cel mult 15 MB, fără parolă, cu cel mult 30 de pagini. "
                 "Cel mai bine e PDF-ul generat direct de bancă sau de angajator. Dacă ai doar hârtia, scaneaz-o "
                 "sau fotografiaz-o clar și salveaz-o ca PDF (aplicația de scanare a telefonului face asta).")
    elif re.search(r"\brata\b|\brate\b|lunar|cat (o sa )?platesc|dobanda|cat imi da|ce suma", q):
        reply = ("Poți estima rata chiar pe pagina ta, în secțiunea „Calculează-ți rata”: alegi suma, perioada și dobânda "
                 "și vezi rata lunară și totalul de plată. Calculul e orientativ, cu dobândă fixă și fără comisioane; "
                 "oferta exactă o primești de la bancă după verificarea dosarului.")
    elif re.search(r"sigur|siguranta|confidential|date personale|gdpr|cine vede|protej", q):
        reply = ("Documentele tale sunt văzute doar de analiștii băncii care lucrează la dosarul tău. "
                 "Fiecare acces e înregistrat într-un jurnal de audit. Poți cere oricând ștergerea datelor, conform GDPR.")
    elif asked_doc:
        reply = _how(asked_doc)
        req = next((r for r in open_reqs if _doc_for_request(r) == asked_doc), None)
        if req:
            actions = [{"type": "upload", "req_id": req["req_id"], "label": f"Încarcă {GUIDE[asked_doc]['name']}"}]
    elif re.search(r"multumesc|mersi|ms\b|ok\b|bine", q):
        reply = "Cu plăcere! Sunt aici dacă mai ai întrebări."
    else:
        reply = ("Nu sunt sigur că am înțeles. Te pot ajuta cu: ce documente mai trebuie trimise, cum obții fiecare document, "
                 "stadiul dosarului, formatul fișierelor sau legătura cu un analist.")
        actions = [{"type": "contact", "label": "Vreau să vorbesc cu un analist"}]
    _save(case_id, "asistent", "assistant", reply, actions)
    return {"role": "assistant", "text": reply, "actions": actions, "chips": CHIPS}


# ------------------------------------------------------------------ direct messages client <-> analyst

def send_direct(case_id: str, username: str, name: str, text: str, from_staff: bool) -> dict:
    """A human message in the case thread. Staff messages reach the client in the portal; client
    messages reach the assignee (or every analyst). Both sides get a notification."""
    init()
    text = text.strip()[:2000]
    if not text:
        raise ValueError("mesaj gol")
    role = "operator" if from_staff else "client_direct"
    _save(case_id, f"{username}|{name}", role, text, [])
    if from_staff:
        client = workflow.client_of(case_id)
        if client:
            workflow.notify(client, case_id, "message", f"Mesaj nou de la {name.split()[0]}: {text[:120]}")
    else:
        workflow.notify_staff(case_id, "message", f"Mesaj de la client ({case_id}): {text[:140]}")
    security.audit(username, "message_sent", case_id, {"to": "client" if from_staff else "analist"})
    return {"ok": True}


def thread(case_id: str) -> list[dict]:
    """The human conversation only (client <-> analyst), oldest first."""
    return [m | {"author": m["username"].split("|")[-1]} for m in history(case_id, 300) if m["role"] in ("operator", "client_direct")]
