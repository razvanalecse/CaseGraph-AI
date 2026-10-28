"""Resolution planning: rank verification actions by expected information gain
per unit of effort (blueprint section 8.4).

Priors are uniform over the hypotheses still open for a finding plus a
"genuine inconsistency" alternative. Dev-split priors are a planned extension;
uniform priors keep the ranking explainable. An action reveals which of the
hypotheses it targets is true, or that none of them is.
"""
from __future__ import annotations

import math

from casegraph.config import load_config
from casegraph.models import Finding, FindingStatus, VerificationAction
from casegraph.rules import CaseView

CATALOGUE = {
    "request_full_statement": {
        "targets": {("R07", "multiple_payments"), ("R07", "period_shift"), ("R07", "missing_document"),
                    ("R11", "missing_document"), ("R14", "missing_document")},
        "ro": "Vă rugăm să transmiteți extrasul de cont complet pentru perioada {period}.",
        "en": "Please provide the complete bank statement for {period}.",
    },
    "request_fx_proof": {
        "targets": {("R05", "fx_conversion"), ("R12", "fx_conversion")},
        "ro": "Vă rugăm să transmiteți dovada cursului de schimb folosit pentru conversia salariului.",
        "en": "Please provide the exchange rate used to convert the salary.",
    },
    "request_payslip": {
        "targets": {("R13", "missing_document"), ("R05", "salary_change_documented")},
        "ro": "Vă rugăm să transmiteți fluturașul de salariu pentru luna {cert_month}.",
        "en": "Please provide the payslip for {cert_month}.",
    },
    "request_employer_letter": {
        "targets": {("R05", "salary_change_documented"), ("R08", "date_semantics"), ("R03", "name_variant")},
        "ro": "Vă rugăm să solicitați angajatorului o confirmare a salariului și a datei angajării.",
        "en": "Please obtain an employer letter confirming salary and start date.",
    },
    "request_certificate_reissue": {
        "targets": {("R02", "name_variant"), ("R10", "genuine_inconsistency")},
        "ro": "Vă rugăm să transmiteți o adeverință de venit recentă, care să includă CNP-ul.",
        "en": "Please provide a recent income certificate that includes the CNP.",
    },
    "operator_check": {
        "targets": {("R14", "extraction_error"), ("R03", "name_variant")},
        "ro": "Operator: verificați valorile direct în documentul sursă.",
        "en": "Operator: check the values against the source document.",
    },
}


def entropy(n: int) -> float:
    return math.log2(n) if n > 0 else 0.0


def eig_uniform(n_open: int, n_targeted: int) -> float:
    """Expected entropy reduction when an action reveals which of k targeted
    hypotheses (out of n, uniform prior) is true, or that none is."""
    if n_open <= 1 or n_targeted == 0:
        return 0.0
    k = min(n_targeted, n_open)
    rest = n_open - k
    return entropy(n_open) - (rest / n_open) * entropy(rest)


REQUIRED_DOCS = {"id_record": "fișa de identificare (KYC)", "employment_contract": "contractul de muncă",
                 "salary_certificate": "adeverința de venit", "payslip": "fluturașul de salariu",
                 "bank_statement": "extrasul de cont"}


def missing_documents_action(v: CaseView, findings: list[Finding]) -> VerificationAction | None:
    """When whole document types are absent, asking for them comes before any finer check."""
    missing = [label for t, label in REQUIRED_DOCS.items() if not v.has_doc(t)]
    if not missing:
        return None
    rules = [f.rule_id for f in findings if f.status == FindingStatus.INSUFFICIENT]
    return VerificationAction(
        action_id="act:request_missing_documents", rule_id=",".join(rules), kind="request_missing_documents",
        question_ro="Vă rugăm să transmiteți documentele care lipsesc din dosar: " + ", ".join(missing) + ".",
        question_en="Please provide the documents missing from the file: " + ", ".join(missing) + ".",
        effort_min=5, customer_contact=True, expected_entropy_reduction=None, utility=99.0)


def plan(v: CaseView, findings: list[Finding]) -> list[VerificationAction]:
    cfg = load_config().get("actions", {})
    effort = cfg.get("effort_min", {})
    lam = cfg.get("customer_contact_penalty_min", 5)
    contact = set(cfg.get("customer_contact", []))
    fill = _fill(v)
    open_f = [f for f in findings if f.status == FindingStatus.INSUFFICIENT]
    actions = []
    for kind, spec in CATALOGUE.items():
        gain, rules = 0.0, []
        for f in open_f:
            open_h = {h.kind for h in f.hypotheses if h.status == "unresolved"} | {"genuine_inconsistency"}
            if f.rule_result.outcome == "missing" and len(open_h) == 1:
                open_h.add("missing_document")
            targeted = {h for h in open_h if (f.rule_id, h) in spec["targets"]}
            g = eig_uniform(len(open_h), len(targeted))
            if g > 0:
                gain += g
                rules.append(f.rule_id)
        if gain <= 0:
            continue
        cost = effort.get(kind, 5) + (lam if kind in contact else 0)
        a = VerificationAction(
            action_id=f"act:{kind}", rule_id=",".join(rules), kind=kind,
            question_ro=spec["ro"].format(**fill), question_en=spec["en"].format(**fill),
            effort_min=effort.get(kind, 5), customer_contact=kind in contact,
            expected_entropy_reduction=round(gain, 3), utility=round(gain / cost, 4),
        )
        actions.append(a)
    first = missing_documents_action(v, findings)
    if first:
        actions.append(first)
    actions.sort(key=lambda a: -a.utility)
    for f in open_f:
        f.actions = [a for a in actions if f.rule_id in a.rule_id.split(",")]
    for f in findings:
        if f.status == FindingStatus.CONTRADICTED:
            f.actions = [VerificationAction(
                action_id=f"act:escalate:{f.rule_id}", rule_id=f.rule_id, kind="operator_check",
                question_ro="Neconcordanță neexplicată: verificați sursa și escaladați către analist.",
                question_en="Unexplained discrepancy: check the source and escalate to an analyst.",
                effort_min=effort.get("operator_check", 3), customer_contact=False)]
    return actions


def _fill(v: CaseView) -> dict:
    w = v.pay_window(extended=True)
    ref = v.get("salary_certificate", "reference_month")
    return {"period": f"{w[0].isoformat()} - {w[1].isoformat()}" if w else "perioada de plată a salariului",
            "cert_month": ref.value if ref else "luna din adeverință"}
