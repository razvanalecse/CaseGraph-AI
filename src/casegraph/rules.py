"""The 15 deterministic consistency rules (R01-R15).

Each rule returns pass / fail / missing / not_applicable. "missing" means the
evidence needed to decide is absent; it is never treated as a contradiction.
Rules are strict on purpose: legitimate explanations (split payments, late
payment, gross vs net, ...) are the job of hypothesis testing, not of rules.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

import re

from casegraph import romania as ro
from casegraph.romania import fold
from casegraph.config import load_config
from casegraph.models import Claim, RuleResult, Transaction
from casegraph.resolve import Resolution, is_employer_tx


@dataclass
class CaseView:
    claims: list[Claim]
    transactions: list[Transaction]
    resolution: Resolution
    case_date: date
    name_only: bool = False
    by_type: dict[str, dict[str, Claim]] = field(default_factory=dict)

    def __post_init__(self):
        """When several documents of one type exist (e.g. a complete statement
        uploaded later), rules read the primary one: for statements the widest
        period, otherwise the most recently added document."""
        docs: dict[str, dict[str, dict[str, Claim]]] = {}
        for c in self.claims:
            docs.setdefault(c.doc_type, {}).setdefault(c.doc_id, {})[c.key] = c
        self.by_type = {}
        self.primary = {}
        for t, by_doc in docs.items():
            if t == "bank_statement":
                def span(d):
                    cl = by_doc[d]
                    if "period_start" in cl and "period_end" in cl:
                        return ((cl["period_end"].as_date() - cl["period_start"].as_date()).days, d)
                    return (-1, d)
                best = max(by_doc, key=span)
            else:
                best = max(by_doc)
            self.primary[t] = best
            self.by_type[t] = by_doc[best]
        if "bank_statement" in self.primary:
            self.transactions = [t for t in self.transactions if t.doc_id == self.primary["bank_statement"]]

    def get(self, doc_type: str, key: str) -> Claim | None:
        return self.by_type.get(doc_type, {}).get(key)

    def has_doc(self, doc_type: str) -> bool:
        return doc_type in self.by_type

    def doc_id(self, doc_type: str) -> str | None:
        d = self.by_type.get(doc_type)
        return next(iter(d.values())).doc_id if d else None

    # ---- pay window helpers
    def pay_month(self) -> date | None:
        c = self.get("payslip", "pay_month")
        if not c:
            return None
        y, m = (int(x) for x in c.value.split("-"))
        return date(y, m, 1)

    def pay_window(self, extended: bool = False) -> tuple[date, date] | None:
        pm = self.pay_month()
        if not pm:
            return None
        cfg = load_config()["pay_window"]
        nxt = date(pm.year + pm.month // 12, pm.month % 12 + 1, 1)
        start, end = pm.replace(day=cfg["start_day"]), nxt.replace(day=cfg["end_day"])
        if extended:
            end = end + timedelta(days=cfg["extended_days"])
        return start, end

    def statement_period(self) -> tuple[date, date] | None:
        a, b = self.get("bank_statement", "period_start"), self.get("bank_statement", "period_end")
        return (a.as_date(), b.as_date()) if a and b else None

    def reversed_credits(self) -> set[str]:
        """Credits cancelled by a matching debit (storno / retur) within five days."""
        out = set()
        rev = [t for t in self.transactions if t.amount < 0 and re.search(r"storno|retur|anular", fold(t.description))]
        for c in self.transactions:
            if c.amount > 0 and any(-d.amount == c.amount and 0 <= (d.booked_on - c.booked_on).days <= 5 for d in rev):
                out.add(c.tx_id)
        return out

    def employer_credits(self, start: date, end: date) -> list[Transaction]:
        gone = self.reversed_credits()
        return [t for t in self.transactions
                if start <= t.booked_on <= end and t.tx_id not in gone
                and is_employer_tx(t, self.resolution.employer_names, self.name_only)]


def tol_received(net: Decimal) -> Decimal:
    cfg = load_config()["tolerances"]
    return max(net * Decimal(str(cfg["received_rel"])), Decimal(str(cfg["received_abs_ron"])))


def _ids(*claims) -> list[str]:
    return [c.claim_id for c in claims if c is not None]


def r01_cnp(v: CaseView) -> RuleResult:
    cnp, birth = v.get("id_record", "cnp"), v.get("id_record", "birth_date")
    if not cnp:
        return RuleResult(rule_id="R01", outcome="missing", message="Fișa KYC nu conține CNP.")
    bad = [c for c in v.claims if c.key == "cnp" and not ro.cnp_is_valid(c.value)]
    if bad:
        return RuleResult(rule_id="R01", outcome="fail", claim_ids=_ids(*bad), message="Cifra de control a CNP-ului e invalidă.")
    if birth and ro.cnp_birth_date(cnp.value) != birth.as_date():
        return RuleResult(rule_id="R01", outcome="fail", claim_ids=_ids(cnp, birth),
                          message="Data nașterii din CNP diferă de cea din fișa KYC.")
    return RuleResult(rule_id="R01", outcome="pass", claim_ids=_ids(cnp, birth), message="CNP valid.")


def r02_person(v: CaseView) -> RuleResult:
    lv = {d: l for d, l in v.resolution.person_level.items()
          if not d.endswith("bank_statement")}
    ids = [c.claim_id for c in v.claims if c.key in ("person_name", "cnp") and c.doc_id in lv]
    ids += _ids(v.get("id_record", "cnp"))
    if not lv:
        return RuleResult(rule_id="R02", outcome="missing", message="Niciun document nu numește solicitantul.")
    if "conflict" in lv.values():
        return RuleResult(rule_id="R02", outcome="fail", claim_ids=ids, detail=lv,
                          message="Un document identifică o altă persoană.")
    weak = [d for d, l in lv.items() if l != "identifier"]
    if weak:
        return RuleResult(rule_id="R02", outcome="missing", claim_ids=ids, detail=lv,
                          message=f"Fără legătură prin CNP pentru: {', '.join(weak)}.")
    return RuleResult(rule_id="R02", outcome="pass", claim_ids=ids, detail=lv,
                      message="Solicitantul e legat prin CNP pe toate documentele.")


def r03_employer(v: CaseView) -> RuleResult:
    lv = v.resolution.employer_level
    ids = [c.claim_id for c in v.claims if c.key in ("employer_name", "employer_cui")]
    if not lv or not v.has_doc("employment_contract"):
        return RuleResult(rule_id="R03", outcome="missing", message="Angajatorul nu apare în contract și în celelalte documente.")
    if "conflict" in lv.values():
        return RuleResult(rule_id="R03", outcome="fail", claim_ids=ids, detail=lv,
                          message="Identitatea angajatorului diferă între documente.")
    if any(l in ("weak", "none") for l in lv.values()):
        return RuleResult(rule_id="R03", outcome="missing", claim_ids=ids, detail=lv,
                          message="Angajatorul nu a putut fi identificat pe unele documente.")
    return RuleResult(rule_id="R03", outcome="pass", claim_ids=ids, detail=lv, message="Același angajator pe toate documentele.")


def r04_account(v: CaseView) -> RuleResult:
    st, kyc = v.get("bank_statement", "iban"), v.get("id_record", "iban")
    if not st or not kyc:
        return RuleResult(rule_id="R04", outcome="missing", claim_ids=_ids(st, kyc), message="Lipsește IBAN-ul.")
    if not ro.iban_is_valid(st.value) or st.value != kyc.value:
        return RuleResult(rule_id="R04", outcome="fail", claim_ids=_ids(st, kyc),
                          message="IBAN-ul extrasului e invalid sau nu e contul declarat.")
    return RuleResult(rule_id="R04", outcome="pass", claim_ids=_ids(st, kyc), message="Extrasul e pentru contul declarat.")


def r05_declared(v: CaseView) -> RuleResult:
    cert, net, gross = v.get("salary_certificate", "declared_income"), v.get("payslip", "net"), v.get("payslip", "gross")
    if not cert or not net:
        return RuleResult(rule_id="R05", outcome="missing", claim_ids=_ids(cert, net), message="Lipsește salariul declarat sau cel de pe fluturaș.")
    ids = _ids(cert, net)
    if cert.currency and net.currency and cert.currency != net.currency:
        return RuleResult(rule_id="R05", outcome="missing", claim_ids=ids,
                          detail={"cert_currency": cert.currency, "payslip_currency": net.currency},
                          message="Sume în monede diferite; nu se pot compara fără curs valutar.")
    ref = gross if cert.basis == "gross" and gross else net
    diff = cert.money() - ref.money()
    tol = Decimal(str(load_config()["tolerances"]["declared_vs_payslip_ron"]))
    detail = {"declared": str(cert.money()), "compared_with": ref.key, "payslip": str(ref.money()),
              "difference": str(diff), "declared_basis": cert.basis}
    if abs(diff) <= tol:
        return RuleResult(rule_id="R05", outcome="pass", claim_ids=_ids(cert, ref), detail=detail,
                          message="Salariul declarat coincide cu fluturașul.")
    return RuleResult(rule_id="R05", outcome="fail", claim_ids=_ids(cert, ref), detail=detail,
                      message=f"Salariul declarat diferă de {ref.key} de pe fluturaș cu {diff}.")


def _gross_ron(g: Claim, fx: Claim | None) -> Decimal | None:
    """Gross in RON for the minimum-wage threshold: the payslip's own rate when printed, else a prudent floor
    rate from the config (a low rate can only make the salary look closer to the minimum); None when unknown."""
    if g.currency in (None, "RON"):
        return g.money()
    if fx:
        return g.money() * fx.money()
    floor = load_config().get("fx_floor_ron", {}).get(g.currency)
    return g.money() * Decimal(str(floor)) if floor else None


def r06_gross_net(v: CaseView) -> RuleResult:
    g, n = v.get("payslip", "gross"), v.get("payslip", "net")
    if not g or not n:
        return RuleResult(rule_id="R06", outcome="missing", claim_ids=_ids(g, n), message="Lipsește brutul sau netul de pe fluturaș.")
    # The historic standard scenario remains reproducible, but printed deductions and
    # explicitly special fiscal profiles must not be judged using a zero-deduction formula.
    from casegraph.integrity import minimum_wage, payroll_check
    claims = [c for c in v.claims if c.doc_id == g.doc_id]
    check = payroll_check(claims)
    deduction = v.get("payslip", "personal_deduction")
    special = any(v.get("payslip", k) for k in ("cas_base", "cass_base", "tax_exempt", "other_deductions", "fiscal_profile"))
    minimum = minimum_wage(v.pay_month() or v.case_date)
    has_net_calculation = any(x['key'] == 'net' and x['label'].startswith('Net ·') for x in check['checks'])
    gross_ron = _gross_ron(g, v.get("payslip", "fx_rate"))
    near_minimum = gross_ron is None or minimum is not None and gross_ron <= minimum + 2000
    if minimum is None or special and check['status'] == 'incomplete' or near_minimum and not has_net_calculation:
        return RuleResult(rule_id="R06", outcome="missing", claim_ids=_ids(g, n, deduction),
                          detail={"payroll": check}, message="Context fiscal incomplet; netul nu poate fi validat cu formula standard.")
    rates = dict(load_config()["payroll"])
    if deduction:
        rates['personal_deduction'] = str(deduction.money())
    b = ro.payroll_breakdown(g.money(), rates)
    calculated = next((x for x in check['checks'] if x['key'] == 'net' and x['label'].startswith('Net ·')), None)
    expected = Decimal(calculated['expected']) if calculated else b['net']
    diff = n.money() - expected
    tol = Decimal(str(load_config()["tolerances"]["gross_to_net_ron"]))
    detail = {"expected_net": str(expected), "stated_net": str(n.money()), "difference": str(diff),
              "payroll": check, "scope": "Formula standard; excepțiile fiscale și dreptul la deduceri necesită documente."}
    ok = abs(diff) <= tol
    return RuleResult(rule_id="R06", outcome="pass" if ok else "fail", claim_ids=_ids(g, n, deduction), detail=detail,
                      message="Netul corespunde formulei pentru datele fiscale disponibile." if ok else f"Netul diferă de netul calculat cu {diff}.")


def r07_received(v: CaseView) -> RuleResult:
    net, w, sp = v.get("payslip", "net"), v.pay_window(), v.statement_period()
    if not net or not w or not sp:
        return RuleResult(rule_id="R07", outcome="missing", claim_ids=_ids(net), message="Lipsește fluturașul sau extrasul.")
    st_cur = v.transactions[0].currency if v.transactions else None
    if net.currency and st_cur and net.currency != st_cur:
        return RuleResult(rule_id="R07", outcome="missing", claim_ids=_ids(net), message="Moneda extrasului diferă de cea a fluturașului.")
    credits = v.employer_credits(*w)
    tol = tol_received(net.money())
    match = [t for t in credits if abs(t.amount - net.money()) <= tol]
    detail = {"window": [w[0].isoformat(), w[1].isoformat()], "net": str(net.money()),
              "employer_credits": [str(t.amount) for t in credits]}
    if match:
        return RuleResult(rule_id="R07", outcome="pass", claim_ids=_ids(net), tx_ids=[match[0].tx_id], detail=detail,
                          message="Am găsit încasarea salariului egală cu netul de pe fluturaș.")
    covered = sp[0] <= w[0] and sp[1] >= w[1]
    if not covered:
        return RuleResult(rule_id="R07", outcome="missing", claim_ids=_ids(net), tx_ids=[t.tx_id for t in credits],
                          detail=detail, message="Extrasul nu acoperă toată fereastra de plată.")
    return RuleResult(rule_id="R07", outcome="fail", claim_ids=_ids(net), tx_ids=[t.tx_id for t in credits], detail=detail,
                      message="Nicio încasare unică de la angajator nu egalează netul în fereastra de plată.")


def r08_start(v: CaseView) -> RuleResult:
    a, b = v.get("employment_contract", "employment_start"), v.get("salary_certificate", "employment_start")
    if not a or not b:
        return RuleResult(rule_id="R08", outcome="missing", claim_ids=_ids(a, b), message="Lipsește data angajării.")
    ok = a.value == b.value
    return RuleResult(rule_id="R08", outcome="pass" if ok else "fail", claim_ids=_ids(a, b),
                      detail={"contract": a.value, "certificate": b.value},
                      message="Datele de angajare coincid." if ok else "Data angajării diferă între contract și adeverință.")


def r09_active(v: CaseView) -> RuleResult:
    a, iss = v.get("employment_contract", "employment_start"), v.get("salary_certificate", "issue_date")
    end = v.get("employment_contract", "employment_end")
    if not a or not iss:
        return RuleResult(rule_id="R09", outcome="missing", claim_ids=_ids(a, iss), message="Lipsesc datele.")
    if end and end.as_date() < iss.as_date():
        return RuleResult(rule_id="R09", outcome="fail", claim_ids=_ids(end, iss),
                          detail={"contract_end": end.value, "certificate_issued": iss.value},
                          message=f"Contractul a încetat pe {end.value}, înainte de emiterea adeverinței ({iss.value}).")
    ok = a.as_date() <= iss.as_date()
    return RuleResult(rule_id="R09", outcome="pass" if ok else "fail", claim_ids=_ids(a, iss),
                      message="Angajarea a început înaintea emiterii adeverinței." if ok else "Adeverința e anterioară angajării.")


def r10_validity(v: CaseView) -> RuleResult:
    iss, idv = v.get("salary_certificate", "issue_date"), v.get("id_record", "id_valid_until")
    if not iss:
        return RuleResult(rule_id="R10", outcome="missing", claim_ids=_ids(idv), message="Lipsește data emiterii adeverinței.")
    max_age = load_config()["tolerances"]["certificate_max_age_days"]
    age = (v.case_date - iss.as_date()).days
    detail = {"certificate_age_days": age, "max_age_days": max_age, "case_date": v.case_date.isoformat()}
    if age > max_age:
        return RuleResult(rule_id="R10", outcome="fail", claim_ids=_ids(iss), detail=detail,
                          message=f"Adeverința are {age} zile (limita e {max_age}).")
    if idv and idv.as_date() < v.case_date:
        return RuleResult(rule_id="R10", outcome="fail", claim_ids=_ids(idv), detail=detail, message="Actul de identitate a expirat.")
    return RuleResult(rule_id="R10", outcome="pass", claim_ids=_ids(iss, idv), detail=detail, message="Documentele sunt în termen de valabilitate.")


def r11_coverage(v: CaseView) -> RuleResult:
    w, sp = v.pay_window(), v.statement_period()
    ids = _ids(v.get("bank_statement", "period_start"), v.get("bank_statement", "period_end"), v.get("payslip", "pay_month"))
    if not w or not sp:
        return RuleResult(rule_id="R11", outcome="missing", claim_ids=ids, message="Lipsește luna de plată sau perioada extrasului.")
    ok = sp[0] <= w[0] and sp[1] >= w[1]
    return RuleResult(rule_id="R11", outcome="pass" if ok else "missing", claim_ids=ids,
                      detail={"window": [w[0].isoformat(), w[1].isoformat()], "statement": [sp[0].isoformat(), sp[1].isoformat()]},
                      message="Extrasul acoperă fereastra de plată." if ok else "Extrasul nu acoperă perioada în care trebuia plătit salariul.")


def r12_currency(v: CaseView) -> RuleResult:
    curs = {c.currency for c in v.claims if c.currency and c.key in ("declared_income", "net")}
    curs |= {t.currency for t in v.transactions}
    fx = v.get("payslip", "fx_rate")
    if len(curs) <= 1:
        return RuleResult(rule_id="R12", outcome="pass", message="O singură monedă.")
    if fx:
        return RuleResult(rule_id="R12", outcome="pass", claim_ids=_ids(fx), message="Cursul valutar e documentat.")
    ids = _ids(v.get("salary_certificate", "declared_income"), v.get("payslip", "net"))
    return RuleResult(rule_id="R12", outcome="missing", claim_ids=ids, detail={"currencies": sorted(curs)},
                      message="Mai multe monede și niciun curs documentat.")


def r13_period(v: CaseView) -> RuleResult:
    a, b = v.get("salary_certificate", "reference_month"), v.get("payslip", "pay_month")
    if not a or not b:
        return RuleResult(rule_id="R13", outcome="missing", claim_ids=_ids(a, b), message="Lipsește luna de referință.")
    ok = a.value == b.value
    return RuleResult(rule_id="R13", outcome="pass" if ok else "missing", claim_ids=_ids(a, b),
                      detail={"certificate": a.value, "payslip": b.value},
                      message="Aceeași lună de referință." if ok else "Adeverința și fluturașul se referă la luni diferite.")


def r14_balance(v: CaseView) -> RuleResult:
    o, c = v.get("bank_statement", "opening_balance"), v.get("bank_statement", "closing_balance")
    if not o or not c:
        return RuleResult(rule_id="R14", outcome="missing", claim_ids=_ids(o, c), message="Soldurile lipsesc.")
    total = sum((t.amount for t in v.transactions), Decimal(0))
    gap = c.money() - (o.money() + total)
    ok = abs(gap) <= Decimal(str(load_config()["tolerances"]["balance_ron"]))
    return RuleResult(rule_id="R14", outcome="pass" if ok else "fail", claim_ids=_ids(o, c),
                      detail={"gap": str(gap), "transactions": len(v.transactions)},
                      message="Soldurile se reconciliază." if ok else f"Soldurile nu se reconciliază; diferență {gap}.")


def r15_income_history(v: CaseView) -> RuleResult:
    """Every month of a multi-month income history that the statement covers must
    match the employer credits received for that month."""
    h = v.get("salary_certificate", "income_history")
    if not h:
        return RuleResult(rule_id="R15", outcome="not_applicable", message="Adeverința nu are istoric pe mai multe luni.")
    sp = v.statement_period()
    hist = [(date(int(m[:4]), int(m[5:7]), 1), Decimal(n)) for m, n in (x.split("=") for x in h.value.split(";"))]
    cfg = load_config()["pay_window"]
    checked, bad, detail = 0, [], {}
    for m, net in hist:
        nxt = date(m.year + m.month // 12, m.month % 12 + 1, 1)
        w = (m.replace(day=cfg["start_day"]), nxt.replace(day=cfg["end_day"]))
        if not sp or not (sp[0] <= w[0] and sp[1] >= w[1]):
            continue
        got = sum((t.amount for t in v.employer_credits(*w)), Decimal(0))
        checked += 1
        detail[m.strftime("%Y-%m")] = {"declared": str(net), "received": str(got)}
        if abs(got - net) > tol_received(net):
            bad.append(m.strftime("%Y-%m"))
    detail["months_in_history"] = len(hist)
    if checked == 0:
        return RuleResult(rule_id="R15", outcome="pass", claim_ids=[h.claim_id], detail=detail,
                          message=f"Istoric de {len(hist)} luni; extrasul nu acoperă lunile anterioare (nimic de comparat).")
    if bad:
        return RuleResult(rule_id="R15", outcome="fail", claim_ids=[h.claim_id], detail=detail,
                          message=f"Venitul declarat nu corespunde încasărilor pentru {', '.join(bad)}.")
    return RuleResult(rule_id="R15", outcome="pass", claim_ids=[h.claim_id], detail=detail,
                      message=f"{checked} din {len(hist)} luni verificate în extras; toate corespund.")


RULES = [r01_cnp, r02_person, r03_employer, r04_account, r05_declared, r06_gross_net, r07_received,
         r08_start, r09_active, r10_validity, r11_coverage, r12_currency, r13_period, r14_balance, r15_income_history]


def run_rules(v: CaseView) -> list[RuleResult]:
    return [r(v) for r in RULES]
