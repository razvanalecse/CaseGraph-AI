"""Anonymisation must remove identifiers and leave every finding unchanged."""
import json
from datetime import date
from pathlib import Path

import pymupdf
import pytest

from casegraph import romania as ro
from casegraph.anonymize import anonymize_case
from casegraph.pipeline import run_case

ROOT = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "dev"
CASES = ["s01-00-m", "s03-00-m", "s06-00-m", "s10-00-m", "s10-01-t", "s11-01-t", "s02-01-t"]


@pytest.mark.parametrize("case", CASES)
def test_findings_unchanged_and_identifiers_gone(case, tmp_path):
    src = ROOT / case / "docs"
    if not src.exists():
        pytest.skip("dataset not built")
    m = json.loads((ROOT / case / "case.json").read_text())
    rep = anonymize_case(src, tmp_path)
    assert rep.residual == []
    d = date.fromisoformat(m["case_date"])
    before = {f.rule_id: f.status for f in run_case(case, src, d).findings}
    after = {f.rule_id: f.status for f in run_case(case, tmp_path, d).findings}
    assert before == after
    truth = json.loads((ROOT / case / "truth/claims.json").read_text())
    secrets = {c["value"] for c in truth if c["key"] in ("cnp", "iban")}
    names = {ro.fold(t) for c in truth if c["key"] in ("person_name", "holder_name") for t in c["value"].split()}
    for p in tmp_path.glob("*.pdf"):
        text = "\n".join(pg.get_text() for pg in pymupdf.open(p))
        assert not any(s in text.replace(" ", "") for s in secrets)
        assert not names & {ro.fold(w).strip(",.") for w in text.split()}
