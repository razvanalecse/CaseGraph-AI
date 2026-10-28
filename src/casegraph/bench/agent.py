"""Measure the extraction agent on its own (parser disabled) or behind the parser.

    python -m casegraph.bench.agent data/heldout/test --limit 2 --mode live
Live mode spends API credit; every response is recorded under replay/ so the
same run can be repeated offline with --mode replay.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

from casegraph.bench.extraction import score_case
from casegraph.extract.llm_extractor import extract_case_agentic
from casegraph.llm import LLMClient

PRICE_PER_MTOK = {"claude-opus-5-5": (4.0, 20.0)}   # USD input, output (cached 2026-09-25)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--limit", type=int, default=2)
    ap.add_argument("--mode", default="replay", choices=["live", "replay", "off"])
    ap.add_argument("--with-parser", action="store_true")
    args = ap.parse_args()
    client = LLMClient(mode=args.mode)
    total, misses, rejected = Counter(), [], 0
    cases = sorted(p.parent for p in Path(args.root).rglob("case.json"))[: args.limit]
    for case_dir in cases:
        exs, reports = extract_case_agentic(case_dir.name, case_dir / "docs", client, use_parser=args.with_parser)
        r = score_case(case_dir, exs)
        total.update(r["counts"])
        misses += [f"{case_dir.name}: {m}" for m in r["misses"]]
        rejected += sum(len(x.rejected) for x in reports)
        errs = [x.error for x in reports if x.error]
        if errs:
            print(f"{case_dir.name}: agent errors: {set(errs)}")
    u = client.usage
    pin, pout = PRICE_PER_MTOK.get(client.model, (0, 0))
    cost = (u.input_tokens * pin + u.output_tokens * pout) / 1e6
    print(f"cases {len(cases)} | docs classified {total['docs_classified']}/{total['docs_total']}")
    print(f"claims correct {total['claims_correct']}/{total['claims_total']} "
          f"({100 * total['claims_correct'] / max(total['claims_total'], 1):.1f}%), "
          f"missing {total['claims_missing']}, wrong {total['claims_wrong']}")
    print(f"transactions {total['tx_correct']}/{total['tx_total']}, extra {total['tx_extra']}")
    print(f"values rejected by grounding check: {rejected}")
    print(f"LLM calls {u.calls}, replayed {u.replayed}, tokens in/out {u.input_tokens}/{u.output_tokens}, "
          f"est. cost ${cost:.3f}")
    for m in misses[:15]:
        print("  -", m)


if __name__ == "__main__":
    main()
