"""Hypothesis investigation with a fixed explanation catalogue.

For every rule that fails or lacks evidence, the catalogue proposes candidate
explanations and runs a deterministic test for each, returning supported,
refuted or unresolved. Nothing here sets a finding status from plausibility:
status follows from test outcomes only (see `decide_status`).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from itertools import combinations

from casegraph import romania as ro
from casegraph.config import load_config
from casegraph.models import FindingStatus, Hypothesis, RuleResult
from casegraph.rules import CaseView, tol_received

BENIGN = {"partial_payment", "multiple_payments", "gross_net", "period_shift", "fx_conversion",
          "name_variant", "salary_change_documented", "date_semantics", "bonus_or_reimbursement",
          "different_account"}
MAX_SUBSET = 12


def _h(rule_id, kind, statement, status, supporting=(), contradicting=(), assumptions=()):
    return Hypothesis(hyp_id=f"{rule_id}:{kind}", rule_id=rule_id, kind=kind, statement=statement,
                      status=status, supporting=list(supporting), contradicting=list(contradicting),
                      untested_assumptions=list(assumptions))


def _month(c) -> date | None:
    if not c:
        return None
    y, m = (int(x) for x in c.value.split("-"))
    return date(y, m, 1)


# ------------------------------------------------------------------ R05

def h_r05(v: CaseView, rr: RuleResult) -> list[Hypothesis]:
    cert, net, gross = v.get("salary_certificate", "declared_income"), v.get("payslip", "net"), v.get("payslip", "gross")
    out = []
    if not cert or not net:
        return out
    tol = Decimal(str(load_config()["tolerances"]["declared_vs_payslip_ron"]))
    same_cur = not (cert.currency and net.currency and cert.currency != net.currency)
    # gross vs net
    if same_cur and gross and cert.basis != "net":
        ok = abs(cert.money() - gross.money()) <= tol
        out.append(_h("R05", "gross_net", "Adeverința indică salariul brut, nu netul.",
                      "supported" if ok else "refuted",
                      [cert.claim_id, gross.claim_id, net.claim_id] if ok else [],
                      [] if ok else [cert.claim_id, gross.claim_id]))
    elif same_cur:
        out.append(_h("R05", "gross_net", "Adeverința indică salariul brut, nu netul.", "refuted",
                      contradicting=[cert.claim_id], assumptions=[]))
    # documented salary change
    add_g, add_eff = v.get("addendum", "new_gross"), v.get("addendum", "effective_from")
    ref, pm = _month(v.get("salary_certificate", "reference_month")), v.pay_month()
    if add_g and add_eff and ref:
        new_net = ro.payroll_breakdown(add_g.money(), load_config()["payroll"])["net"]
        ok = _month(add_eff) <= ref and abs(new_net - cert.money()) <= tol
        out.append(_h("R05", "salary_change_documented",
                      f"Un act adițional mărește salariul din {add_eff.value}; noul net e {new_net}.",
                      "supported" if ok else "refuted",
                      [cert.claim_id, add_g.claim_id, add_eff.claim_id, net.claim_id] if ok else [],
                      [] if ok else [add_g.claim_id]))
    elif ref and pm and ref > pm:
        out.append(_h("R05", "salary_change_documented",
                      "Luna din adeverință e ulterioară fluturașului; salariul s-ar fi putut schimba.",
                      "unresolved", assumptions=["salary changed between the two months"]))
    else:
        out.append(_h("R05", "salary_change_documented", "O modificare de salariu documentată explică diferența.",
                      "refuted", assumptions=[]))
    # bonus in the payslip month
    bonus = v.get("payslip", "bonus")
    if same_cur and bonus and gross:
        base = ro.payroll_breakdown(gross.money() - bonus.money(), load_config()["payroll"])["net"]
        ok = abs(cert.money() - base) <= tol
        out.append(_h("R05", "bonus_or_reimbursement",
                      f"Fluturașul include o primă de {bonus.value}; fără ea netul ar fi {base}.",
                      "supported" if ok else "refuted",
                      [cert.claim_id, bonus.claim_id, gross.claim_id, net.claim_id] if ok else [],
                      [] if ok else [bonus.claim_id]))
    # currency
    fx = v.get("payslip", "fx_rate")
    if not same_cur:
        if fx:
            conv = ro.q0(net.money() * fx.money())
            ok = abs(conv - cert.money()) <= max(Decimal("5"), cert.money() * Decimal("0.005"))
            out.append(_h("R05", "fx_conversion", f"Netul de pe fluturaș convertit la cursul {fx.value} dă {conv}.",
                          "supported" if ok else "refuted",
                          [cert.claim_id, net.claim_id, fx.claim_id] if ok else [],
                          [] if ok else [fx.claim_id]))
        else:
            out.append(_h("R05", "fx_conversion", "Adeverința convertește în lei salariul în valută.",
                          "unresolved", assumptions=["exchange rate used is not documented"]))
    return out


# ------------------------------------------------------------------ R07

def h_r07(v: CaseView, rr: RuleResult) -> list[Hypothesis]:
    net, w, sp = v.get("payslip", "net"), v.pay_window(), v.statement_period()
    if not net or not w or not sp:
        return [_h("R07", "missing_document", "Lipsește extrasul sau fluturașul.", "unresolved")]
    out = []
    target, tol = net.money(), tol_received(net.money())
    covered = sp[0] <= w[0] and sp[1] >= w[1]
    credits = v.employer_credits(*w)[:MAX_SUBSET]
    found = None
    for r in range(2, len(credits) + 1):
        for combo in combinations(credits, r):
            if abs(sum(t.amount for t in combo) - target) <= tol:
                found = combo
                break
        if found:
            break
    if found:
        out.append(_h("R07", "multiple_payments",
                      f"{len(found)} încasări de la angajator însumează netul de {target}.",
                      "supported", [net.claim_id] + [t.tx_id for t in found]))
    elif credits and not covered:
        out.append(_h("R07", "multiple_payments", "O parte din salariu poate fi plătită în afara perioadei extrasului.",
                      "unresolved", [t.tx_id for t in credits], assumptions=["other instalments fall outside the statement"]))
    else:
        out.append(_h("R07", "multiple_payments", "Mai multe încasări de la angajator însumează netul.", "refuted",
                      contradicting=[t.tx_id for t in credits]))
    # late payment
    ew = v.pay_window(extended=True)
    late = [t for t in v.employer_credits(w[1], ew[1]) if abs(t.amount - target) <= tol and t.booked_on > w[1]]
    if late:
        out.append(_h("R07", "period_shift", f"Salariul a fost plătit cu întârziere, pe {late[0].booked_on.isoformat()}.",
                      "supported", [net.claim_id, late[0].tx_id]))
    elif sp[1] < ew[1]:
        out.append(_h("R07", "period_shift", "Salariul poate fi plătit după sfârșitul extrasului.",
                      "unresolved", assumptions=[f"statement ends {sp[1].isoformat()}, before {ew[1].isoformat()}"]))
    else:
        out.append(_h("R07", "period_shift", "Salariul a fost plătit cu întârziere.", "refuted"))
    # gaps in the statement
    gap = next((r for r in v.rule_results if r.rule_id == "R14"), None) if hasattr(v, "rule_results") else None
    if gap is not None and gap.outcome == "fail":
        out.append(_h("R07", "missing_document", "Soldurile nu se reconciliază; lipsesc tranzacții din extras.",
                      "unresolved", gap.claim_ids))
    return out


# ------------------------------------------------------------------ others

def h_r02(v: CaseView, rr: RuleResult) -> list[Hypothesis]:
    if rr.outcome == "fail":
        return [_h("R02", "name_variant", "Documentele se referă la solicitant sub alt nume.", "refuted",
                   contradicting=rr.claim_ids)]
    weak = [d for d, l in rr.detail.items() if l in ("strong", "weak")]
    if weak:
        return [_h("R02", "name_variant", "Aceeași persoană scrisă diferit; fără CNP pe " + ", ".join(weak) + ".",
                   "unresolved", rr.claim_ids, assumptions=["names match but no identifier confirms it"])]
    return []


def h_r03(v: CaseView, rr: RuleResult) -> list[Hypothesis]:
    if rr.outcome == "fail":
        return [_h("R03", "name_variant", "Numele angajatorului diferă doar ca formă.", "refuted",
                   contradicting=rr.claim_ids)]
    return [_h("R03", "name_variant", "Numele angajatorului diferă doar ca formă.", "unresolved", rr.claim_ids)]


def h_r08(v: CaseView, rr: RuleResult) -> list[Hypothesis]:
    sign, cert = v.get("employment_contract", "signing_date"), v.get("salary_certificate", "employment_start")
    start = v.get("employment_contract", "employment_start")
    if not sign or not cert:
        return [_h("R08", "date_semantics", "Adeverința poate folosi altă dată din contract.", "unresolved")]
    ok = sign.value == cert.value
    return [_h("R08", "date_semantics", "Adeverința arată data semnării contractului, nu data începerii.",
               "supported" if ok else "refuted",
               [sign.claim_id, cert.claim_id, start.claim_id] if ok and start else [],
               [] if ok else [cert.claim_id, sign.claim_id])]


def h_r12(v: CaseView, rr: RuleResult) -> list[Hypothesis]:
    return [_h("R12", "fx_conversion", "Sumele au fost convertite la un curs nedocumentat.", "unresolved",
               rr.claim_ids, assumptions=["exchange rate and date unknown"])]


def h_r11(v: CaseView, rr: RuleResult) -> list[Hypothesis]:
    return [_h("R11", "missing_document", "E nevoie de un extras care acoperă toată fereastra de plată.", "unresolved", rr.claim_ids)]


def h_r13(v: CaseView, rr: RuleResult) -> list[Hypothesis]:
    return [_h("R13", "missing_document", "E nevoie de fluturașul pentru luna din adeverință.", "unresolved", rr.claim_ids)]


def h_r14(v: CaseView, rr: RuleResult) -> list[Hypothesis]:
    return [
        _h("R14", "missing_document", "Lipsesc pagini sau tranzacții din extras.", "unresolved", rr.claim_ids),
        _h("R14", "extraction_error", "O tranzacție nu a fost citită corect din PDF.", "unresolved", rr.claim_ids),
    ]


CATALOGUE = {"R02": h_r02, "R03": h_r03, "R05": h_r05, "R07": h_r07, "R08": h_r08,
             "R11": h_r11, "R12": h_r12, "R13": h_r13, "R14": h_r14}


def investigate(v: CaseView, rr: RuleResult) -> list[Hypothesis]:
    if rr.outcome not in ("fail", "missing"):
        return []
    fn = CATALOGUE.get(rr.rule_id)
    return fn(v, rr) if fn else []


def decide_status(rr: RuleResult, hyps: list[Hypothesis], blocked: set[str] = frozenset()) -> FindingStatus:
    """Fixed decision rule (blueprint section 8.3). `blocked` holds hypothesis ids
    with an open objection; they cannot support an Explained status."""
    if rr.outcome in ("pass", "not_applicable"):
        return FindingStatus.CONSISTENT
    if any(h.status == "supported" and h.kind in BENIGN and h.hyp_id not in blocked for h in hyps):
        return FindingStatus.EXPLAINED
    if rr.outcome == "missing" or any(h.status == "unresolved" or h.hyp_id in blocked for h in hyps):
        return FindingStatus.INSUFFICIENT
    return FindingStatus.CONTRADICTED
