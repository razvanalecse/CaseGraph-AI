"""Questions about the portfolio in plain Romanian, answered from the data already extracted (no paid AI).

"câte dosare au salariul sub 5.000 lei și extrasul incomplet?" -> filters + an intent (count, list, average,
top). The parser is deterministic: every filter it recognised is returned, so the operator sees exactly how
the question was read, and words it could not use are reported instead of being guessed.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter

from casegraph import romania as ro

DOC_WORDS = {"adeverint": "salary_certificate", "fluturas": "payslip", "extras": "bank_statement", "contract": "employment_contract",
             "fisa de identificare": "id_record", "act de identitate": "id_record", "buletin": "id_record"}
DOC_RO = {"salary_certificate": "adeverința", "payslip": "fluturașul", "bank_statement": "extrasul", "employment_contract": "contractul",
          "id_record": "fișa de identificare"}
OPEN = ("contradicted", "insufficient_evidence")
STOP = set("cate câte care ce cu si și din de la le lui al ale au are a in în pe pentru dosar dosare dosarele dosarul arata arată listeaza listează "
           "sunt este e mi imi îmi toate tot toti toţi ma mă vreau vad văd lista sa să un o ai ati aţi cat cât".split())


def _num(s: str) -> float:
    s = s.replace(" ", "")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s):
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", ".")
    return float(s)


def index(overview: list[dict], latest: dict[str, dict]) -> list[dict]:
    """One flat row per case: identifiers, salary figures, rule statuses and workflow state."""
    rows = []
    for c in overview:
        r = latest.get(c["case_id"])
        claims = r["claims"] if r else []
        get = lambda t, k: next((x["value"] for x in claims if x["doc_type"] == t and x["key"] == k), None)
        person = next((x["value"] for x in claims if x["key"] in ("person_name", "holder_name")), None)
        rules = {f["rule_id"]: f["status"] for f in (r["findings"] if r else [])}
        types = {d["doc_type"] for d in (r["documents"] if r else [])}
        num = lambda v: float(v) if v not in (None, "") else None
        rows.append(c | {"applicant": person.title() if person else None, "employer": get("employment_contract", "employer_name") or get("payslip", "employer_name"),
                         "net": num(get("payslip", "net")), "declared": num(get("salary_certificate", "declared_income")),
                         "gross": num(get("payslip", "gross")), "rules": rules, "doc_types": types})
    return rows


# ------------------------------------------------------------------ parsing

def parse(q: str) -> dict:
    t = " " + ro.fold(q.lower()) + " "
    t = re.sub(r"[?!.;]", " ", t)
    filters, spans = [], []

    def add(fid, label, fn, *words, m=None):
        filters.append({"id": fid, "label": label, "fn": fn})
        if m is not None:
            spans.append(m.span())
        for w in words:                                # the words that triggered a filter count as understood
            for mm in re.finditer(re.escape(w), t):
                spans.append(mm.span())

    def hit(rx):
        return re.search(rx, t)

    # numbers on salary / income
    field, flabel = ("net", "salariul net")
    if re.search(r"venit(ul)? declarat|adeverint", t):
        field, flabel = "declared", "venitul declarat"
    elif re.search(r"\bbrut", t):
        field, flabel = "gross", "salariul brut"
    NUM = r"(\d{1,3}(?:[.\s]\d{3})+|\d+)(?:,\d+)?"
    m = re.search(r"intre\s+" + NUM + r"\s*(?:lei\s*)?si\s+" + NUM + r"(?:\s*lei)?", t)
    if m:
        lo, hi = _num(m.group(1)), _num(m.group(2))
        add("between", f"{flabel} între {lo:,.0f} și {hi:,.0f} lei".replace(",", "."), lambda r, f=field, a=lo, b=hi: r[f] is not None and a <= r[f] <= b, m=m)
    else:
        for rx, op, word in ((r"(?:sub|mai mic(?:a)? de|mai putin de|<)\s*([\d.,]+(?:\s?\d{3})*)\s*(k|mii)?", "lt", "sub"),
                             (r"(?:peste|mai mare de|mai mult de|>|de cel putin|minim)\s*([\d.,]+(?:\s?\d{3})*)\s*(k|mii)?", "gt", "peste")):
            m = re.search(rx, t)
            if m and not re.search(r"termen", t[m.end():m.end() + 12]):
                v = _num(m.group(1)) * (1000 if m.group(2) else 1)
                if v < 100 and not m.group(2):
                    continue
                sym = "sub" if op == "lt" else "peste"
                add(op, f"{flabel} {sym} {v:,.0f} lei".replace(",", "."),
                    (lambda r, f=field, x=v: r[f] is not None and r[f] < x) if op == "lt" else (lambda r, f=field, x=v: r[f] is not None and r[f] > x), m=m)

    # verdicts and workflow
    if (m := hit(r"fara probleme|curate|in regula|aprobabile")):
        spans.append(m.span()); add("clear", "fără probleme deschise", lambda r: r["routing"] == "clear", "fara", "probleme", "curate", "regula")
    if (m := hit(r"la analist|revizuire|verificare umana|suspecte")):
        spans.append(m.span()); add("review", "la analist (revizuire umană)", lambda r: r["routing"] == "human_review", "analist", "revizuire", "suspecte")
    if (m := hit(r"cer(e)? documente|astept(a)? documente|lipsa documente")):
        spans.append(m.span()); add("request", "cer documente", lambda r: r["routing"] == "request_evidence", "cer", "documente")
    if (m := hit(r"editat|falsificat|fals\b|modificat|caseta")):
        spans.append(m.span()); add("forensics", "cu document editat", lambda r: r["forensics"] == "high", "editat", "editate", "falsificat", "modificat")
    if (m := hit(r"peste termen|intarziat|depasit|sla")):
        spans.append(m.span()); add("overdue", "peste termen", lambda r: bool(r["overdue"]), "termen", "intarziate", "depasit")
    if (m := hit(r"neasignat|nealocat|fara analist")):
        spans.append(m.span()); add("unassigned", "neasignate", lambda r: r["routing"] not in (None, "clear") and not r["assignee"], "neasignate")
    if (m := hit(r"retea|legat|cont comun|aceeasi persoana")):
        spans.append(m.span()); add("linked", "legate de alte dosare", lambda r: bool(r["linked"]), "retea", "legate")
    if (m := hit(r"portal|client(ul)? a trimis|cu client")):
        spans.append(m.span()); add("portal", "cu client în portal", lambda r: bool(r["client"]), "portal")
    if (m := hit(r"deschise|intrebari")) and not any(f["id"] in ("clear",) for f in filters):
        spans.append(m.span()); add("open", "cu întrebări deschise", lambda r: (r["open"] or 0) > 0, "deschise", "intrebari")

    # rule-level conditions
    if (m := hit(r"extras(ul)? (e |este )?incomplet|extras(ul)? nu acopera|acoperire")):
        spans.append(m.span()); add("r11", "extrasul nu acoperă perioada", lambda r: r["rules"].get("R11") in OPEN or r["rules"].get("R07") == "insufficient_evidence", "incomplet", "acopera")
    if (m := hit(r"salariu(l)? (nu )?(se )?(potriveste|difera)|diferent(a|e) de salariu|nu corespunde")):
        spans.append(m.span()); add("r05", "salariul diferă între documente", lambda r: r["rules"].get("R05") in OPEN or r["rules"].get("R07") == "contradicted", "difera", "potriveste")
    if (m := hit(r"act(ul)? (de identitate )?expirat|buletin expirat|expirat")):
        spans.append(m.span()); add("r10", "document expirat", lambda r: r["rules"].get("R10") in OPEN, "expirat")
    if (m := hit(r"contract (incetat|expirat|terminat)|incetat")):
        spans.append(m.span()); add("r09", "contract încetat", lambda r: r["rules"].get("R09") in OPEN, "incetat")
    if (m := hit(r"data angajarii|angajare diferita")):
        spans.append(m.span()); add("r08", "data angajării diferă", lambda r: r["rules"].get("R08") in OPEN, "angajarii")
    m = re.search(r"(?:lipseste|lipsa|fara)\s+(adeverint\w*|fluturas\w*|extras\w*|contract\w*|fisa de identificare|buletin\w*)", t)
    if m:
        dt = next(v for k, v in DOC_WORDS.items() if m.group(1).startswith(k))
        add("missing", f"lipsește {DOC_RO[dt]}", lambda r, d=dt: d not in r["doc_types"], m=m)

    # people
    m = re.search(r"\b(?:ale lui|ale|lui|analist(?:ul)?|alocate lui|asignate lui)\s+([a-z]{3,})\b", t)
    if m and m.group(1) not in STOP and m.group(1) not in ("analist", "client", "angajator", "firma"):
        who = m.group(1)
        add("assignee", f"analist {who}", lambda r, w=who: (r["assignee"] or "").lower() == w, m=m)
    m = re.search(r"(?:angajator(?:ul)?|firma|de la)\s+([a-z0-9][a-z0-9 .\-]{2,30}?)(?=\s+(?:si|cu|care|sub|peste|la|din)\b|\s*$)", t)
    if m and m.group(1).strip() not in ("termen",):
        emp = re.sub(r"^(?:firma|angajator(?:ul)?|compania|societatea)\s+", "", m.group(1).strip())
        add("employer", f"angajator „{emp}”", lambda r, e=emp: e in ro.fold((r["employer"] or "").lower()), m=m)
    m = re.search(r"\b(?:solicitant(?:ul)?|clientul|numele)\s+([a-z]{3,}(?:\s+[a-z]{3,})?)", t)
    if m:
        nm = m.group(1)
        add("applicant", f"solicitant „{nm}”", lambda r, n=nm: all(w in ro.fold((r["applicant"] or "").lower()) for w in n.split()), m=m)

    # intent
    if re.search(r"\bmedi(a|e)|in medie|average", t):
        intent = "avg"
    elif re.search(r"\btop\b|cele mai multe|clasament|pe angajator|grupat", t):
        intent = "top"
    elif re.search(r"\bcate\b|numar(ul)?|cati\b", t):
        intent = "count"
    else:
        intent = "list"
    covered = lambda a, b: any(x <= a and b <= y for x, y in spans)
    noise = {"salariul", "salariu", "salariului", "salarii", "venitul", "venit", "venituri", "declarat", "brut", "net", "media", "medie", "lei",
             "mii", "dosarelor", "cele", "multe", "angajatori", "angajatorii", "grupat", "numarul", "care", "avem", "exista", "documente",
             "document", "dosare", "dosarele", "sunt", "acum", "azi", "astazi", "toate", "arata", "listeaza", "intre", "top", "cate", "cati", "doar"}
    unknown = [mm.group(0) for mm in re.finditer(r"[a-z]{4,}", t)
               if mm.group(0) not in STOP and mm.group(0) not in noise and not covered(*mm.span())][:6]
    return {"filters": filters, "intent": intent, "field": field, "field_label": flabel, "unknown": unknown}


# ------------------------------------------------------------------ answering

def answer(q: str, rows: list[dict]) -> dict:
    p = parse(q)
    if not p["filters"] and p["unknown"] and p["intent"] in ("list", "count"):
        return {"question": q, "intent": p["intent"], "understood": [], "unknown": p["unknown"], "count": 0, "cases": [],
                "answer": "Nu am înțeles întrebarea. Încearcă una dintre întrebările de mai jos sau folosește cuvinte ca „salariul sub 5.000 lei”, „document editat”, „peste termen”, „angajator …”.",
                "not_understood": True}
    hit = [r for r in rows if r["routing"] and all(f["fn"](r) for f in p["filters"])]
    desc = " și ".join(f["label"] for f in p["filters"]) or "toate dosarele analizate"
    fmt = lambda v: f"{v:,.0f}".replace(",", ".")
    out = {"question": q, "intent": p["intent"], "understood": [f["label"] for f in p["filters"]], "unknown": p["unknown"], "count": len(hit),
           "cases": [{k: r[k] for k in ("case_id", "applicant", "employer", "net", "declared", "routing", "open", "assignee", "overdue", "forensics", "description")} for r in hit[:200]]}
    if p["intent"] == "avg":
        vals = [r[p["field"]] for r in hit if r[p["field"]] is not None]
        if vals:
            out["value"] = round(statistics.mean(vals), 2)
            out["answer"] = f"Media pentru {p['field_label']}: {fmt(out['value'])} lei, din {len(vals)} dosare ({desc})."
        else:
            out["answer"] = f"Nu am valori de {p['field_label']} pentru {desc}."
    elif p["intent"] == "top":
        top = Counter(r["employer"] for r in hit if r["employer"]).most_common(8)
        out["groups"] = [{"label": e, "count": n} for e, n in top]
        out["answer"] = f"Angajatorii cu cele mai multe dosare ({desc}): " + ", ".join(f"{e} ({n})" for e, n in top[:3]) + "." if top else "Nu am angajatori pentru acest filtru."
    elif p["intent"] == "count":
        out["answer"] = f"{len(hit)} {'dosar' if len(hit) == 1 else 'dosare'}: {desc}."
    else:
        out["answer"] = f"Am găsit {len(hit)} {'dosar' if len(hit) == 1 else 'dosare'}: {desc}."
    return out


EXAMPLES = ["câte dosare au salariul net sub 5.000 lei?", "dosarele cu document editat", "media salariului la dosarele fără probleme",
            "dosare peste termen neasignate", "câte dosare cer documente și au extrasul incomplet?", "top angajatori la dosarele la analist",
            "dosarele cu salariul peste 10.000 lei", "dosarele lui andrei"]
