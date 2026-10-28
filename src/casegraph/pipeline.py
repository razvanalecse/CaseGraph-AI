"""Deterministic workflow controller.

Systems:
  B0  naive field equality on the same extraction
  B2  entity resolution + 14 rules; fail -> Contradicted, missing -> Insufficient
  B3  B2 + hypothesis investigation + evidence verifier + resolution planning
Ablations of B3 (flags): no_verifier (A1a), name_only (A2), no_investigation (A3),
fixed_plan (A4). LLM roles plug in through `llm_hooks` when a provider is configured.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from casegraph import agents, critic, investigate, plan
from casegraph.extract.llm_extractor import extract_case_agentic
from casegraph.extract.pdf_parser import Extraction, extract_case
from casegraph.llm import LLMClient
from casegraph.models import (ActionLogEntry, CaseResult, Claim, Finding, FindingStatus, RULE_IDS,
                              RuleResult, Transaction)
from casegraph.resolve import resolve
from casegraph.rules import CaseView, run_rules


@dataclass
class Options:
    system: str = "B3"
    no_verifier: bool = False
    name_only: bool = False
    no_investigation: bool = False
    fixed_plan: bool = False
    # LLM agents (active only when an LLMClient in live/replay mode is passed)
    llm_extraction: bool = True
    llm_investigator: bool = True
    llm_critic: bool = True
    llm_report: bool = True


DOC_RO = {"id_record": "Fișa KYC", "employment_contract": "Contractul de muncă", "salary_certificate": "Adeverința de venit",
          "payslip": "Fluturașul", "bank_statement": "Extrasul de cont", "addendum": "Actul adițional", "unknown": "Document necunoscut"}
OUTCOME_RO = {"pass": "OK", "fail": "NECONCORDANȚĂ", "missing": "DATE LIPSĂ", "not_applicable": "n/a"}
HYP_RO = {"multiple_payments": "plăți multiple", "partial_payment": "plată parțială", "gross_net": "brut vs net",
          "period_shift": "plată decalată", "fx_conversion": "conversie valutară", "name_variant": "variantă de nume",
          "salary_change_documented": "mărire documentată", "date_semantics": "altă dată din contract",
          "missing_document": "document lipsă", "extraction_error": "eroare de citire"}
HSTAT_RO = {"supported": "SUSȚINUTĂ", "refuted": "infirmată", "unresolved": "netestabilă încă"}
STATUS_RO = {"consistent": "consistent", "explained": "EXPLICAT", "contradicted": "CONTRAZIS", "insufficient_evidence": "DOVEZI INSUFICIENTE"}
ROUTE_RO = {"clear": "fără probleme deschise", "request_evidence": "cere documente", "human_review": "revizuire umană"}


class Log:
    def __init__(self):
        self.entries: list[ActionLogEntry] = []

    def stage(self, name: str):
        log = self

        class _Ctx:
            def __enter__(self):
                self.t0, self.at = time.perf_counter(), datetime.now()
                self.detail = ""
                return self

            def __exit__(self, *exc):
                log.entries.append(ActionLogEntry(stage=name, started_at=self.at,
                                                  duration_ms=round((time.perf_counter() - self.t0) * 1000, 2),
                                                  detail=self.detail))
        return _Ctx()


def run_case(case_id: str, docs_dir: Path, case_date: date, opts: Options | None = None,
             extractions: list[Extraction] | None = None, extra_claims: list[Claim] = (),
             extra_tx: list[Transaction] = (), allow_hypothetical: bool = False,
             client: LLMClient | None = None, overrides: dict[str, str] | None = None,
             exclude_docs: set[str] = frozenset(), emit=None) -> CaseResult:
    opts = opts or Options()
    llm_on = client is not None and client.mode != "off" and opts.system == "B3"
    log = Log()
    events: list[dict] = []
    t_start = time.perf_counter()

    def ev(agent: str, kind: str, text: str, **data):
        e = {"t": round((time.perf_counter() - t_start) * 1000, 1), "agent": agent, "kind": kind, "text": text, "data": data}
        events.append(e)
        if emit:
            emit(e)

    ev("intake", "start", f"Dosar {case_id} primit; pornesc investigația.", llm=llm_on)
    calls0 = (client.usage.calls + client.usage.replayed) if client else 0
    with log.stage("extract") as s:
        if extractions is not None:
            exs = extractions
        elif llm_on and opts.llm_extraction:
            exs, reps = extract_case_agentic(case_id, docs_dir, client)
            s.detail = f"agent filled {sum(len(r.accepted) for r in reps)} fields; "
        else:
            exs = extract_case(case_id, docs_dir)
        exs = [e for e in exs if e.document.doc_id not in exclude_docs]
        seen, unique = {}, []
        for e in exs:
            if e.document.sha256 in seen:
                ev("extract", "duplicate", f"{e.document.filename} e identic cu {seen[e.document.sha256]}; ignorat.",
                   doc_id=e.document.doc_id)
                continue
            seen[e.document.sha256] = e.document.filename
            unique.append(e)
        exs = unique
        from casegraph.requirements import split_coborrowers
        exs, co_exs, coborrowers = split_coborrowers(exs)
        for p in coborrowers:
            ev("extract", "coborrower", f"Codebitor {p['name']}: {len(p['documents'])} documente, verificate separat de ale titularului.",
               documents=p["documents"])
        claims = [c for e in exs for c in e.claims]
        if overrides:
            from casegraph.models import EvidenceState
            claims = [c.model_copy(update={"value": overrides[c.claim_id], "state": EvidenceState.HYPOTHETICAL})
                      if c.claim_id in overrides else c for c in claims]
        claims += list(extra_claims)
        txs = [t for e in exs for t in e.transactions] + list(extra_tx)
        s.detail = (getattr(s, "detail", "") or "") + f"{len(exs)} documents, {len(claims)} claims, {len(txs)} transactions"
        for e in exs:
            n_llm = sum(c.extractor == "llm" for c in e.claims)
            ev("extract", "document", f"{DOC_RO.get(e.document.doc_type, e.document.doc_type)}: {len(e.claims)} valori citite"
               + (f", {len(e.transactions)} tranzacții" if e.transactions else "")
               + (f" ({n_llm} citite de agentul LLM)" if n_llm else ""),
               doc_id=e.document.doc_id, doc_type=e.document.doc_type, claims=len(e.claims),
               transactions=len(e.transactions), llm_fields=n_llm, dropped=getattr(e, "dropped", {}))
    with log.stage("resolve") as s:
        res = resolve(claims, name_only=opts.name_only or opts.system == "B0")
        s.detail = f"{len(res.links)} entity links"
        lv = [l.level for l in res.links]
        ev("resolve", "entities", f"{lv.count('identifier')} legături prin CNP/CUI/IBAN, "
           f"{lv.count('strong') + lv.count('weak')} doar prin nume, {lv.count('conflict')} conflicte",
           identifier=lv.count("identifier"), name=lv.count("strong") + lv.count("weak"), conflict=lv.count("conflict"))
    view = CaseView(claims=claims, transactions=txs, resolution=res, case_date=case_date,
                    name_only=opts.name_only)
    view.allow_hypothetical = allow_hypothetical

    with log.stage("verify") as s:
        results = naive_rules(view) if opts.system == "B0" else run_rules(view)
        view.rule_results = results
        s.detail = ", ".join(f"{r.rule_id}:{r.outcome}" for r in results if r.outcome != "pass")
        for r in results:
            ev("verify", "rule", f"{r.rule_id} {OUTCOME_RO.get(r.outcome, r.outcome)} · {r.message}", rule_id=r.rule_id, outcome=r.outcome)

    findings = []
    investigate_on = opts.system == "B3" and not opts.no_investigation
    with log.stage("investigate") as s:
        n = 0
        for rr in results:
            hyps = investigate.investigate(view, rr) if investigate_on else []
            if investigate_on and llm_on and opts.llm_investigator and rr.rule_id == "R07" and rr.outcome != "pass":
                hyps += agents.investigator_attribution(view, client, hyps)
            n += len(hyps)
            for h in hyps:
                ev("investigate", "hypothesis", f"{h.rule_id} · ipoteza „{HYP_RO.get(h.kind, h.kind)}”: {HSTAT_RO[h.status]}"
                   + (" (propusă de agentul LLM)" if h.proposed_by == "llm" else "") + f". {h.statement}",
                   rule_id=h.rule_id, hyp=h.kind, status=h.status, llm=h.proposed_by == "llm")
            findings.append(Finding(finding_id=f"{case_id}:{rr.rule_id}", rule_id=rr.rule_id,
                                    status=FindingStatus.CONSISTENT, summary=rr.message,
                                    rule_result=rr, hypotheses=hyps))
        s.detail = f"{n} hypotheses tested" if investigate_on else "skipped"
    with log.stage("criticize") as s:
        blocked_total = 0
        for f in findings:
            if opts.system == "B3" and not opts.no_verifier:
                f.objections = critic.verify(view, f.hypotheses)
            blocked = {o.target_hyp_id for o in f.objections}
            blocked_total += len(blocked)
            if opts.system == "B3":
                f.status = investigate.decide_status(f.rule_result, f.hypotheses, blocked)
                if llm_on and opts.llm_critic and f.status == FindingStatus.EXPLAINED:
                    extra = agents.llm_critic(view, f, client)
                    if extra:
                        f.objections += extra
                        blocked |= {o.target_hyp_id for o in extra}
                        blocked_total += len(extra)
                        f.status = investigate.decide_status(f.rule_result, f.hypotheses, blocked)
            else:
                f.status = simple_status(f.rule_result)
            f.evidence = evidence_keys(view, f)
            for o in f.objections:
                ev("criticize", "objection", f"{f.rule_id}: {o.message[:160]}", rule_id=f.rule_id,
                   source=o.source, evidence=o.evidence_ids)
            if f.status != FindingStatus.CONSISTENT or f.hypotheses:
                ev("criticize", "status", f"{f.rule_id} → {STATUS_RO[f.status.value]}"
                   + (f" ({len(f.objections)} obiecții)" if f.objections else " · nicio obiecție validă"),
                   rule_id=f.rule_id, status=f.status.value)
        s.detail = f"{blocked_total} hypotheses blocked by objections"
    with log.stage("plan") as s:
        actions = plan.plan(view, findings) if opts.system == "B3" else []
        if opts.fixed_plan:
            order = list(plan.CATALOGUE)
            actions.sort(key=lambda a: order.index(a.kind))
        s.detail = f"{len(actions)} actions ranked"
        for i, a in enumerate(actions[:3]):
            ev("plan", "action", f"#{i + 1} {a.question_ro}", action=a.kind, utility=a.utility, rule=a.rule_id)

    docs = [e.document for e in exs]
    if any(f.status == FindingStatus.CONTRADICTED for f in findings):
        routing = "human_review"
    elif any(f.status == FindingStatus.INSUFFICIENT for f in findings):
        routing = "request_evidence"
    else:
        routing = "clear"
    result = CaseResult(case_id=case_id, system=opts.system, documents=docs + [e.document for e in co_exs],
                        claims=claims + [c for e in co_exs for c in e.claims],
                        transactions=txs + [t for e in co_exs for t in e.transactions], entities=res.entities, entity_links=res.links,
                        findings=findings, routing=routing, actions=actions, log=log.entries)
    with log.stage("report") as s:
        result.report = agents.reporter(result, client if (llm_on and opts.llm_report) else None)
        s.detail = f"summary from {result.report.get('source')}"
        if coborrowers:
            result.report["coborrowers"] = coborrowers
        ev("report", "report", f"Rezumat generat ({'agent LLM, citări verificate' if result.report.get('source') == 'llm' else 'șablon'}); "
           f"propunere pentru operator: {ROUTE_RO[routing]}", routing=routing)
    ev("intake", "done", f"Investigație încheiată în {round((time.perf_counter() - t_start) * 1000)} ms.", routing=routing)
    result.log = log.entries
    result.events = events
    if client:
        result.llm = {"mode": client.mode, "model": client.model,
                      "calls": client.usage.calls + client.usage.replayed - calls0,
                      "input_tokens": client.usage.input_tokens, "output_tokens": client.usage.output_tokens}
    return result


def simple_status(rr: RuleResult) -> FindingStatus:
    return {"pass": FindingStatus.CONSISTENT, "not_applicable": FindingStatus.CONSISTENT,
            "fail": FindingStatus.CONTRADICTED, "missing": FindingStatus.INSUFFICIENT}[rr.outcome]


def evidence_keys(v: CaseView, f: Finding) -> list[str]:
    cmap = {c.claim_id: c.evidence_key for c in v.claims}
    tmap = {t.tx_id: t.evidence_key for t in v.transactions}
    ids = list(f.rule_result.claim_ids) + list(f.rule_result.tx_ids)
    if f.status == FindingStatus.EXPLAINED:
        for h in f.hypotheses:
            if h.status == "supported":
                ids += h.supporting
    keys = []
    for i in ids:
        k = cmap.get(i) or tmap.get(i)
        if k and k not in keys:
            keys.append(k)
    return keys


# ------------------------------------------------------------------ B0

def naive_rules(v: CaseView) -> list[RuleResult]:
    """Field equality across documents, no normalisation and no reasoning."""
    out = {rid: RuleResult(rule_id=rid, outcome="pass", message="not checked by B0") for rid in RULE_IDS}

    def eq(rid, pairs, label):
        vals = [c for c in pairs if c is not None]
        if len(vals) < len(pairs):
            out[rid] = RuleResult(rule_id=rid, outcome="missing", claim_ids=[c.claim_id for c in vals],
                                  message=f"{label}: value missing")
        elif len({c.value for c in vals}) > 1:
            out[rid] = RuleResult(rule_id=rid, outcome="fail", claim_ids=[c.claim_id for c in vals],
                                  message=f"{label}: values differ")
        else:
            out[rid] = RuleResult(rule_id=rid, outcome="pass", claim_ids=[c.claim_id for c in vals], message=f"{label}: equal")

    g = v.get
    eq("R02", [g("id_record", "person_name"), g("employment_contract", "person_name"),
               g("salary_certificate", "person_name"), g("payslip", "person_name")], "person name")
    eq("R03", [g("employment_contract", "employer_name"), g("salary_certificate", "employer_name"),
               g("payslip", "employer_name")], "employer name")
    eq("R05", [g("salary_certificate", "declared_income"), g("payslip", "net")], "salary")
    eq("R08", [g("employment_contract", "employment_start"), g("salary_certificate", "employment_start")], "start date")
    net = g("payslip", "net")
    if net is None:
        out["R07"] = RuleResult(rule_id="R07", outcome="missing", message="payslip net missing")
    else:
        hit = [t for t in v.transactions if t.amount == Decimal(net.value)]
        out["R07"] = RuleResult(rule_id="R07", outcome="pass" if hit else "fail", claim_ids=[net.claim_id],
                                tx_ids=[hit[0].tx_id] if hit else [],
                                message="credit equal to net found" if hit else "no credit equal to net")
    return [out[r] for r in RULE_IDS]
