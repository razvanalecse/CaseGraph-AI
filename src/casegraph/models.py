"""Typed data model shared by the generator, the pipeline and the scorer.

Money is carried as Decimal and serialised as a string so no float rounding
ever enters a financial comparison.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field, field_serializer

DocType = Literal[
    "id_record", "employment_contract", "salary_certificate",
    "payslip", "bank_statement", "addendum", "payment_confirmation", "loan_contract", "refinancing_letter",
    "purchase_precontract", "land_register_extract", "energy_certificate", "cadastral_plan", "unknown",
]
Currency = Literal["RON", "EUR"]
Basis = Literal["gross", "net", "unknown"]


class EvidenceState(str, Enum):
    SUBMITTED = "submitted"
    HYPOTHETICAL = "hypothetical"
    CONFIRMED = "confirmed"


class FindingStatus(str, Enum):
    CONSISTENT = "consistent"
    EXPLAINED = "explained"
    CONTRADICTED = "contradicted"
    INSUFFICIENT = "insufficient_evidence"


HypothesisKind = Literal[
    "partial_payment", "multiple_payments", "gross_net", "period_shift",
    "different_account", "bonus_or_reimbursement", "fx_conversion",
    "name_variant", "salary_change_documented", "date_semantics",
    "extraction_error", "missing_document", "genuine_inconsistency", "other",
]

RULE_IDS = [f"R{i:02d}" for i in range(1, 16)]


class _Model(BaseModel):
    model_config = {"extra": "forbid"}


class SourceSpan(_Model):
    doc_id: str
    page: int
    bbox: tuple[float, float, float, float]
    text: str


class Document(_Model):
    doc_id: str
    case_id: str
    filename: str
    sha256: str
    doc_type: DocType
    pages: int
    ocr: bool = False                 # read with OCR (scanned pages)
    state: EvidenceState = EvidenceState.SUBMITTED


class Claim(_Model):
    """One extracted fact. `key` is the predicate name, unique within a document
    (e.g. "net", "employer_cui"). `value` is the canonical string form: ISO dates,
    plain decimals, digits-only identifiers, raw text for names."""
    claim_id: str
    doc_id: str
    doc_type: DocType
    key: str
    value: str
    currency: Currency | None = None
    basis: Basis | None = None
    sources: list[SourceSpan] = Field(min_length=1)
    extractor: Literal["parser", "llm", "operator", "truth", "learned"] = "parser"
    state: EvidenceState = EvidenceState.SUBMITTED

    @property
    def evidence_key(self) -> str:
        return f"{self.doc_type}.{self.key}"

    def money(self) -> Decimal:
        return Decimal(self.value)

    def as_date(self) -> date:
        return date.fromisoformat(self.value)


class Transaction(_Model):
    tx_id: str
    doc_id: str
    booked_on: date
    amount: Decimal              # positive = credit, negative = debit
    currency: Currency
    counterparty: str
    description: str
    source: SourceSpan | None = None
    balance_after: Decimal | None = None   # printed running balance, never inferred
    state: EvidenceState = EvidenceState.SUBMITTED

    @field_serializer("amount", "balance_after")
    def _ser_amount(self, v: Decimal | None) -> str | None:
        return str(v) if v is not None else None

    @property
    def evidence_key(self) -> str:
        return f"bank_statement.tx.{self.booked_on.isoformat()}.{self.amount}"


class Entity(_Model):
    entity_id: str
    kind: Literal["person", "organization", "account"]
    identifiers: dict[str, str] = Field(default_factory=dict)
    names: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)


class EntityLink(_Model):
    a: str
    b: str
    level: Literal["identifier", "strong", "weak", "conflict", "none"]
    reason: str


class RuleResult(_Model):
    rule_id: str
    outcome: Literal["pass", "fail", "missing", "not_applicable"]
    claim_ids: list[str] = Field(default_factory=list)
    tx_ids: list[str] = Field(default_factory=list)
    detail: dict = Field(default_factory=dict)
    message: str = ""


class Hypothesis(_Model):
    hyp_id: str
    rule_id: str
    kind: HypothesisKind
    statement: str
    supporting: list[str] = Field(default_factory=list)
    contradicting: list[str] = Field(default_factory=list)
    untested_assumptions: list[str] = Field(default_factory=list)
    status: Literal["supported", "refuted", "unresolved"]
    proposed_by: Literal["catalogue", "llm"] = "catalogue"


class Objection(_Model):
    target_hyp_id: str
    check: Literal["citation_missing", "predicate_false", "unit_mismatch",
                   "period_mismatch", "omitted_contradiction", "unsupported_leap"]
    evidence_ids: list[str] = Field(default_factory=list)
    message: str
    source: Literal["verifier", "llm_critic"] = "verifier"


class VerificationAction(_Model):
    action_id: str
    rule_id: str
    kind: Literal["request_missing_documents", "request_full_statement", "request_employer_letter",
                  "request_payslip", "request_fx_proof", "request_id_copy",
                  "request_certificate_reissue", "operator_check"]
    question_ro: str
    question_en: str
    effort_min: float
    customer_contact: bool
    expected_entropy_reduction: float | None = None
    utility: float = 0.0


class Finding(_Model):
    finding_id: str
    rule_id: str
    status: FindingStatus
    summary: str
    rule_result: RuleResult
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    objections: list[Objection] = Field(default_factory=list)
    actions: list[VerificationAction] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)   # evidence keys cited


class ActionLogEntry(_Model):
    stage: str
    started_at: datetime
    duration_ms: float
    detail: str
    llm_calls: int = 0


class CaseResult(_Model):
    case_id: str
    system: str
    documents: list[Document]
    claims: list[Claim]
    transactions: list[Transaction]
    entities: list[Entity]
    entity_links: list[EntityLink]
    findings: list[Finding]
    routing: Literal["clear", "request_evidence", "human_review"]
    actions: list[VerificationAction] = Field(default_factory=list)
    log: list[ActionLogEntry] = Field(default_factory=list)
    report: dict = Field(default_factory=dict)
    llm: dict = Field(default_factory=dict)          # calls, tokens, mode
    events: list[dict] = Field(default_factory=list)  # agent-level event stream (arena, replay)


# ---------------------------------------------------------------- ground truth

class TruthFinding(_Model):
    rule_id: str
    status: FindingStatus
    acceptable_hypotheses: list[HypothesisKind] = Field(default_factory=list)
    required_evidence: list[str] = Field(default_factory=list)
    note: str = ""


class TruthClaim(_Model):
    doc_file: str
    doc_type: DocType
    key: str
    value: str
    printed: str            # exact string rendered in the PDF
    currency: Currency | None = None
    basis: Basis | None = None


class TruthTransaction(_Model):
    doc_file: str
    booked_on: date
    amount: str
    currency: Currency
    counterparty: str
    description: str


class CaseManifest(_Model):
    case_id: str
    seed: int
    family: str
    twin: bool
    split: Literal["dev", "val", "test", "network"]
    template: str
    case_date: date
    documents: list[str]
    description: str
