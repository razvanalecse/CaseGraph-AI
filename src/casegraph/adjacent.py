"""Adjacent daily tasks around document verification, done by deterministic agents (no paid AI):

  cash-flow analyst      salary regularity, existing loan and leasing instalments, rent, risky payments
  eligibility calculator eligible income and debt-service-to-income (DSTI) against the BNR limits
  sanctions screening    applicant and employer against the EU consolidated financial sanctions list
  ANAF employer check    the employer's CUI in the public ANAF register: active, VAT, official name

They prepare figures and flags for the analyst. None of them approves or rejects a loan.
"""
from __future__ import annotations

import json
import re
import statistics
import unicodedata
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from difflib import SequenceMatcher
from functools import lru_cache

from casegraph import store
from casegraph.config import ROOT

SANCTIONS_XML = ROOT / "data" / "external" / "sanctions" / "eu_consolidated.xml"
ANAF_URL = "https://webservicesp.anaf.ro/api/PlatitorTvaRest/v9/tva"


def fold(t: str) -> str:
    t = "".join(c for c in unicodedata.normalize("NFD", t or "") if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]", " ", t.lower())).strip()


# ------------------------------------------------------------------ cash-flow analyst

DEBT = re.compile(r"\b(rata|rate|credit|leasing|ifn|imprumut|card de credit|overdraft|tbi|mokka|provident|iute|viva credit|"
                  r"credius|ferratum|creditprime|cetelem|brd finance|unicredit consumer)\b")
RISK = {"jocuri de noroc / pariuri": re.compile(r"\b(casino|cazino|bet|betano|superbet|netbet|maxbet|casa pariurilor|fortuna|"
                                                 r"pariuri|poker|slot|unibet|mozzart|stanleybet|admiral)\b"),
        "credit rapid (IFN)": re.compile(r"\b(credit rapid|provident|iute credit|viva credit|credius|ferratum|creditprime|"
                                          r"mokka|axi card)\b"),
        "plăți respinse / returnate": re.compile(r"\b(retur|refuz|respins|returned|chargeback|insuficient)\b"),
        "executare silită / poprire": re.compile(r"\b(poprire|executare|executor|anaf poprire)\b")}
RENT = re.compile(r"\b(chirie|rent)\b")
SALARY = re.compile(r"\b(salar|drepturi salariale|indemniz|stat de plata|bonus)\w*")


def cashflow(result: dict) -> dict:
    txs = [t for t in result.get("transactions", []) if t.get("state") != "superseded"]
    employer = next((c["value"] for c in result.get("claims", []) if c["key"] == "employer_name"), "")
    emp = fold(employer).split()
    emp_key = " ".join(w for w in emp if w not in ("srl", "sa", "s", "a", "s r l", "ltd"))[:20]
    months: dict[str, Decimal] = defaultdict(Decimal)
    salary_tx, debts, rent, flags, cash_out = [], defaultdict(list), [], defaultdict(list), Decimal(0)
    total_in, total_out = Decimal(0), Decimal(0)
    for t in txs:
        amt = Decimal(str(t["amount"]))
        text = fold(f"{t.get('counterparty', '')} {t.get('description', '')}")
        if amt > 0:
            total_in += amt
            if (emp_key and emp_key in text) or SALARY.search(text):
                salary_tx.append(t)
                months[t["booked_on"][:7]] += amt
        else:
            total_out += -amt
            if DEBT.search(text):
                creditor = re.split(r"\s+-\s+|\s{2,}", t.get("counterparty") or t.get("description") or "?")[0].strip()[:40]
                debts[creditor].append((t["booked_on"], -amt))
            if RENT.search(text):
                rent.append(-amt)
            if "atm" in text or "numerar" in text:
                cash_out += -amt
        for label, rx in RISK.items():
            if rx.search(text):
                flags[label].append({"date": t["booked_on"], "amount": str(amt), "text": (t.get("description") or "")[:60]})
    monthly = [v for _, v in sorted(months.items())]
    avg = sum(monthly) / len(monthly) if monthly else Decimal(0)
    stability = None
    if len(monthly) >= 2 and avg:
        stability = float(1 - (statistics.pstdev([float(v) for v in monthly]) / float(avg)))
    obligations = []
    for creditor, items in debts.items():
        amounts = [a for _, a in items]
        obligations.append({"creditor": creditor, "payments": len(items), "monthly": str(round(statistics.median(amounts), 2)),
                            "recurring": len(items) >= 2 or len({d[:7] for d, _ in items}) >= 1})
    obligations.sort(key=lambda o: -Decimal(o["monthly"]))
    # proofs of payment in the case: does each one show up in the statement (same amount, within 2 days)?
    proofs = []
    by_doc: dict[str, dict] = defaultdict(dict)
    for c in result.get("claims", []):
        if c["doc_type"] == "payment_confirmation":
            by_doc[c["doc_id"]][c["key"]] = c["value"]
    for doc_id, p in by_doc.items():
        amt, when = p.get("amount"), p.get("value_date")
        seen = None
        if amt and when and txs:
            d0 = date.fromisoformat(when)
            seen = next((t for t in txs if abs(abs(Decimal(str(t["amount"]))) - Decimal(amt)) < Decimal("0.01")
                         and abs((date.fromisoformat(t["booked_on"]) - d0).days) <= 2), None)
        accounts = {c["value"] for c in result.get("claims", []) if c["key"] == "iban" and c["doc_type"] == "bank_statement"}
        proofs.append({"doc_id": doc_id, "amount": amt, "date": when, "status": p.get("status"), "type": p.get("transfer_type"),
                       "payee": p.get("payee_name"), "direction": p.get("direction"), "card": bool(p.get("card_last4")),
                       "from_statement_account": (p["payer_iban"] in accounts) if p.get("payer_iban") and accounts else None,
                       "in_statement": None if not txs else bool(seen), "matched_tx": seen["tx_id"] if seen else None})
    return {"salary_months": [{"month": m, "amount": str(v)} for m, v in sorted(months.items())],
            "avg_salary_received": str(round(avg, 2)), "salary_stability": round(stability, 3) if stability is not None else None,
            "obligations": obligations, "monthly_obligations": str(round(sum(Decimal(o["monthly"]) for o in obligations), 2)),
            "rent": str(round(statistics.median(rent), 2)) if rent else None,
            "risk_flags": {k: v for k, v in flags.items()}, "cash_withdrawn": str(round(cash_out, 2)),
            "total_in": str(round(total_in, 2)), "total_out": str(round(total_out, 2)), "transactions": len(txs),
            "payment_proofs": proofs}


# ------------------------------------------------------------------ eligibility (BNR limits)

DSTI = {("RON", False): Decimal("0.40"), ("RON", True): Decimal("0.45"), ("EUR", False): Decimal("0.20"), ("EUR", True): Decimal("0.25")}


def annuity(principal: Decimal, annual_rate: Decimal, months: int) -> Decimal:
    r = annual_rate / 100 / 12
    if r == 0:
        return principal / months
    return principal * r / (1 - (1 + r) ** -months)


def eligibility(result: dict, cash: dict, amount: float | None = None, months: int = 60, rate: float = 9.5,
                currency: str = "RON", first_home: bool = False) -> dict:
    """Eligible income = the lower of the payslip net and the average salary actually received (prudent);
    DSTI = (existing instalments + new instalment) / eligible income, against the BNR limit for the currency."""
    net = next((Decimal(c["value"]) for c in result.get("claims", []) if c["doc_type"] == "payslip" and c["key"] == "net"), None)
    received = Decimal(cash["avg_salary_received"]) if cash.get("avg_salary_received") else None
    candidates = [v for v in (net, received) if v]
    income = min(candidates) if candidates else Decimal(0)
    limit = DSTI[(currency if currency in ("RON", "EUR") else "EUR", first_home)]
    existing = Decimal(cash.get("monthly_obligations") or 0)
    room = max(income * limit - existing, Decimal(0))
    r = Decimal(str(rate)) / 100 / 12
    max_principal = room * (1 - (1 + r) ** -months) / r if r else room * months
    out = {"income_payslip": str(net) if net else None, "income_received": str(received) if received else None,
           "eligible_income": str(round(income, 2)), "basis": "minimul dintre netul de pe fluturaș și media încasată",
           "dsti_limit": float(limit), "existing_instalments": str(existing), "max_new_instalment": str(round(room, 2)),
           "max_principal": str(round(max_principal, 0)), "params": {"months": months, "rate": rate, "currency": currency, "first_home": first_home}}
    if amount:
        inst = annuity(Decimal(str(amount)), Decimal(str(rate)), months)
        dsti = (inst + existing) / income if income else None
        out |= {"requested_amount": amount, "new_instalment": str(round(inst, 2)),
                "dsti": round(float(dsti), 4) if dsti is not None else None,
                "within_limit": bool(dsti is not None and dsti <= limit)}
    return out


# ------------------------------------------------------------------ EU sanctions screening

@lru_cache(maxsize=1)
def sanctions_index() -> list[dict]:
    if not SANCTIONS_XML.exists():
        return []
    ns = "{http://eu.europa.ec/fpi/fsd/export}"
    out = []
    for _, el in ET.iterparse(SANCTIONS_XML, events=("end",)):
        if el.tag != ns + "sanctionEntity":
            continue
        st = el.find(ns + "subjectType")
        kind = st.get("code") if st is not None else ""
        reg = el.find(ns + "regulation")
        names = {a.get("wholeName") for a in el.findall(ns + "nameAlias") if a.get("wholeName")}
        for n in names:
            out.append({"name": n, "key": fold(n), "type": kind, "ref": el.get("euReferenceNumber"),
                        "programme": reg.get("programme") if reg is not None else None})
        el.clear()
    return out


def screen(names: list[str], threshold: float = 0.86) -> dict:
    """Fuzzy match on whole names, word order ignored. A hit is a lead for compliance, not a finding."""
    idx = sanctions_index()
    hits = []
    for n in {x for x in names if x}:
        k = fold(n)
        toks = sorted(k.split())
        if len(k) < 5:
            continue
        for e in idx:
            if e["key"][:1] not in {t[:1] for t in toks} and toks[0][:1] not in e["key"]:
                continue
            etoks = set(e["key"].split())
            if len(toks) >= 2 and all(t in etoks for t in toks):
                s = 0.92                               # every word of the name appears in the listed name (middle names omitted)
            else:
                s = max(SequenceMatcher(None, " ".join(toks), " ".join(sorted(etoks))).ratio(),
                        SequenceMatcher(None, k, e["key"]).ratio())
            if s >= threshold:
                hits.append({"query": n, "match": e["name"], "score": round(s, 3), "type": e["type"], "ref": e["ref"], "programme": e["programme"]})
    hits.sort(key=lambda h: -h["score"])
    return {"screened": sorted({x for x in names if x}), "list_entries": len(idx), "hits": hits[:20],
            "source": "Lista consolidată UE a sancțiunilor financiare (FSF)"}


# ------------------------------------------------------------------ ANAF employer check

def anaf_check(cui: str | None, employer_name: str | None, url: str = ANAF_URL, cache: bool = True) -> dict:
    """Public ANAF register (free web service), cached for a day. Fictitious CUIs from demo cases are
    reported as not found, which is correct. `url` and `cache=False` let the resilience page reach a dead address."""
    if not cui:
        return {"status": "fără CUI în dosar"}
    cui = re.sub(r"\D", "", cui)
    row = None
    if cache:
        with store.connect() as con:
            con.execute("CREATE TABLE IF NOT EXISTS anaf_cache (cui TEXT PRIMARY KEY, at TEXT, payload TEXT)")
            row = con.execute("SELECT at, payload FROM anaf_cache WHERE cui=?", (cui,)).fetchone()
    if row and row["at"] > (datetime.now() - timedelta(days=1)).isoformat():
        data = json.loads(row["payload"])
    else:
        try:
            req = urllib.request.Request(url, data=json.dumps([{"cui": int(cui), "data": date.today().isoformat()}]).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            data = json.loads(urllib.request.urlopen(req, timeout=15).read())
        except urllib.error.HTTPError as e:
            if e.code == 404:                       # ANAF answers 404 for CUIs it does not know
                data = {"found": [], "notFound": [cui]}
            else:
                return {"status": "ANAF indisponibil", "error": f"HTTP {e.code}"}
        except Exception as e:
            return {"status": "ANAF indisponibil", "error": str(e)[:120]}
        if cache:
            with store.connect() as con:
                con.execute("INSERT OR REPLACE INTO anaf_cache VALUES (?,?,?)", (cui, datetime.now().isoformat(), json.dumps(data)))
    found = (data.get("found") or [])
    if not found:
        return {"status": "negăsit în registrul ANAF", "cui": cui, "found": False}
    g = found[0].get("date_generale", {})
    inactive = found[0].get("stare_inactiv", {}) or {}
    tva = found[0].get("inregistrare_scop_Tva", {}) or {}
    official = g.get("denumire", "")
    sim = SequenceMatcher(None, fold(official), fold(employer_name or "")).ratio() if employer_name else None
    m = re.search(r"(\d{2})\.(\d{2})\.(\d{4})", g.get("stare_inregistrare") or "")
    since = date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else None
    age_years = round((date.today() - since).days / 365.25, 1) if since else None
    radiat = bool(inactive.get("dataRadiere")) or "RADIERE" in (g.get("stare_inregistrare") or "").upper()
    flags = []
    if radiat:
        flags.append("firmă radiată")
    if inactive.get("statusInactivi"):
        flags.append("inactivă fiscal")
    if age_years is not None and age_years < 1:
        flags.append("înființată de mai puțin de un an")
    return {"status": "găsit", "found": True, "cui": cui, "name": official, "address": g.get("adresa"),
            "registration": g.get("stare_inregistrare"), "registered_since": since.isoformat() if since else None,
            "age_years": age_years, "legal_form": g.get("forma_juridica"), "inactive": bool(inactive.get("statusInactivi")),
            "radiated": radiat, "vat": bool(tva.get("scpTVA")),
            "vat_on_cash": bool((found[0].get("inregistrare_RTVAI") or {}).get("statusTvaIncasare")),
            "split_vat": bool((found[0].get("inregistrare_SplitTVA") or {}).get("statusSplitTVA")),
            "e_invoice": bool(g.get("statusRO_e_Factura")), "flags": flags,
            "name_match": round(sim, 2) if sim is not None else None, "name_ok": sim is None or sim >= 0.8}


RO_BANKS = {"BTRL": "Banca Transilvania", "RNCB": "BCR", "BRDE": "BRD - Groupe Société Générale", "INGB": "ING Bank",
            "RZBR": "Raiffeisen Bank", "BACX": "UniCredit Bank", "CECE": "CEC Bank", "OTPV": "OTP Bank", "PIRB": "First Bank",
            "BPOS": "Banca Românească", "CARP": "Patria Bank", "EGNA": "Vista Bank", "LIBR": "Libra Internet Bank",
            "BREL": "Libra Internet Bank", "PORL": "ProCredit Bank", "MIND": "ProCredit Bank", "TREZ": "Trezoreria Statului",
            "CRCO": "Banca Centrală Cooperatistă CreditCoop", "BITR": "BCR Banca pentru Locuințe", "UGBI": "Garanti BBVA",
            "WBAN": "Intesa Sanpaolo", "BUCU": "Alpha Bank", "DAFB": "Banca Comercială Feroviara", "REVO": "Revolut Bank",
            "NBOR": "Banca Națională a României", "XTST": "bancă de test (dosar demo)"}


def iban_bank(iban: str | None) -> dict:
    """The bank behind a Romanian IBAN (characters 5-8 are the bank code)."""
    if not iban:
        return {}
    i = re.sub(r"\s", "", iban).upper()
    if not i.startswith("RO") or len(i) < 8:
        return {"iban": i, "bank": None, "country": i[:2]}
    return {"iban": i, "code": i[4:8], "bank": RO_BANKS.get(i[4:8], "cod de bancă necunoscut")}


def analyse(case_id: str, amount: float | None = None, months: int = 60, rate: float = 9.5, currency: str = "RON",
            first_home: bool = False) -> dict:
    r = store.latest_result(case_id)
    if not r:
        raise KeyError(case_id)
    cash = cashflow(r)
    names = [c["value"] for c in r["claims"] if c["key"] in ("person_name", "holder_name")]
    employer = next((c["value"] for c in r["claims"] if c["key"] == "employer_name"), None)
    cui = next((c["value"] for c in r["claims"] if c["key"] == "employer_cui"), None)
    anaf = anaf_check(cui, employer)
    start = next((c["value"] for c in r["claims"] if c["key"] == "employment_start"), None)
    if anaf.get("registered_since") and start and start < anaf["registered_since"]:
        anaf.setdefault("flags", []).append(f"angajare din {start}, înainte de înființarea firmei ({anaf['registered_since']})")
    ibans = sorted({c["value"] for c in r["claims"] if c["key"] == "iban"})
    return {"cashflow": cash, "eligibility": eligibility(r, cash, amount, months, rate, currency, first_home),
            "sanctions": screen(names + ([employer] if employer else [])),
            "anaf": anaf, "banks": [iban_bank(i) for i in ibans], "case_id": case_id}
