"""Evidence critic, code part: every supported hypothesis must cite evidence that
exists in this case, in compatible units. LLM objections (omitted evidence) are
added by the LLM critic when enabled; they must also cite evidence IDs."""
from __future__ import annotations

from casegraph.models import Hypothesis, Objection
from casegraph.rules import CaseView


def verify(v: CaseView, hyps: list[Hypothesis]) -> list[Objection]:
    claim_ids = {c.claim_id: c for c in v.claims}
    tx_ids = {t.tx_id: t for t in v.transactions}
    out = []
    for h in hyps:
        if h.status != "supported":
            continue
        if not h.supporting:
            out.append(Objection(target_hyp_id=h.hyp_id, check="citation_missing",
                                 message="Susținută fără nicio dovadă citată."))
            continue
        unknown = [i for i in h.supporting if i not in claim_ids and i not in tx_ids]
        if unknown:
            out.append(Objection(target_hyp_id=h.hyp_id, check="citation_missing", evidence_ids=unknown,
                                 message="Dovada citată nu există în acest dosar."))
            continue
        hypothetical = [i for i in h.supporting
                        if (i in claim_ids and claim_ids[i].state.value == "hypothetical")
                        or (i in tx_ids and tx_ids[i].state.value == "hypothetical")]
        if hypothetical and not getattr(v, "allow_hypothetical", False):
            out.append(Objection(target_hyp_id=h.hyp_id, check="unsupported_leap", evidence_ids=hypothetical,
                                 message="Se bazează pe dovezi ipotetice în afara laboratorului contrafactual."))
        if h.kind != "fx_conversion":
            curs = {claim_ids[i].currency for i in h.supporting if i in claim_ids and claim_ids[i].currency}
            curs |= {tx_ids[i].currency for i in h.supporting if i in tx_ids}
            if len(curs) > 1:
                out.append(Objection(target_hyp_id=h.hyp_id, check="unit_mismatch",
                                     evidence_ids=list(h.supporting), message=f"Amestecă monede {sorted(curs)}."))
    return out
