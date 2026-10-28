"""The property bought with a mortgage: one sheet built from every document that describes it, and the differences.

Pre-sale contract, land register extract, cadastral plan and energy certificate describe the same property from
different sources. The sheet keeps each field with its source (file, page) and flags, for the analyst and the
lawyer (the legal reading stays with them):

    consistency   cadastral number, land book number, address or surface differ between documents;
                  the seller in the pre-sale contract is not the owner in the land register;
                  the buyer is not a participant of the case
    land_register no extract, or an extract older than 30 days; a mortgage or other burden is registered
    energy        no certificate, an expired one (10 years from issue when no end date is printed), or one
                  for another address
    precontract   no pre-sale contract, or one that expired before the case date
"""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from difflib import SequenceMatcher

from casegraph.romania import fold

MAX_EXTRACT_AGE = 30                     # days; public document list, final approval
CERT_YEARS = 10                          # validity when the certificate prints no end date
PROPERTY_DOCS = {"purchase_precontract": "antecontractul", "land_register_extract": "extrasul de carte funciară",
                 "cadastral_plan": "documentația cadastrală", "energy_certificate": "certificatul energetic"}
FIELD_RO = {"property_address": "Adresa", "cadastral_number": "Număr cadastral", "land_book_number": "Carte funciară",
            "surface": "Suprafață (mp)", "owner_name": "Proprietar (CF)", "seller_name": "Vânzător", "buyer_name": "Cumpărător",
            "price": "Preț", "encumbrances": "Sarcini", "energy_class": "Clasa energetică", "issue_date": "Data emiterii",
            "valid_until": "Valabil până la", "signing_date": "Data antecontractului"}
COMPARE = ["cadastral_number", "land_book_number", "property_address", "surface"]
OF = {"cadastral_number": "numărului cadastral", "land_book_number": "numărului de carte funciară", "property_address": "adresei",
      "surface": "suprafeței"}                                     # genitive, for the request text
ACC = {"cadastral_number": "numărul cadastral", "land_book_number": "numărul de carte funciară", "property_address": "adresa",
       "surface": "suprafața"}
PREFER = ["land_register_extract", "cadastral_plan", "purchase_precontract", "energy_certificate"]   # most authoritative first


def _same(key: str, a: str, b: str) -> bool:
    if key in ("cadastral_number", "land_book_number"):
        return re.sub(r"[^A-Z0-9]", "", a.upper()) == re.sub(r"[^A-Z0-9]", "", b.upper())
    if key == "surface":
        return abs(Decimal(a) - Decimal(b)) <= max(Decimal("0.5"), Decimal(a) * Decimal("0.01"))
    if key == "property_address":
        norm = lambda s: re.sub(r"\b(str|strada|nr|ap|jud|judetul|bl|sc|et)\b\.?", " ", re.sub(r"[^a-z0-9 ]", " ", fold(s)))
        na, nb = norm(a).split(), norm(b).split()
        return re.findall(r"\d+", " ".join(na)) == re.findall(r"\d+", " ".join(nb)) and \
            SequenceMatcher(None, " ".join(na), " ".join(nb)).ratio() >= 0.85
    return fold(a).strip() == fold(b).strip()


def _names(a: str) -> frozenset:
    return frozenset(w for w in fold(a).replace("-", " ").split() if len(w) > 1)


EXPECTED = {"purchase_precontract": ("cadastral_number", "property_address", "price"),
            "land_register_extract": ("cadastral_number", "property_address", "owner_name"),
            "cadastral_plan": ("cadastral_number",),
            "energy_certificate": ("cadastral_number", "property_address", "energy_class")}
OCR_CONFIRM = ("cadastral_number", "land_book_number", "price", "surface")   # one misread digit is another property


def sheet(result: dict, case_date: date, participants: list[dict] | None = None) -> dict | None:
    docs = {d["doc_id"]: d for d in result["documents"] if d["doc_type"] in PROPERTY_DOCS}
    if not docs:
        return None
    per_doc: dict[str, dict[str, dict]] = {}
    for c in result["claims"]:
        if c["doc_id"] in docs and c["key"] in FIELD_RO:
            src = c["sources"][0] if c.get("sources") else {}
            per_doc.setdefault(c["doc_id"], {}).setdefault(c["key"], {"value": c["value"], "doc": docs[c["doc_id"]]["filename"],
                                                                       "doc_type": docs[c["doc_id"]]["doc_type"], "page": src.get("page")})
    order = sorted(per_doc, key=lambda i: PREFER.index(docs[i]["doc_type"]))
    fields: dict[str, dict] = {}
    for k in FIELD_RO:
        seen = [per_doc[i][k] for i in order if k in per_doc[i]]
        if seen:
            fields[k] = seen[0] | {"all": seen}
    problems = []
    add = lambda area, what, ask=None, kind=None: problems.append({"area": area, "what": what, "ask": ask, **({"kind": kind} if kind else {})})
    conflicts = []
    for k in COMPARE:
        seen = fields.get(k, {}).get("all", [])
        odd = [s for s in seen[1:] if not _same(k, seen[0]["value"], s["value"])]
        if odd:
            conflicts.append(k)
            area = "energy" if all(s["doc_type"] == "energy_certificate" for s in odd) else "consistency"
            add(area, f"{FIELD_RO[k].lower()} diferă: " + " vs ".join(f"{s['value']} ({s['doc']})" for s in [seen[0], *odd]),
                f"{PROPERTY_DOCS[odd[0]['doc_type']]} corectat, cu {ACC[k]} din cartea funciară" if area == "energy"
                else f"clarificarea {OF[k]} între documentele imobilului")
    owner, seller = fields.get("owner_name"), fields.get("seller_name")
    if owner and seller and _names(owner["value"]) != _names(seller["value"]):
        conflicts.append("seller_name")
        add("consistency", f"vânzătorul din antecontract ({seller['value']}) nu e proprietarul din cartea funciară ({owner['value']})",
            "documentul care arată dreptul vânzătorului de a înstrăina imobilul")
    buyer = fields.get("buyer_name")
    if buyer and participants and not any(_names(buyer["value"]) == _names(p.get("name", "")) for p in participants):
        add("consistency", f"cumpărătorul din antecontract ({buyer['value']}) nu e participant în dosar")
    for i, d in docs.items():                 # a field that should be there but was not read: the comparison is incomplete
        got = per_doc.get(i, {})
        for k in EXPECTED.get(d["doc_type"], ()):
            if k not in got:
                add("consistency", f"{FIELD_RO[k].lower()} nu s-a putut citi din {d['filename']}; confirmați pe document", kind="unread")
        if d.get("ocr"):
            for k in OCR_CONFIRM:
                if k in got:
                    add("consistency", f"{FIELD_RO[k].lower()} {got[k]['value']} citit prin OCR din {d['filename']}; confirmați pe original", kind="ocr")
    types = {d["doc_type"] for d in docs.values()}
    if "land_register_extract" not in types:
        add("land_register", "lipsește extrasul de carte funciară", "un extras de carte funciară emis în ultimele 30 de zile")
    else:
        lr = next((per_doc[i] for i in order if docs[i]["doc_type"] == "land_register_extract"), {})
        if lr.get("issue_date"):
            age = (case_date - date.fromisoformat(lr["issue_date"]["value"])).days
            if age > MAX_EXTRACT_AGE:
                add("land_register", f"extrasul de carte funciară are {age} de zile (limita e {MAX_EXTRACT_AGE})",
                    "un extras de carte funciară nou, emis în ultimele 30 de zile")
        else:
            add("land_register", "extrasul de carte funciară nu are dată de emitere", "un extras de carte funciară datat")
        burden = (lr.get("encumbrances") or {}).get("value", "")
        if burden and not re.search(r"\b(nu exista|fara|nicio|niciun)\b", fold(burden)):
            add("land_register", f"în cartea funciară e înscris: {burden}",          # [L] final approval, 2: mortgaged property
                f"acordul creditorului înscris în cartea funciară ({burden}) și datele creditului care se închide")
    if "energy_certificate" not in types:
        add("energy", "lipsește certificatul de performanță energetică", "certificatul de performanță energetică al imobilului")
    else:
        ec = next(per_doc[i] for i in order if docs[i]["doc_type"] == "energy_certificate")
        end = ec.get("valid_until", {}).get("value")
        if not end and ec.get("issue_date"):
            issued = date.fromisoformat(ec["issue_date"]["value"])
            end = issued.replace(year=issued.year + CERT_YEARS).isoformat()
        if end and date.fromisoformat(end) < case_date:
            add("energy", f"certificatul energetic a expirat la {end}", "un certificat de performanță energetică valabil")
    if "purchase_precontract" not in types:
        add("precontract", "lipsește antecontractul", "antecontractul de vânzare-cumpărare")
    else:
        pc = next(per_doc[i] for i in order if docs[i]["doc_type"] == "purchase_precontract")
        if pc.get("valid_until") and date.fromisoformat(pc["valid_until"]["value"]) < case_date:
            add("precontract", f"antecontractul a expirat la {pc['valid_until']['value']}", "un antecontract în termen de valabilitate")
    return {"fields": fields, "documents": [d["filename"] for d in docs.values()], "conflicts": conflicts, "problems": problems,
            "ok": not problems}
