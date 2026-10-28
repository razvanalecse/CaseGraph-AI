"""Cross-case network scenario (written to data/synthetic/network).

Each case is internally consistent (family s01), so per-case rules clear it. The risk is only
visible across cases:
  n01-00..02  three different applicants whose salary lands in the same bank account
  n01-03/04   the same payslip file (byte-identical) submitted in two applicants' cases
  n01-05      a control case with no links
Truth for the links is in <out>/synthetic/network/links.json.

    python -m casegen.network --out data --seed 20261026
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from casegen.build import _dump
from casegen.latent import sample_latent
from casegen.render import render_case
from casegen.scenarios import apply_scenario
from casegraph.models import CaseManifest

DESC = {0: "Cont comun: salariul intră în același cont ca la alți doi solicitanți.",
        1: "Cont comun: salariul intră în același cont ca la alți doi solicitanți.",
        2: "Cont comun: salariul intră în același cont ca la alți doi solicitanți.",
        3: "Dosar de referință: fluturașul lui a fost refolosit în alt dosar.",
        4: "Document refolosit: fluturașul este identic, octet cu octet, cu cel din alt dosar.",
        5: "Dosar de control, fără legături cu alte dosare."}


def build(out: Path, seed: int) -> list[str]:
    root = out / "synthetic" / "network"
    shutil.rmtree(root, ignore_errors=True)
    latents = []
    for i in range(6):
        lc = sample_latent(f"n01-{i:02d}-m", seed * 100 + i, "s01", False, "network", "ABC"[i % 3])
        apply_scenario(lc)
        latents.append(lc)
    shared = latents[0].iban
    for lc in latents[1:3]:
        lc.iban = shared
    ids = []
    rendered = {}
    for i, lc in enumerate(latents):
        d = root / lc.case_id
        rendered[i] = render_case(lc, d / "docs")
    # n01-04 receives n01-03's payslip file unchanged.
    src = next((root / latents[3].case_id / "docs").glob("*payslip*.pdf"))
    dst = next((root / latents[4].case_id / "docs").glob("*payslip*.pdf"))
    shutil.copyfile(src, dst)
    for i, lc in enumerate(latents):
        d = root / lc.case_id
        claims = [c.model_dump(mode="json") for c in rendered[i].claims]
        if i == 4:
            claims = [c for c in claims if c["doc_file"] != dst.name] + \
                     [c.model_dump(mode="json") | {"doc_file": dst.name} for c in rendered[3].claims if c.doc_file == src.name]
        m = CaseManifest(case_id=lc.case_id, seed=lc.seed, family="n01", twin=False,
                         split="network", template=lc.template, case_date=lc.case_date,
                         documents=sorted(p.name for p in (d / "docs").glob("*.pdf")), description=DESC[i])
        (d / "truth").mkdir(parents=True, exist_ok=True)
        _dump(d / "case.json", m.model_dump(mode="json"))
        _dump(d / "truth" / "claims.json", claims)
        _dump(d / "truth" / "transactions.json", [t.model_dump(mode="json") for t in rendered[i].transactions])
        ids.append(lc.case_id)
    _dump(root / "links.json", [
        {"kind": "account", "value": shared, "cases": ids[0:3]},
        {"kind": "document", "file": dst.name, "cases": [ids[3], ids[4]]},
    ])
    return ids


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data"))
    ap.add_argument("--seed", type=int, default=20261026)
    a = ap.parse_args()
    print(build(a.out, a.seed))


if __name__ == "__main__":
    main()
