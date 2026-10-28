"""Existing loans to refinance: the documents that describe the same loan, grouped, compared and summarised.

Loan contracts and refinancing letters (balance certificates) are grouped by contract number, or by lender when a
document has no readable number. For every loan the summary keeps each field with its source (file, page) and
flags what the bank needs before it can repay the old lender:

    conflict      two documents of the same loan disagree (contract number, IBAN, lender, holder, principal)
    stale         the balance proof is older than 30 days at the case date
    missing       no balance proof, no repayment IBAN, no contract number
    unread        a document of the loan should carry a field that could not be read from it, so the comparison is
                  incomplete: the analyst confirms on the document (never "no conflict" by default)
    ocr           an amount or IBAN read by OCR from a scan: the analyst confirms it against the page
    other person  the loan is in the name of someone who is not a participant of the case
"""
from __future__ import annotations

import re
from datetime import date

from casegraph.romania import fold

MAX_BALANCE_AGE = 30                      # days; public document list, refinancing section
FIELDS = ["lender", "contract_number", "contract_date", "holder_name", "cnp", "principal", "purpose", "repayment_iban",
          "balance", "balance_date", "issue_date"]
FIELD_RO = {"lender": "Creditor", "contract_number": "Număr contract", "contract_date": "Data acordării", "holder_name": "Titular",
            "cnp": "CNP", "principal": "Suma acordată", "purpose": "Destinație", "repayment_iban": "Cont de rambursare",
            "balance": "Sold la zi", "balance_date": "Data soldului", "issue_date": "Data emiterii"}
MUST_AGREE = ["contract_number", "lender", "cnp", "holder_name", "principal", "repayment_iban", "contract_date"]
LOAN_DOCS = ("loan_contract", "refinancing_letter")
EXPECTED = {"loan_contract": ("contract_number", "principal", "repayment_iban"),
            "refinancing_letter": ("contract_number", "balance", "repayment_iban")}
OCR_CONFIRM = ("principal", "balance", "repayment_iban")      # a misread digit here changes the money paid out


def _norm(key: str, value: str) -> str:
    if key in ("lender", "holder_name"):
        f = re.sub(r"\b(s\.?a|s\.?r\.?l|ifn|banca|bank)\b\.?", " ", fold(value))
        return " ".join(sorted(re.sub(r"[^a-z0-9 ]", " ", f).split()))
    if key == "contract_number":
        return re.sub(r"[^A-Z0-9]", "", value.upper())
    return value


def loans(result: dict, case_date: date, participants: list[dict] | None = None) -> list[dict]:
    docs = {d["doc_id"]: d for d in result["documents"] if d["doc_type"] in LOAN_DOCS}
    if not docs:
        return []
    fields: dict[str, dict[str, dict]] = {}
    for c in result["claims"]:
        if c["doc_id"] in docs and c["key"] in FIELDS:
            src = c["sources"][0] if c.get("sources") else {}
            fields.setdefault(c["doc_id"], {}).setdefault(c["key"], {"value": c["value"], "doc": docs[c["doc_id"]]["filename"],
                                                                     "page": src.get("page"), "bbox": src.get("bbox")})
    groups: dict[str, list[str]] = {}
    for doc_id, f in sorted(fields.items()):
        key = ("nr:" + _norm("contract_number", f["contract_number"]["value"]) if "contract_number" in f
               else "creditor:" + _norm("lender", f["lender"]["value"]) if "lender" in f else "doc:" + doc_id)
        groups.setdefault(key, []).append(doc_id)
    people = {p["cnp"]: p for p in participants or []}
    out = []
    for n, (key, ids) in enumerate(sorted(groups.items(), key=lambda kv: min(kv[1])), start=1):
        per_doc = [fields[i] for i in ids]
        summary, conflicts, problems = {}, [], []
        for k in FIELDS:
            seen = [(f[k], docs[i]["doc_type"]) for i, f in zip(ids, per_doc) if k in f]
            if not seen:
                continue
            # the balance comes from the letter; everything else prefers the contract
            seen.sort(key=lambda s: s[1] != ("refinancing_letter" if k in ("balance", "balance_date") else "loan_contract"))
            summary[k] = seen[0][0] | {"all": [s[0] for s in seen]}
            if k in MUST_AGREE and len({_norm(k, s[0]["value"]) for s in seen}) > 1:
                conflicts.append({"field": k, "label": FIELD_RO[k], "values": [{"value": s[0]["value"], "doc": s[0]["doc"], "page": s[0]["page"]} for s in seen]})
        has_letter = any(docs[i]["doc_type"] == "refinancing_letter" for i in ids)
        bd = summary.get("balance_date") or (summary.get("issue_date") if has_letter else None)
        age = (case_date - date.fromisoformat(bd["value"][:10])).days if bd else None
        if "balance" not in summary:
            problems.append({"kind": "missing", "area": "balance", "what": "soldul la zi", "ask": "adresa de refinanțare cu soldul la zi, emisă în ultimele 30 de zile"})
        elif age is None:
            problems.append({"kind": "missing", "area": "balance", "what": "data soldului", "ask": "o adresă de refinanțare datată, cu soldul la zi"})
        elif age > MAX_BALANCE_AGE:
            problems.append({"kind": "stale", "area": "balance", "what": f"soldul e din {bd['value'][:10]}, acum {age} de zile (limita e {MAX_BALANCE_AGE})",
                             "ask": "o adresă de refinanțare nouă, cu soldul la zi, emisă în ultimele 30 de zile"})
        if "repayment_iban" not in summary:
            problems.append({"kind": "missing", "area": "documents", "what": "contul de rambursare", "ask": "documentul cu IBAN-ul din care se rambursează creditul"})
        if "contract_number" not in summary:
            problems.append({"kind": "missing", "area": "documents", "what": "numărul contractului", "ask": "contractul de credit sau o adresă cu numărul contractului"})
        for c in conflicts:
            problems.append({"kind": "conflict", "area": "documents", "what": f"{c['label'].lower()} diferă între documente: "
                             + " vs ".join(f"{v['value']} ({v['doc']})" for v in c["values"]),
                             "ask": f"confirmarea creditorului pentru {c['label'].lower()}"})
        for i, f in zip(ids, per_doc):
            for k in EXPECTED[docs[i]["doc_type"]]:
                if k not in f:
                    problems.append({"kind": "unread", "area": "documents", "field": k,
                                     "what": f"{FIELD_RO[k].lower()} nu s-a putut citi din {docs[i]['filename']}; confirmați pe document",
                                     "ask": None})
            if docs[i].get("ocr"):
                for k in OCR_CONFIRM:
                    if k in f:
                        problems.append({"kind": "ocr", "area": "documents", "field": k,
                                         "what": f"{FIELD_RO[k].lower()} {f[k]['value']} citit prin OCR din {docs[i]['filename']}; confirmați pe original",
                                         "ask": None})
        cnp = (summary.get("cnp") or {}).get("value")
        if people and cnp and cnp not in people:
            problems.append({"kind": "other_person", "area": "documents", "what": f"creditul e pe numele altei persoane (CNP {cnp})", "ask": None})
        lender = (summary.get("lender") or {}).get("value") or "creditor necunoscut"
        number = (summary.get("contract_number") or {}).get("value") or "fără număr"
        out.append({"n": n, "title": f"{lender}, contract {number}", "documents": [docs[i]["filename"] for i in ids],
                    "fields": summary, "balance_age_days": age, "conflicts": conflicts, "problems": problems,
                    "owner": people.get(cnp, {}).get("name") if cnp else None, "ok": not problems})
    return out


def totals(items: list[dict]) -> dict:
    from decimal import Decimal
    bal = [Decimal(x["fields"]["balance"]["value"]) for x in items if "balance" in x["fields"]]
    return {"loans": len(items), "with_problems": sum(not x["ok"] for x in items), "balance_total": f"{sum(bal, Decimal(0)):.2f}" if bal else None}
