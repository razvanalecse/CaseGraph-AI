"""H4 simulation: how many evidence requests until every open question is addressed?

For each case, B3 ranks verification actions. An oracle knows, from ground
truth, which explanation kinds are acceptable for each truly open finding; an
action "addresses" a finding when it targets the finding's rule with one of
those kinds (or missing_document). Requests are sent in ranked order until all
truly open findings are addressed. Policies compared: VoI ranking (B3), the
fixed catalogue order (A4) and random order (mean of 200 shuffles).

    python -m casegraph.bench.actions data/heldout/test --out reports/actions_test.json
"""
from __future__ import annotations

import argparse
import json
import random
from datetime import date
from pathlib import Path
from statistics import mean

from casegraph.bench.findings import load_cases
from casegraph.extract.pdf_parser import extract_case
from casegraph.pipeline import Options, run_case
from casegraph.plan import CATALOGUE


def steps_needed(order: list[str], open_findings: dict[str, set[str]]) -> int | None:
    remaining = dict(open_findings)
    for i, kind in enumerate(order, start=1):
        targets = CATALOGUE.get(kind, {}).get("targets", set())
        for rule in list(remaining):
            if any((rule, h) in targets for h in remaining[rule] | {"missing_document"}):
                del remaining[rule]
        if not remaining:
            return i
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--out")
    args = ap.parse_args()
    rng = random.Random(0)
    rows = []
    for case_dir, m, truth in load_cases(Path(args.root)):
        res = run_case(m["case_id"], case_dir / "docs", date.fromisoformat(m["case_date"]), Options(system="B3"),
                       extractions=extract_case(m["case_id"], case_dir / "docs"))
        open_f = {r: set(t["acceptable_hypotheses"]) for r, t in truth.items() if t["status"] == "insufficient_evidence"}
        if not open_f:
            continue
        ranked = [a.kind for a in res.actions]
        fixed = [k for k in CATALOGUE if k in ranked]
        voi = steps_needed(ranked, open_f)
        fx = steps_needed(fixed, open_f)
        rnd = [steps_needed(rng.sample(ranked, len(ranked)), open_f) for _ in range(200)]
        rnd_ok = [x for x in rnd if x is not None]
        rows.append({"case": m["case_id"], "open_findings": sorted(open_f), "voi": voi, "fixed": fx,
                     "random_mean": round(mean(rnd_ok), 2) if rnd_ok else None, "ranked": ranked})
    solved = [r for r in rows if r["voi"] is not None and r["fixed"] is not None and r["random_mean"] is not None]
    summary = {
        "cases_with_open_findings": len(rows),
        "unaddressed_by_any_ranked_action": [r["case"] for r in rows if r["voi"] is None],
        "mean_requests_voi": round(mean(r["voi"] for r in solved), 2) if solved else None,
        "mean_requests_fixed_order": round(mean(r["fixed"] for r in solved), 2) if solved else None,
        "mean_requests_random": round(mean(r["random_mean"] for r in solved), 2) if solved else None,
        "voi_better": sum(r["voi"] < r["fixed"] for r in solved),
        "voi_worse": sum(r["voi"] > r["fixed"] for r in solved),
        "ties": sum(r["voi"] == r["fixed"] for r in solved),
    }
    print(json.dumps(summary, indent=1))
    for r in rows:
        print(f"  {r['case']}: open {r['open_findings']} -> VoI {r['voi']}, fixed {r['fixed']}, random {r['random_mean']}")
    if args.out:
        Path(args.out).write_text(json.dumps({"summary": summary, "cases": rows}, indent=1))


if __name__ == "__main__":
    main()
