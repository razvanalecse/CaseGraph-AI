"""Which documents a case needs, for whom, and which are still missing.

The case profile (product, stage, participants with their role and income type) selects the requirements in
config/requirements.yaml. Every document is attributed to a participant by CNP, then by name; a document that
cannot be attributed safely is never given to anyone automatically. Each requirement gets, per participant, one of:

    indeplinita          an accepted document is present, complete and recent enough (or the analyst confirmed it)
    lipsa                no accepted document
    incompleta           a document is present but lacks a required field, is too old or expired
    necesita_confirmare  a document the parser cannot classify (the analyst confirms it), or one whose owner is ambiguous
    neaplicabila         the requirement does not apply to this product, stage, role or income

The missing items become one consolidated request to the client, per participant, without duplicates.
"""
from __future__ import annotations

import json
from datetime import date, datetime
from functools import lru_cache

import yaml

from casegraph import store
from casegraph.config import ROOT
from casegraph.romania import fold

RULES = ROOT / "config" / "requirements.yaml"
STATUS_RO = {"indeplinita": "îndeplinită", "lipsa": "lipsă", "incompleta": "incompletă",
             "necesita_confirmare": "necesită confirmare", "neaplicabila": "neaplicabilă"}
DOC_RO = {"id_record": "fișa de identificare", "salary_certificate": "adeverința de venit", "payslip": "fluturașul de salariu",
          "bank_statement": "extrasul de cont", "employment_contract": "contractul de muncă", "addendum": "actul adițional",
          "loan_contract": "contractul de credit", "refinancing_letter": "adresa de refinanțare",
          "purchase_precontract": "antecontractul", "land_register_extract": "extrasul de carte funciară",
          "cadastral_plan": "documentația cadastrală", "energy_certificate": "certificatul energetic"}
CHECK_RO = {"refinancing_documents": "contract de credit sau adresă de refinanțare, pentru fiecare credit",
            "refinancing_balances": "sold la zi de cel mult 30 de zile, pentru fiecare credit",
            "property_precontract": "antecontract recunoscut automat", "property_land_register": "extras CF de cel mult 30 de zile, fără sarcini neexplicate",
            "property_energy": "certificat energetic valabil, pentru adresa imobilului", "property_consistency": "comparația documentelor imobilului"}
FIELD_RO = {"person_name": "numele", "cnp": "CNP-ul", "id_valid_until": "data expirării", "employer_name": "angajatorul",
            "employer_cui": "CUI-ul angajatorului", "declared_income": "venitul", "issue_date": "data emiterii", "gross": "brutul",
            "net": "netul", "pay_month": "luna de plată", "iban": "IBAN-ul", "period_start": "începutul perioadei", "period_end": "sfârșitul perioadei"}
SCHEMA = """CREATE TABLE IF NOT EXISTS case_profile (case_id TEXT PRIMARY KEY, profile_json TEXT, updated_at TEXT, updated_by TEXT);
CREATE TABLE IF NOT EXISTS requirement_confirmations (case_id TEXT, req_id TEXT, participant TEXT, confirmed_by TEXT,
    confirmed_at TEXT, note TEXT, PRIMARY KEY (case_id, req_id, participant));"""


@lru_cache(maxsize=1)
def rules() -> dict:
    return yaml.safe_load(RULES.read_text())


def init() -> None:
    with store.connect() as con:
        con.executescript(SCHEMA)


# ------------------------------------------------------------------ participants and documents

def _claims_by_doc(result: dict) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for c in result["claims"]:
        out.setdefault(c["doc_id"], {}).setdefault(c["key"], c["value"])
    return out


def _name_key(name: str | None) -> frozenset:
    return frozenset(w for w in fold(name or "").replace("-", " ").split() if len(w) > 1)


def detect_participants(result: dict) -> list[dict]:
    """One participant per distinct CNP on the identity records; the one named on most documents is the holder."""
    claims = _claims_by_doc(result)
    people: dict[str, dict] = {}
    for d in result["documents"]:
        c = claims.get(d["doc_id"], {})
        if d["doc_type"] == "id_record" and c.get("cnp"):
            people.setdefault(c["cnp"], {"cnp": c["cnp"], "name": c.get("person_name") or "", "docs": 0})
    if not people:                                       # no identity record: fall back to any document with a CNP
        for d in result["documents"]:
            c = claims.get(d["doc_id"], {})
            if c.get("cnp"):
                people.setdefault(c["cnp"], {"cnp": c["cnp"], "name": c.get("person_name") or "", "docs": 0})
    for c in claims.values():
        if c.get("cnp") in people:
            people[c["cnp"]]["docs"] += 1
    ordered = sorted(people.values(), key=lambda p: -p["docs"])
    return [{"cnp": p["cnp"], "name": p["name"].title(), "role": "titular" if i == 0 else "codebitor", "income": "salariu"}
            for i, p in enumerate(ordered)]


def attribute(result: dict, participants: list[dict]) -> dict[str, dict]:
    """doc_id -> {"owner": cnp | None, "how": ...}. CNP first, then the name in any word order; never a guess."""
    claims = _claims_by_doc(result)
    by_cnp = {p["cnp"]: p for p in participants if p.get("cnp")}
    out = {}
    for d in result["documents"]:
        c = claims.get(d["doc_id"], {})
        if c.get("cnp"):
            owner = c["cnp"] if c["cnp"] in by_cnp else None
            out[d["doc_id"]] = {"owner": owner, "how": "CNP" if owner else f"CNP {c['cnp']} al nimănui din dosar"}
            continue
        names = [c.get(k) for k in ("person_name", "holder_name") if c.get(k)]
        hits = {p["cnp"] for p in participants for n in names if _name_key(n) and _name_key(n) == _name_key(p.get("name"))}
        if len(hits) == 1:
            out[d["doc_id"]] = {"owner": hits.pop(), "how": "nume"}
        elif len(participants) == 1 and not names:
            out[d["doc_id"]] = {"owner": participants[0]["cnp"], "how": "singurul participant"}
        else:
            out[d["doc_id"]] = {"owner": None, "how": "ambiguu" if hits or len(participants) > 1 else "fără identificator"}
    return out


# ------------------------------------------------------------------ profile and confirmations

def profile(case_id: str, result: dict) -> dict:
    """Stored profile merged with what the documents show: detected participants keep the analyst's role and income."""
    init()
    with store.connect() as con:
        row = con.execute("SELECT profile_json, updated_at, updated_by FROM case_profile WHERE case_id=?", (case_id,)).fetchone()
    stored = json.loads(row["profile_json"]) if row else {}
    detected = detect_participants(result)
    saved = {p["cnp"]: p for p in stored.get("participants", []) if p.get("cnp")}
    parts = [d | {k: saved[d["cnp"]][k] for k in ("role", "income", "name") if saved.get(d["cnp"], {}).get(k)} for d in detected]
    parts += [p for c, p in saved.items() if c not in {d["cnp"] for d in detected}]       # declared, no document yet
    if parts and not any(p["role"] == "titular" for p in parts):
        parts[0]["role"] = "titular"
    types = {d["doc_type"] for d in result["documents"]}
    default = "refinantare" if types & {"loan_contract", "refinancing_letter"} else \
        "ipotecar_achizitie" if types & {"purchase_precontract", "land_register_extract"} else "nevoi_personale"
    return {"product": stored.get("product", default),
            "stage": stored.get("stage", "aprobare_finala" if "land_register_extract" in types else "preaprobare"), "participants": parts,
            "saved": bool(row), "updated_at": row["updated_at"] if row else None, "updated_by": row["updated_by"] if row else None}


def save_profile(case_id: str, prof: dict, by: str) -> None:
    r = rules()
    if prof.get("product") not in r["products"] or prof.get("stage") not in r["stages"]:
        raise ValueError("produs sau etapă necunoscută")
    parts = []
    for p in prof.get("participants", []):
        if p.get("role") not in r["roles"] or p.get("income") not in r["incomes"]:
            raise ValueError("rol sau tip de venit necunoscut")
        cnp = "".join(ch for ch in str(p.get("cnp") or "") if ch.isdigit())
        if len(cnp) != 13:
            raise ValueError("fiecare participant are nevoie de un CNP de 13 cifre")
        parts.append({"cnp": cnp, "name": str(p.get("name") or "")[:120], "role": p["role"], "income": p["income"]})
    if sum(p["role"] == "titular" for p in parts) != 1:
        raise ValueError("dosarul are exact un titular")
    init()
    with store.connect() as con:
        con.execute("INSERT OR REPLACE INTO case_profile VALUES (?,?,?,?)",
                    (case_id, json.dumps({"product": prof["product"], "stage": prof["stage"], "participants": parts}),
                     datetime.now().isoformat(timespec="seconds"), by))


def confirm(case_id: str, req_id: str, participant: str, by: str, note: str = "", undo: bool = False) -> None:
    init()
    with store.connect() as con:
        if undo:
            con.execute("DELETE FROM requirement_confirmations WHERE case_id=? AND req_id=? AND participant=?", (case_id, req_id, participant))
        else:
            con.execute("INSERT OR REPLACE INTO requirement_confirmations VALUES (?,?,?,?,?,?)",
                        (case_id, req_id, participant, by, datetime.now().isoformat(timespec="seconds"), note[:300]))


def _confirmations(case_id: str) -> dict:
    init()
    with store.connect() as con:
        return {(r["req_id"], r["participant"]): dict(r) for r in
                con.execute("SELECT * FROM requirement_confirmations WHERE case_id=?", (case_id,))}


# ------------------------------------------------------------------ evaluation

def _applies(req: dict, prof: dict, part: dict | None) -> bool:
    w = req.get("when") or {}
    return ((not w.get("product") or prof["product"] in w["product"]) and (not w.get("stage") or prof["stage"] in w["stage"])
            and (part is None or not w.get("role") or part["role"] in w["role"])
            and (part is None or not w.get("income") or part["income"] in w["income"]))


def _check_doc(alt: dict, docs: list[dict], claims: dict, case_date: date) -> tuple[str, str, list[str]]:
    if not docs:
        return "lipsa", f"lipsește {DOC_RO.get(alt['doc'], alt['doc'])}", []
    best = None
    for d in docs:
        c = claims.get(d["doc_id"], {})
        missing = [f for f in alt.get("fields", []) if not c.get(f)]
        problem = None
        if missing:
            problem = f"{d['filename']}: lipsește {', '.join(FIELD_RO.get(f, f) for f in missing)}"
        elif alt.get("max_age_days") and c.get(alt.get("date", "")):
            age = (case_date - date.fromisoformat(c[alt["date"]][:10])).days
            if age > alt["max_age_days"]:
                problem = f"{d['filename']}: emis acum {age} de zile (limita e {alt['max_age_days']})"
        elif alt.get("valid_until") and c.get(alt["valid_until"]) and date.fromisoformat(c[alt["valid_until"]][:10]) < case_date:
            problem = f"{d['filename']}: expirat la {c[alt['valid_until']][:10]}"
        if not problem:
            return "indeplinita", f"{d['filename']}", [d["doc_id"]]
        best = best or ("incompleta", problem, [d["doc_id"]])
    return best


def evaluate(case_id: str, result: dict, case_date: date) -> dict:
    r = rules()
    prof = profile(case_id, result)
    parts = prof["participants"]
    owners = attribute(result, parts)
    claims = _claims_by_doc(result)
    conf = _confirmations(case_id)
    from casegraph import refinancing
    loans_ = refinancing.loans(result, case_date, parts)
    from casegraph import property as prop
    sheet_ = prop.sheet(result, case_date, parts)
    items = []
    targets = lambda req: [None] if req.get("scope") == "case" else parts
    for req in r["requirements"]:
        for part in targets(req):
            key = part["cnp"] if part else "dosar"
            item = {"req_id": req["id"], "label": req["label"], "level": req.get("level", "required"), "source": req.get("source", ""),
                    "participant": key, "who": (f"{r['roles'][part['role']]} {part['name']}".strip() if part else "Pentru dosar"),
                    "alternatives": [a.get("manual") or CHECK_RO.get(a.get("check")) or DOC_RO.get(a["doc"], a["doc"]) for a in req["alternatives"]],
                    "evidence": []}
            if not _applies(req, prof, part):
                items.append(item | {"status": "neaplicabila", "reason": "nu se aplică acestui profil"})
                continue
            if (req["id"], key) in conf:
                c = conf[(req["id"], key)]
                items.append(item | {"status": "indeplinita", "reason": f"confirmat de {c['confirmed_by']} la {c['confirmed_at'][:16].replace('T', ' ')}"
                                     + (f": {c['note']}" if c["note"] else ""), "confirmed": True})
                continue
            outcomes = []
            for alt in req["alternatives"]:
                if alt.get("manual"):
                    outcomes.append(("necesita_confirmare", f"de confirmat de analist: {alt['manual']}", []))
                    continue
                if alt.get("check"):
                    st, lines = (_property_check(alt["check"], sheet_) if alt["check"].startswith("property_")
                                 else _loan_check(alt["check"], loans_))
                    outcomes.append(st)
                    if lines:
                        item["client_lines"] = lines
                    continue
                typed = [d for d in result["documents"] if d["doc_type"] == alt["doc"]]
                mine = [d for d in typed if part is None or owners[d["doc_id"]]["owner"] == key]
                unsure = [d for d in typed if part is not None and owners[d["doc_id"]]["owner"] is None]
                st = _check_doc(alt, mine, claims, case_date)
                if st[0] == "lipsa" and unsure:
                    st = ("necesita_confirmare", f"{unsure[0]['filename']} nu poate fi atribuit sigur ({owners[unsure[0]['doc_id']]['how']})",
                          [unsure[0]["doc_id"]])
                outcomes.append(st)
            rank = {"indeplinita": 0, "incompleta": 1, "necesita_confirmare": 2, "lipsa": 3}
            status, reason, ev = min(outcomes, key=lambda o: rank[o[0]])
            others = [o[1] for o in outcomes if o[1] != reason and o[0] != "indeplinita"]
            if status != "indeplinita" and others:
                reason += "; sau " + "; sau ".join(others)
            weak = [f for f in result["findings"] if f["rule_id"] in req.get("rules", []) and f["status"] in ("contradicted", "insufficient_evidence")]
            if status == "indeplinita" and weak:
                status, reason = "incompleta", f"{reason}: {weak[0]['rule_id']} {weak[0]['summary']}"
                item["client_note"] = "documentul trimis nu este complet"
            items.append(item | {"status": status, "reason": reason, "evidence": ev})
    open_required = [i for i in items if i["level"] == "required" and i["status"] in ("lipsa", "incompleta", "necesita_confirmare")]
    counts = {s: sum(i["status"] == s for i in items) for s in STATUS_RO}
    docs = [{"doc_id": d["doc_id"], "filename": d["filename"], "doc_type": d["doc_type"], **owners[d["doc_id"]]} for d in result["documents"]]
    return {"profile": prof, "options": {k: r[k] for k in ("products", "stages", "roles", "incomes")}, "items": items, "counts": counts,
            "complete": not open_required, "open_required": len(open_required), "documents": docs, "status_ro": STATUS_RO,
            "loans": loans_, "loan_totals": refinancing.totals(loans_), "property": sheet_}


CONFIRM_KINDS = ("unread", "ocr")       # the analyst confirms on the document; nothing to ask the client


def _property_check(kind: str, sheet_: dict | None) -> tuple[tuple[str, str, list], list[str]]:
    """One verdict per area of the property sheet; the client lines are what to send."""
    if not sheet_:
        return ("lipsa", "lipsesc documentele imobilului", []), []
    area = kind.removeprefix("property_")
    bad = [p for p in sheet_["problems"] if p["area"] == area]
    if not bad:
        return ("indeplinita", {"precontract": "antecontract citit", "land_register": "extras CF recent, fără sarcini",
                                "energy": "certificat valabil, pentru adresa imobilului",
                                "consistency": "număr cadastral, carte funciară, adresă, suprafață și proprietar concordă"}[area],
                sheet_["documents"]), []
    status = ("lipsa" if all(p["what"].startswith("lipsește") for p in bad)
              else "necesita_confirmare" if all(p.get("kind") in CONFIRM_KINDS for p in bad) else "incompleta")
    return (status, "; ".join(p["what"] for p in bad), sheet_["documents"]), [p["ask"] for p in bad if p["ask"]]


def _loan_check(kind: str, loans_: list[dict]) -> tuple[tuple[str, str, list], list[str]]:
    """One verdict over all existing loans; the client lines name each loan that still needs something."""
    if not loans_:
        return ("lipsa", "lipsește contractul de credit sau adresa de refinanțare", []), []
    area = "balance" if kind == "refinancing_balances" else "documents"
    bad = [(x, [p for p in x["problems"] if p["area"] == area]) for x in loans_]
    bad = [(x, ps) for x, ps in bad if ps]
    docs = [d for x in loans_ for d in x["documents"]]
    if not bad:
        return ("indeplinita", f"{len(loans_)} credite, toate cu " + ("documente complete și concordante" if kind == "refinancing_documents"
                                                                        else "sold la zi de cel mult 30 de zile"), docs), []
    reason = "; ".join(f"creditul {x['n']} ({x['title']}): " + ", ".join(p["what"] for p in ps) for x, ps in bad)
    lines = [f"{x['title']}: {p['ask']}" for x, ps in bad for p in ps if p["ask"]]
    only_confirm = all(p.get("kind") in CONFIRM_KINDS for _, ps in bad for p in ps)
    return ("necesita_confirmare" if only_confirm else "incompleta", reason, docs), lines


def consolidated_request(ev: dict) -> str | None:
    """One message to the client: everything still needed, grouped by person, each item once."""
    groups: dict[str, list[str]] = {}
    for i in ev["items"]:
        manual_required = i["status"] == "necesita_confirmare" and not i["evidence"] and i["level"] == "required"
        if i["status"] in ("lipsa", "incompleta") or manual_required:
            note = i.get("client_note") or i["reason"].split("; sau ")[0].split(": ", 1)[-1]
            lines = i.get("client_lines") if i["status"] == "incompleta" and i.get("client_lines") else \
                [i["label"] + (f" ({note})" if i["status"] == "incompleta" else "")]
            for line in lines:
                if line not in groups.setdefault(i["who"], []):
                    groups[i["who"]].append(line)
    if not groups:
        return None
    body = "\n".join(f"{who}:\n" + "\n".join(f"  • {x}" for x in lines) for who, lines in groups.items())
    return "Pentru completarea dosarului vă rugăm să ne trimiteți (dacă nu le-ați trimis deja):\n" + body


def split_coborrowers(exs: list) -> tuple[list, list, list[dict]]:
    """Extractions of the holder, extractions of co-borrowers, and the co-borrowers. A second identity record brings
    a second person; their documents (same CNP, or their name and not the holder's) leave the holder's cross-checks,
    so incomes of different people are never combined. One identity record: nothing changes."""
    ids: dict[str, dict] = {}
    for e in exs:
        c = {x.key: x.value for x in e.claims}
        if e.document.doc_type == "id_record" and c.get("cnp"):
            ids.setdefault(c["cnp"], {"cnp": c["cnp"], "name": c.get("person_name") or "", "docs": 0})
    if len(ids) < 2:
        return exs, [], []
    for e in exs:
        cnp = next((x.value for x in e.claims if x.key == "cnp"), None)
        if cnp in ids:
            ids[cnp]["docs"] += 1
    holder, *others = sorted(ids.values(), key=lambda p: -p["docs"])
    co_cnp = {p["cnp"] for p in others}
    co_names = {_name_key(p["name"]): p["cnp"] for p in others}
    mine, theirs, owner = [], [], {}
    for e in exs:
        c = {x.key: x.value for x in e.claims}
        names = [_name_key(c[k]) for k in ("person_name", "holder_name") if c.get(k)]
        who = c.get("cnp") if c.get("cnp") in co_cnp else next((co_names[n] for n in names if n in co_names and n != _name_key(holder["name"])), None)
        if who and not (c.get("cnp") and c["cnp"] not in co_cnp):
            theirs.append(e)
            owner.setdefault(who, []).append(e.document.filename)
        else:
            mine.append(e)
    people = [{"cnp": p["cnp"], "name": p["name"].title(), "documents": owner.get(p["cnp"], [])} for p in others]
    return mine, theirs, people
