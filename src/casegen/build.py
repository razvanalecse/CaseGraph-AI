"""Build CaseGraph-Synthetic.

    python -m casegen.build --out data --seed 20261025

Per family: dev = main, twin, main; val = twin; test = main, twin.
Families without a twin (s01, s12) use the main variant everywhere.
Dev/val use templates A, B and C; the held-out test split uses template D only
and is written to <out>/heldout so it can be kept away from development.
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
from pathlib import Path

from casegen.latent import sample_latent
from casegen.render import render_case
from casegen.scenarios import FAMILIES, HAS_TWIN, apply_scenario
from casegraph.models import CaseManifest

PLAN = [("dev", False), ("dev", True), ("dev", False), ("val", True), ("test", False), ("test", True)]


def split_dir(out: Path, split: str) -> Path:
    return out / ("heldout" if split == "test" else "synthetic") / split


def build(out: Path, base_seed: int, per_family_plan=PLAN) -> list[CaseManifest]:
    manifests = []
    for fi, family in enumerate(FAMILIES):
        for i, (split, twin) in enumerate(per_family_plan):
            twin = twin and family in HAS_TWIN
            seed = base_seed * 1000 + fi * 10 + i
            tpl = "D" if split == "test" else random.Random(seed).choice("ABC")
            case_id = f"{family}-{i:02d}-{'t' if twin else 'm'}"
            lc = sample_latent(case_id, seed, family, twin, split, tpl)
            apply_scenario(lc)
            case_dir = split_dir(out, split) / case_id
            if case_dir.exists():
                shutil.rmtree(case_dir)
            rendered = render_case(lc, case_dir / "docs")
            _render_extra_evidence(lc, case_dir)
            manifest = CaseManifest(
                case_id=case_id, seed=seed, family=family, twin=lc.twin, split=split,
                template=tpl, case_date=lc.case_date,
                documents=sorted(p.name for p in (case_dir / "docs").glob("*.pdf")),
                description=lc.description,
            )
            truth = case_dir / "truth"
            truth.mkdir(parents=True, exist_ok=True)
            _dump(case_dir / "case.json", manifest.model_dump(mode="json"))
            _dump(truth / "claims.json", [c.model_dump(mode="json") for c in rendered.claims])
            _dump(truth / "transactions.json", [t.model_dump(mode="json") for t in rendered.transactions])
            _dump(truth / "findings.json", [f.model_dump(mode="json") for f in lc.truth.values()])
            manifests.append(manifest)
    return manifests


def _render_extra_evidence(lc, case_dir: Path) -> None:
    """Documents that answer the case's top evidence request, for the demo's
    "evidence arrives" step. Not part of the case; never scored as such."""
    if lc.family == "s03" and lc.twin:
        from casegen.latent import add_months, month_end
        lc.statement_start = lc.pay_month
        lc.statement_end = month_end(add_months(lc.pay_month, 1))
        lc.documents = ["bank_statement"]
        out = case_dir / "extra"
        render_case(lc, out)
        (out / "01_bank_statement.pdf").rename(out / "07_bank_statement_complete.pdf")


def _dump(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data")
    ap.add_argument("--seed", type=int, default=20261025)
    args = ap.parse_args()
    ms = build(Path(args.out), args.seed)
    by_split: dict[str, int] = {}
    for m in ms:
        by_split[m.split] = by_split.get(m.split, 0) + 1
    print(f"built {len(ms)} cases: {by_split}")


if __name__ == "__main__":
    main()
