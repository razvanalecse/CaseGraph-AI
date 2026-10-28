"""Demo case with a holder and a co-borrower (data/synthetic/checklist/c01-00-m).

The holder's five documents come from s01-00-m; the co-borrower sent only the identity record and the
salary certificate of another consistent case whose certificate is at most 30 days old at the holder's case
date, so the checklist asks the co-borrower for a payslip and a bank statement.

    python -m casegen.coborrower_case --out data
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from datetime import date

HOLDER, CASE_ID = "s01-00-m", "c01-00-m"
CANDIDATES = ("s01", "s06", "s16", "s17")          # families whose identity record and certificate are in order


def _coborrower(out: Path, case_date: date) -> Path:
    for d in sorted((out / "synthetic" / "dev").iterdir()):
        if d.name == HOLDER or d.name.split("-")[0] not in CANDIDATES or not d.name.endswith("-m"):
            continue
        claims = json.loads((d / "truth" / "claims.json").read_text())
        issue = next((c["value"] for c in claims if c["doc_type"] == "salary_certificate" and c["key"] == "issue_date"), None)
        if issue and 0 <= (case_date - date.fromisoformat(issue)).days <= 30:
            return d
    raise SystemExit("no co-borrower case with a recent certificate")


def build(out: Path) -> Path:
    src = out / "synthetic" / "dev" / HOLDER
    meta = json.loads((src / "case.json").read_text())
    co = _coborrower(out, date.fromisoformat(meta["case_date"]))
    dst = out / "synthetic" / "checklist" / CASE_ID
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src / "docs", dst / "docs")
    shutil.copy(co / "docs" / "01_id_record.pdf", dst / "docs" / "06_id_record_codebitor.pdf")
    shutil.copy(co / "docs" / "03_salary_certificate.pdf", dst / "docs" / "07_salary_certificate_codebitor.pdf")
    (dst / "case.json").write_text(json.dumps({
        "case_id": CASE_ID, "split": "demo", "family": "c01", "twin": False, "template": meta.get("template", "A"),
        "case_date": meta["case_date"],
        "description": "Titular și codebitor: titularul are dosarul complet; codebitorul a trimis doar actul de identitate și adeverința.",
        "documents": sorted(p.name for p in (dst / "docs").glob("*.pdf"))}, ensure_ascii=False, indent=1))
    return dst


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data"))
    print(build(ap.parse_args().out))
