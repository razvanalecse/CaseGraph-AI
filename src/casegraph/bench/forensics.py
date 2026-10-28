"""Forensics benchmark: detection on forged copies of held-out documents, and false alarms on
clean generated documents and on real PDFs (Kleister charity reports, Bankstatemently samples,
Romanian bank form templates).

    python -m casegraph.bench.forensics --kleister 600 --out reports/forensics.json
"""
from __future__ import annotations

import argparse
import json
import random
import time
from collections import Counter, defaultdict
from pathlib import Path

from casegraph.forensics import analyse_pdf

EXPECT = {"overlay": "high", "cover": "high", "redact_font": "medium", "editor_only": "info"}
RANK = {"clean": 0, "info": 1, "medium": 2, "high": 3}


def run(forged_root: Path, kleister_n: int, seed: int, heldout_real: bool = True) -> dict:
    labels = json.loads((forged_root / "labels.json").read_text())
    det = defaultdict(Counter)
    recovered = 0
    for l in labels:
        r = analyse_pdf(forged_root / "forged" / l["file"])
        det[l["mode"]][r["level"]] += 1
        if l["mode"] == "cover":
            digits = lambda t: "".join(ch for ch in t if ch.isdigit())
            recovered += any(digits(l["original"]) and digits(l["original"]) in digits(s.get("hidden") or "") for s in r["signals"])
    detection = {m: {"files": sum(c.values()), "levels": dict(c),
                     "detected": sum(v for k, v in c.items() if RANK[k] >= RANK[EXPECT[m]] and (m == "editor_only" or RANK[k] >= 2))}
                 for m, c in det.items()}
    sets = {"synthetic_clean": sorted((forged_root / "clean").glob("*.pdf"))}
    held = Path("reports/forensics_heldout_files.json")
    held_names = set(json.loads(held.read_text())) if held.exists() else set()
    # the reports seen while setting the thresholds: dev-0 0-240, a fixed list (not whatever else is on disk)
    k = []
    if kleister_n > 0:                                # the Kleister set is only read when it is asked for
        from casegraph.bench.kleister import K, items
        k = [K / "pdf" / name for name, _ in items(0, min(kleister_n, 240))]
    k = sorted(p for p in k if p.exists() and p.name not in held_names)
    random.Random(seed).shuffle(k)
    sets["kleister_real"] = k[:kleister_n]
    if held_names and heldout_real:                   # 200 reports downloaded after the thresholds were fixed
        sets["kleister_real_heldout"] = [Path("data/external/kleister/pdf") / n for n in sorted(held_names)]
    sets["bankstatemently_real"] = sorted(Path("data/external/bankstatemently").rglob("*.pdf"))
    sets["ro_templates_real"] = sorted(Path("data/external/ro_templates").rglob("*.pdf"))
    false_alarms, examples = {}, defaultdict(list)
    for name, files in sets.items():
        c, t0, errors = Counter(), time.perf_counter(), 0
        for f in files:
            try:
                r = analyse_pdf(f)
            except Exception:
                errors += 1
                continue
            c[r["level"]] += 1
            for s in r["signals"]:
                if s["severity"] in ("high", "medium") and len(examples[name]) < 8:
                    examples[name].append({"file": f.name, "kind": s["kind"], "detail": s["detail"][:160]})
        n = sum(c.values())
        false_alarms[name] = {"files": n, "levels": dict(c), "high": c["high"], "medium": c["medium"], "errors": errors,
                              "high_rate": round(c["high"] / max(n, 1), 4), "ms_per_file": round((time.perf_counter() - t0) * 1000 / max(n, 1), 1)}
    return {"detection": detection, "cover_original_recovered": {"recovered": recovered, "of": det["cover"].total()},
            "false_alarms": false_alarms, "examples": examples}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--forged", type=Path, default=Path("data/forensics"))
    ap.add_argument("--kleister", type=int, default=600)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--no-heldout-real", action="store_true", help="skip the 200 held-out Kleister reports (slow)")
    a = ap.parse_args()
    res = run(a.forged, a.kleister, a.seed, heldout_real=not a.no_heldout_real)
    for m, d in res["detection"].items():
        print(f"forged {m:12s} detected {d['detected']}/{d['files']}  levels {d['levels']}")
    print("cover: original amount recovered", res["cover_original_recovered"])
    for n, d in res["false_alarms"].items():
        print(f"clean {n:22s} files {d['files']:4d}  high {d['high']}  medium {d['medium']}  levels {d['levels']}  {d['ms_per_file']} ms/file")
    for n, ex in res["examples"].items():
        for e in ex[:4]:
            print("  ", n, e)
    if a.out:
        a.out.write_text(json.dumps(res, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
