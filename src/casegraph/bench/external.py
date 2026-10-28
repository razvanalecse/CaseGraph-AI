"""Extraction agent on the public Bankstatemently statements.

Reference answers are held server-side by Bankstatemently, so locally we check
what can be checked without them: transaction count against the published
count, and whether opening balance + extracted transactions = closing balance.

    python -m casegraph.bench.external --mode live
"""
from __future__ import annotations

import argparse
import json
from decimal import Decimal
from pathlib import Path

from casegraph.config import ROOT
from casegraph.extract.llm_extractor import run_agent
from casegraph.extract.pdf_parser import extract_document
from casegraph.llm import LLMClient, spent_usd

DATASET = ROOT / "data" / "external" / "bankstatemently" / "datasets"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="replay", choices=["live", "replay"])
    ap.add_argument("--limit", type=int, default=5)
    args = ap.parse_args()
    client = LLMClient(mode=args.mode)
    rows = []
    for pdf in sorted(DATASET.rglob("*.pdf"))[: args.limit]:
        info = json.loads((pdf.parent / "statement-info.json").read_text())
        ex = extract_document(pdf.parent.name, pdf)
        rep = run_agent(ex, client)
        c = {k.key: k.value for k in ex.claims}
        total = sum((t.amount for t in ex.transactions), Decimal(0))
        recon = None
        if "opening_balance" in c and "closing_balance" in c:
            o, cl = Decimal(c["opening_balance"]), Decimal(c["closing_balance"])
            asset_gap = cl - (o + total)          # current account: credits raise the balance
            liability_gap = cl - (o - total)      # credit card: charges raise the balance owed
            ok = "asset" if abs(asset_gap) <= Decimal("0.01") else "liability" if abs(liability_gap) <= Decimal("0.01") else None
            recon = {"reconciles": ok is not None, "convention": ok, "gap": str(asset_gap if ok != "liability" else liability_gap)}
        row = {"id": pdf.parent.name, "country": info.get("country"), "language": info.get("language"),
               "doc_type": ex.doc_type, "tx_expected": info.get("transactionCount"), "tx_found": len(ex.transactions),
               "fields": c, "balance_check": recon, "rejected_by_grounding": rep.rejected, "rounds": rep.rounds,
               "error": rep.error}
        rows.append(row)
        print(f"{row['id']} {row['country']}/{row['language']}: type={row['doc_type']} tx {row['tx_found']}/{row['tx_expected']} "
              f"balance={recon} rejected={len(rep.rejected)} error={rep.error}")
    u = client.usage
    print(f"LLM calls {u.calls} (replayed {u.replayed}), tokens {u.input_tokens}/{u.output_tokens}; "
          f"total spent so far ${spent_usd():.3f}")
    (ROOT / "reports" / "external_bankstatemently_agent.json").write_text(json.dumps(rows, indent=1, default=str))


if __name__ == "__main__":
    main()
