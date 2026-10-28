"""Counterfactual lab: what-if changes run on a copy, never on the case.

A scenario edits claim values, adds transactions or excludes documents. All
edited or added evidence is marked HYPOTHETICAL. The scenario is recomputed
without LLM calls and compared finding by finding with the baseline.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, Field

from casegraph.extract.pdf_parser import Extraction
from casegraph.models import CaseResult, EvidenceState, SourceSpan, Transaction
from casegraph.pipeline import Options, run_case


class TxEdit(BaseModel):
    booked_on: date
    amount: Decimal
    description: str = "TRANZACTIE IPOTETICA"


class Scenario(BaseModel):
    overrides: dict[str, str] = Field(default_factory=dict)     # claim_id -> new canonical value
    add_transactions: list[TxEdit] = Field(default_factory=list)
    exclude_docs: list[str] = Field(default_factory=list)


class FindingDiff(BaseModel):
    rule_id: str
    before: str
    after: str
    changed: bool
    after_summary: str


class CounterfactualResult(BaseModel):
    diffs: list[FindingDiff]
    routing_before: str
    routing_after: str
    after: CaseResult


def run_counterfactual(case_id: str, docs_dir: Path, case_date: date, baseline: CaseResult,
                       extractions: list[Extraction], scenario: Scenario) -> CounterfactualResult:
    statement = next((d.doc_id for d in baseline.documents if d.doc_type == "bank_statement"), "hypothetical")
    # pick the statement the rules use (widest period) so added rows are read
    periods = {c.doc_id: c for c in baseline.claims if c.key == "period_end"}
    if periods:
        statement = max(periods, key=lambda d: (periods[d].value, d))
    cur = next((t.currency for t in baseline.transactions), "RON")
    extra = [Transaction(tx_id=f"hyp:tx{i + 1:02d}", doc_id=statement, booked_on=t.booked_on, amount=t.amount,
                         currency=cur, counterparty=t.description, description=t.description,
                         source=SourceSpan(doc_id="hypothetical", page=0, bbox=(0, 0, 0, 0), text=t.description),
                         state=EvidenceState.HYPOTHETICAL)
             for i, t in enumerate(scenario.add_transactions)]
    after = run_case(case_id, docs_dir, case_date, Options(system="B3"), extractions=extractions,
                     extra_tx=extra, overrides=scenario.overrides, exclude_docs=set(scenario.exclude_docs),
                     allow_hypothetical=True)
    before = {f.rule_id: f for f in baseline.findings}
    diffs = [FindingDiff(rule_id=f.rule_id, before=before[f.rule_id].status.value, after=f.status.value,
                         changed=before[f.rule_id].status != f.status, after_summary=f.summary)
             for f in after.findings]
    return CounterfactualResult(diffs=diffs, routing_before=baseline.routing, routing_after=after.routing, after=after)
