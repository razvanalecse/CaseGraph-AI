"""Score finding statuses against ground truth (blueprint section 10).

    python -m casegraph.bench.findings data/synthetic/val --systems B0 B2 B3

Positive class ("flag") = true status Contradicted or Insufficient.
Intervals: cluster bootstrap over cases, 10,000 resamples by default.
"""
from __future__ import annotations

import argparse
import json
import random
import time
from collections import Counter
from datetime import date
from pathlib import Path

from casegraph.bench.b1 import run_b1
from casegraph.extract.pdf_parser import extract_case
from casegraph.llm import LLMClient
from casegraph.models import FindingStatus as S
from casegraph.pipeline import Options, run_case

FLAG = {S.CONTRADICTED.value, S.INSUFFICIENT.value}
SYSTEMS = {
    "B0": Options(system="B0"),
    "B2": Options(system="B2"),
    "B3": Options(system="B3"),
    "A1a_no_verifier": Options(system="B3", no_verifier=True),
    "A2_name_only": Options(system="B3", name_only=True),
    "A3_no_investigation": Options(system="B3", no_investigation=True),
}
# Systems that need an LLM (live or replay). B3_llm = full CaseGraph with agents.
LLM_SYSTEMS = {
    "B1": None,
    "B3_llm": Options(system="B3", llm_report=False),
    "A1b_llm_no_critic": Options(system="B3", llm_critic=False, llm_report=False),
    "A5_llm_no_investigator": Options(system="B3", llm_investigator=False, llm_report=False),
}


def load_cases(root: Path):
    for case_dir in sorted(p.parent for p in root.rglob("case.json")):
        m = json.loads((case_dir / "case.json").read_text())
        truth = {f["rule_id"]: f for f in json.loads((case_dir / "truth/findings.json").read_text())}
        yield case_dir, m, truth


def evaluate(root: Path, systems: list[str], llm_mode: str = "off") -> dict:
    rows = []   # one row per (system, case, rule)
    timing = Counter()
    clients = {n: LLMClient(mode=llm_mode) for n in systems if n in LLM_SYSTEMS}
    for case_dir, m, truth in load_cases(root):
        exs = extract_case(m["case_id"], case_dir / "docs")
        cdate = date.fromisoformat(m["case_date"])
        for name in systems:
            t0 = time.perf_counter()
            if name == "B1":
                res = run_b1(m["case_id"], case_dir / "docs", cdate, clients[name])
            elif name in LLM_SYSTEMS:
                res = run_case(m["case_id"], case_dir / "docs", cdate, LLM_SYSTEMS[name], client=clients[name])
            else:
                res = run_case(m["case_id"], case_dir / "docs", cdate, SYSTEMS[name], extractions=exs)
            timing[name] += time.perf_counter() - t0
            for f in res.findings:
                t = truth[f.rule_id]
                hyp_ok = any(h.status == "supported" and h.kind in t["acceptable_hypotheses"] for h in f.hypotheses)
                if name == "B1":   # B1 states reasons in prose, not hypothesis kinds
                    hyp_ok = f.status.value == S.EXPLAINED.value
                rows.append({
                    "system": name, "case": m["case_id"], "family": m["family"], "twin": m["twin"],
                    "rule": f.rule_id, "pred": f.status.value, "true": t["status"],
                    "hyp_ok": hyp_ok, "cited": f.evidence, "required": t["required_evidence"],
                    "routing": res.routing,
                })
    usage = {n: {"calls": c.usage.calls, "replayed": c.usage.replayed, "input_tokens": c.usage.input_tokens,
                 "output_tokens": c.usage.output_tokens} for n, c in clients.items()}
    return {"rows": rows, "timing": dict(timing), "n_cases": len({r["case"] for r in rows}), "llm_usage": usage}


def metrics(rows: list[dict]) -> dict:
    tp = sum(r["pred"] in FLAG and r["true"] in FLAG for r in rows)
    fp = sum(r["pred"] in FLAG and r["true"] not in FLAG for r in rows)
    fn = sum(r["pred"] not in FLAG and r["true"] in FLAG for r in rows)
    neg = sum(r["true"] not in FLAG for r in rows)
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    f1 = 2 * prec * rec / (prec + rec) if tp else 0.0
    explained_true = [r for r in rows if r["true"] == S.EXPLAINED.value]
    resolved_pred = [r for r in rows if r["pred"] in (S.EXPLAINED.value, S.CONSISTENT.value)]
    unsupported = [r for r in resolved_pred if r["true"] in FLAG
                   or (r["pred"] == S.EXPLAINED.value and not set(r["required"]) <= set(r["cited"]))]
    flagged_true = [r for r in rows if r["true"] != S.CONSISTENT.value]
    cited = [r for r in flagged_true if r["required"]]
    return {
        "findings": len(rows),
        "status_accuracy": sum(r["pred"] == r["true"] for r in rows) / len(rows),
        "flag_precision": prec, "flag_recall": rec, "flag_f1": f1,
        "false_positive_rate": fp / neg if neg else float("nan"),
        "correct_reconciliation": (sum(r["pred"] == S.EXPLAINED.value and r["hyp_ok"] for r in explained_true)
                                   / len(explained_true)) if explained_true else float("nan"),
        "unsupported_resolution_rate": len(unsupported) / len(resolved_pred) if resolved_pred else 0.0,
        "required_evidence_cited": (sum(len(set(r["required"]) & set(r["cited"])) for r in cited)
                                    / max(sum(len(r["required"]) for r in cited), 1)),
        "cases_cleared": len({r["case"] for r in rows}) - len({r["case"] for r in rows if r["pred"] != S.CONSISTENT.value and r["pred"] != S.EXPLAINED.value}),
    }


def bootstrap(rows: list[dict], key: str, n: int = 2000, seed: int = 0) -> tuple[float, float]:
    cases = sorted({r["case"] for r in rows})
    by_case = {c: [r for r in rows if r["case"] == c] for c in cases}
    rng = random.Random(seed)
    vals = []
    for _ in range(n):
        sample = [r for c in rng.choices(cases, k=len(cases)) for r in by_case[c]]
        v = metrics(sample)[key]
        if v == v:
            vals.append(v)
    vals.sort()
    return vals[int(0.025 * len(vals))], vals[int(0.975 * len(vals)) - 1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--systems", nargs="+", default=list(SYSTEMS))
    ap.add_argument("--llm-mode", default="off", choices=["off", "replay", "live"])
    ap.add_argument("--out", default=None)
    ap.add_argument("--boot", type=int, default=2000)
    args = ap.parse_args()
    if args.llm_mode == "off":
        skipped = [s for s in args.systems if s in LLM_SYSTEMS]
        if skipped:
            print(f"skipping LLM systems without --llm-mode: {skipped}")
        args.systems = [s for s in args.systems if s not in LLM_SYSTEMS]
    ev = evaluate(Path(args.root), args.systems, args.llm_mode)
    report = {"root": args.root, "n_cases": ev["n_cases"], "systems": {}, "llm_usage": ev["llm_usage"],
              "llm_mode": args.llm_mode}
    keys = ["status_accuracy", "flag_precision", "flag_recall", "flag_f1", "false_positive_rate",
            "correct_reconciliation", "unsupported_resolution_rate", "required_evidence_cited"]
    print(f"{args.root}: {ev['n_cases']} cases, {ev['n_cases'] * 14} findings per system\n")
    print(f"{'system':22}" + "".join(f"{k[:14]:>16}" for k in keys) + f"{'ms/case':>10}")
    for name in args.systems:
        rows = [r for r in ev["rows"] if r["system"] == name]
        m = metrics(rows)
        ci = {k: bootstrap(rows, k, args.boot) for k in ("status_accuracy", "unsupported_resolution_rate")} if args.boot else {}
        m["ms_per_case"] = 1000 * ev["timing"][name] / ev["n_cases"]
        fam = {}
        for r in rows:
            f = fam.setdefault(r["family"], {"n": 0, "correct": 0, "cases": set()})
            f["n"] += 1
            f["correct"] += r["pred"] == r["true"]
            f["cases"].add(r["case"])
        per_family = {k: {"accuracy": v["correct"] / v["n"], "findings": v["n"], "cases": len(v["cases"])}
                      for k, v in sorted(fam.items())}
        conf = {}
        for r in rows:
            conf.setdefault(r["true"], {}).setdefault(r["pred"], 0)
            conf[r["true"]][r["pred"]] += 1
        report["systems"][name] = {"metrics": m, "ci95": ci, "per_family": per_family, "confusion": conf,
                                   "errors": [r for r in rows if r["pred"] != r["true"]]}
        print(f"{name:22}" + "".join(f"{m[k]:16.3f}" for k in keys) + f"{m['ms_per_case']:10.1f}")
    for name in args.systems:
        ci = report["systems"][name]["ci95"]
        if ci:
            print(f"  {name}: status accuracy 95% CI {ci['status_accuracy'][0]:.3f}-{ci['status_accuracy'][1]:.3f}; "
                  f"unsupported resolution 95% CI {ci['unsupported_resolution_rate'][0]:.3f}-{ci['unsupported_resolution_rate'][1]:.3f}")
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
