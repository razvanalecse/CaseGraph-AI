"""A demo case with forged documents (data/synthetic/forensics/f01-00-m).

A clean case (family s01) whose payslip net and certificate income were raised by 25% the way a
forger does it: a white box over the amount and the new amount typed on top. The bank statement is
untouched, so the amount recovered from under the box matches the salary actually received.

    python -m casegen.forged_case --out data
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import pymupdf

from casegen.build import _dump
from casegen.latent import sample_latent
from casegen.render import render_case
from casegen.scenarios import apply_scenario
from casegraph.models import CaseManifest


def _styles(v: int) -> list[str]:       # value in bani, in every thousands style the templates use
    base = f"{v // 100:,}"
    c = f"{v % 100:02d}"
    return [base.replace(",", ".") + "," + c, base.replace(",", " ") + "," + c, base.replace(",", "\u00a0") + "," + c,
            base + "." + c, f"{v // 100}," + c, f"{v // 100}." + c]


def cover(path: Path, v_old: int, v_new: int) -> int:
    """White box over every occurrence of the old amount, the new one typed on it in the same style,
    saved as an incremental update."""
    doc = pymupdf.open(path)
    n = 0
    for page in doc:
        for old, new in zip(_styles(v_old), _styles(v_new)):
          for r in page.search_for(old):
            size = max(7.0, r.height * 0.78)
            page.draw_rect(r + (-0.8, -0.6, 0.8, 0.6), color=None, fill=(1, 1, 1))
            page.insert_text((r.x0, r.y1 - r.height * 0.22), new, fontname="helv", fontsize=size)
            n += 1
          if n:
            break
    doc.set_metadata(doc.metadata | {"modDate": "D:20260410093000+00'00'", "producer": "PDF-XChange Editor 10.2"})
    doc.saveIncr()
    doc.close()
    return n


def build(out: Path, seed: int = 20261027) -> str:
    root = out / "synthetic" / "forensics"
    shutil.rmtree(root, ignore_errors=True)
    lc = sample_latent("f01-00-m", seed, "s01", False, "network", "B")
    apply_scenario(lc)
    d = root / lc.case_id
    rendered = render_case(lc, d / "docs")
    net = next(c for c in rendered.claims if c.doc_type == "payslip" and c.key == "net").value
    v = int(round(float(net) * 100))
    old, new = _styles(v)[0], _styles(v * 5 // 4)[0]
    hits = {p.name: cover(p, v, v * 5 // 4) for p in sorted((d / "docs").glob("*.pdf")) if "payslip" in p.name or "certificate" in p.name}
    m = CaseManifest(case_id=lc.case_id, seed=seed, family="f01", twin=False, split="network", template="B",
                     case_date=lc.case_date, documents=sorted(p.name for p in (d / "docs").glob("*.pdf")),
                     description="Fluturașul și adeverința au salariul mărit cu 25% peste o casetă albă; extrasul arată salariul real.")
    (d / "truth").mkdir(parents=True, exist_ok=True)
    _dump(d / "case.json", m.model_dump(mode="json"))
    _dump(d / "truth" / "forgery.json", {"original": old, "forged": new, "files": hits})
    return f"{lc.case_id}: {old} -> {new} in {hits}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data"))
    print(build(ap.parse_args().out))
