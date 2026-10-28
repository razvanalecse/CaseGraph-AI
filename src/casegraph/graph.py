"""Evidence graph built from a CaseResult (rebuilt on every run; the claim store
is the source of truth). Exported as nodes/edges JSON for React Flow."""
from __future__ import annotations

import networkx as nx

from casegraph.models import CaseResult


def build_graph(r: CaseResult) -> nx.DiGraph:
    g = nx.DiGraph()
    for d in r.documents:
        g.add_node(d.doc_id, type="document", label=d.doc_type, state=d.state.value)
    for e in r.entities:
        g.add_node(e.entity_id, type="entity", label=(e.names or [e.entity_id])[0], kind=e.kind)
    for l in r.entity_links:
        if g.has_node(l.b) or any(c.doc_id == l.b for c in r.claims):
            g.add_edge(l.a, l.b, type="mentioned_in", level=l.level, reason=l.reason)
    for c in r.claims:
        g.add_node(c.claim_id, type="claim", label=f"{c.key} = {c.value}", state=c.state.value,
                   page=c.sources[0].page, bbox=c.sources[0].bbox)
        g.add_edge(c.claim_id, c.doc_id, type="extracted_from")
    cited_tx = {i for f in r.findings for i in f.rule_result.tx_ids}
    cited_tx |= {i for f in r.findings for h in f.hypotheses for i in h.supporting}
    for t in r.transactions:
        if t.tx_id in cited_tx:
            g.add_node(t.tx_id, type="transaction", label=f"{t.booked_on} {t.amount} {t.currency}", state=t.state.value)
            g.add_edge(t.tx_id, t.doc_id, type="extracted_from")
    for f in r.findings:
        if f.status.value == "consistent" and not f.rule_result.claim_ids:
            continue
        g.add_node(f.finding_id, type="finding", label=f"{f.rule_id}: {f.status.value}", status=f.status.value)
        for cid in f.rule_result.claim_ids + f.rule_result.tx_ids:
            if g.has_node(cid):
                g.add_edge(f.finding_id, cid, type="checks")
        for h in f.hypotheses:
            g.add_node(h.hyp_id, type="hypothesis", label=h.kind, status=h.status)
            g.add_edge(h.hyp_id, f.finding_id, type="explains" if h.status == "supported" else "tests")
            for i in h.supporting:
                if g.has_node(i):
                    g.add_edge(i, h.hyp_id, type="supports")
            for i in h.contradicting:
                if g.has_node(i):
                    g.add_edge(i, h.hyp_id, type="contradicts")
    return g


def to_json(g: nx.DiGraph) -> dict:
    return {
        "nodes": [{"id": n, **{k: v for k, v in a.items()}} for n, a in g.nodes(data=True)],
        "edges": [{"id": f"{u}->{v}", "source": u, "target": v, **a} for u, v, a in g.edges(data=True)],
    }


def untraceable_claims(g: nx.DiGraph) -> list[str]:
    """Claims with no path to a document: must always be empty."""
    return [n for n, a in g.nodes(data=True) if a["type"] == "claim"
            and not any(g.nodes[s]["type"] == "document" for s in g.successors(n))]
