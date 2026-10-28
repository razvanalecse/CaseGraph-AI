"""Regression on real documents supplied by the user, stored only in anonymised form
under data/real (git-ignored). Skipped when the folder is absent."""
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from casegraph import romania as ro
from casegraph.extract.pdf_parser import extract_document
from casegraph.pipeline import run_case

REAL = Path(__file__).resolve().parents[1] / "data" / "real" / "rv-01"


@pytest.mark.skipif(not REAL.exists(), reason="real case not present on this machine")
def test_revolut_statement_is_read():
    ex = extract_document("rv-01", REAL / "docs" / "01_bank_statement.pdf")
    c = {k.key: k.value for k in ex.claims}
    assert ex.doc_type == "bank_statement"
    assert ro.iban_is_valid(c["iban"]) and c["iban"].startswith("RO") and "REVO" in c["iban"]
    assert [(t.booked_on, t.amount, t.currency) for t in ex.transactions] == [(date(2026, 10, 15), Decimal("-58.75"), "RON")]
    assert "Către" in ex.transactions[0].description            # continuation detail attached


@pytest.mark.skipif(not REAL.exists(), reason="real case not present on this machine")
def test_single_statement_case_asks_for_documents():
    r = run_case("rv-01", REAL / "docs", date(2026, 10, 25))
    assert r.routing == "request_evidence"
    assert all(f.status.value in ("insufficient_evidence", "consistent") for f in r.findings)


@pytest.mark.parametrize("case_id", ["rv-02", "rv-03"])
def test_payment_proofs_match_reference(case_id):
    d = REAL.parent / case_id
    if not d.exists():
        pytest.skip("real case not present on this machine")
    import json
    truth = json.loads((d / "truth" / "claims.json").read_text())
    pdf = d / "docs" / truth[0]["doc_file"]
    got = {c.key: c.value for c in extract_document(case_id, pdf).claims}
    assert {t["key"]: t["value"] for t in truth}.items() <= got.items()
