"""The loan and property documents in another layout (template B: a two-column table with other labels) and as
image-only scans read by OCR. Template B must give exactly the template-A result. A scan may lose or misread a
value; then the case must never look fine: the field is flagged for the analyst to confirm on the document."""
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import pytest

from casegraph import property as prop, refinancing, requirements as rq, store
from casegraph.pipeline import run_case
from casegen import property_case, refinancing as gen_loans

ROOT = Path(__file__).resolve().parents[1]
HOLDER = [{"cnp": "2900528284736", "name": "Stoica Ana"}]
OCR = sys.platform == "darwin" or shutil.which("tesseract")


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "v.db")


def _build(tmp: Path, gen, template: str, scanned: bool):
    (tmp / "synthetic/dev").mkdir(parents=True, exist_ok=True)
    if not (tmp / "synthetic/dev/s01-00-m").exists():
        shutil.copytree(ROOT / "data/synthetic/dev/s01-00-m", tmp / "synthetic/dev/s01-00-m")
    case = gen.build(tmp, template, scanned)
    day = date.fromisoformat(json.loads((case / "case.json").read_text())["case_date"])
    return json.loads(run_case(case.name, case / "docs", day).model_dump_json()), day


def _loans(r, day):
    return [(x["ok"], sorted({p["kind"] for p in x["problems"]})) for x in refinancing.loans(r, day, HOLDER)]


def test_template_b_loans_read_like_template_a(tmp_path):
    a = _build(tmp_path / "a", gen_loans, "A", False)
    b = _build(tmp_path / "b", gen_loans, "B", False)
    assert _loans(*b) == _loans(*a) == [(True, []), (False, ["stale"]), (False, ["conflict"])]
    assert refinancing.totals(refinancing.loans(*b, HOLDER)) == refinancing.totals(refinancing.loans(*a, HOLDER))


def test_template_b_property_reads_like_template_a(tmp_path):
    a, da = _build(tmp_path / "a", property_case, "A", False)
    b, db = _build(tmp_path / "b", property_case, "B", False)
    sa, sb = prop.sheet(a, da, HOLDER), prop.sheet(b, db, HOLDER)
    assert sb["conflicts"] == sa["conflicts"] == ["cadastral_number", "property_address"]
    assert {k: v["value"] for k, v in sb["fields"].items()} == {k: v["value"] for k, v in sa["fields"].items()}


def test_a_field_that_could_not_be_read_is_never_taken_as_agreement():
    r = {"documents": [{"doc_id": "c", "filename": "c.pdf", "doc_type": "loan_contract"},
                       {"doc_id": "l", "filename": "l.pdf", "doc_type": "refinancing_letter"}],
         "claims": [{"doc_id": "c", "key": "contract_number", "value": "X-1"}, {"doc_id": "c", "key": "principal", "value": "100.00"},
                    {"doc_id": "c", "key": "repayment_iban", "value": "RO49AAAA1B31007593840000"},
                    {"doc_id": "l", "key": "contract_number", "value": "X-1"}, {"doc_id": "l", "key": "balance", "value": "50.00"},
                    {"doc_id": "l", "key": "balance_date", "value": "2026-10-20"}]}            # the letter's IBAN was not read
    loan = refinancing.loans(r, date(2026, 10, 28))[0]
    assert not loan["ok"] and [p["kind"] for p in loan["problems"]] == ["unread"]
    assert "l.pdf" in loan["problems"][0]["what"] and loan["problems"][0]["ask"] is None
    status = rq._loan_check("refinancing_documents", [loan])[0][0]
    assert status == "necesita_confirmare"                            # the analyst confirms; nothing goes to the client


@pytest.mark.skipif(not OCR, reason="needs OCR: Apple Vision on macOS or tesseract")
@pytest.mark.parametrize("template", ["A", "B"])
def test_scanned_loans_never_look_fine_with_a_misread_or_missing_value(tmp_path, template):
    r, day = _build(tmp_path, gen_loans, template, True)
    loans = refinancing.loans(r, day, HOLDER)
    assert len(loans) == 3 and not any(x["ok"] for x in loans)        # every scanned amount or IBAN waits for confirmation
    assert any(p["kind"] == "stale" for p in loans[1]["problems"])    # the real problems are still found
    assert any(p["kind"] in ("conflict", "unread") for p in loans[2]["problems"])
    for x in loans:
        for k in ("balance", "repayment_iban"):
            if k in x["fields"]:
                assert any(p["kind"] == "ocr" and p["field"] == k for p in x["problems"])


@pytest.mark.skipif(not OCR, reason="needs OCR: Apple Vision on macOS or tesseract")
def test_scanned_property_keeps_its_conflicts_and_asks_to_confirm_the_numbers(tmp_path):
    r, day = _build(tmp_path, property_case, "B", True)
    s = prop.sheet(r, day, HOLDER)
    assert {"cadastral_number", "property_address"} <= set(s["conflicts"])
    assert any(p.get("kind") == "ocr" and "număr cadastral" in p["what"] for p in s["problems"])
