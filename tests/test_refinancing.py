"""Refinancing: loan contracts and balance letters are read, grouped per loan, compared, and what is still needed is
asked per loan (demo case r01-00-m: one loan complete, one with a stale balance, one with two different IBANs)."""
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from casegraph import refinancing, requirements as rq, store
from casegraph.extract.pdf_parser import extract_document
from casegraph.pipeline import run_case

CASE = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "checklist" / "r01-00-m"
HOLDER = [{"cnp": "2900528284736", "name": "Stoica Ana"}]


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "f.db")


@pytest.fixture(scope="module")
def result():
    meta = json.loads((CASE / "case.json").read_text())
    res = run_case("r01-00-m", CASE / "docs", date.fromisoformat(meta["case_date"]))
    return json.loads(res.model_dump_json()), date.fromisoformat(meta["case_date"])


def test_loan_documents_are_classified_and_read():
    contract = extract_document("r", CASE / "docs" / "07_contract_credit_1.pdf")
    letter = extract_document("r", CASE / "docs" / "08_adresa_refinantare_1.pdf")
    assert contract.document.doc_type == "loan_contract" and letter.document.doc_type == "refinancing_letter"
    c, l = {x.key: x.value for x in contract.claims}, {x.key: x.value for x in letter.claims}
    assert c["contract_number"] == l["contract_number"] == "CR-2021/04512" and c["principal"] == "60000.00"
    case_date = date.fromisoformat(json.loads((CASE / "case.json").read_text())["case_date"])
    assert l["balance"] == "31240.55" and l["balance_date"] == (case_date - timedelta(days=8)).isoformat()
    assert c["repayment_iban"] == l["repayment_iban"]


def test_three_loans_one_complete_one_stale_one_conflicting(result):
    r, d = result
    loans = refinancing.loans(r, d, HOLDER)
    assert [x["ok"] for x in loans] == [True, False, False]
    assert [p["kind"] for p in loans[1]["problems"]] == ["stale"] and loans[1]["balance_age_days"] == 59
    assert [c["field"] for c in loans[2]["conflicts"]] == ["repayment_iban"]
    assert loans[0]["fields"]["balance"]["doc"] == "08_adresa_refinantare_1.pdf" and loans[0]["fields"]["balance"]["page"] == 1
    assert refinancing.totals(loans) == {"loans": 3, "with_problems": 2, "balance_total": "51372.65"}


def test_missing_balance_and_other_person(result):
    r, d = result
    no_letters = r | {"documents": [x for x in r["documents"] if x["doc_type"] != "refinancing_letter"]}
    assert all(any(p["what"] == "soldul la zi" for p in x["problems"]) for x in refinancing.loans(no_letters, d, HOLDER))
    stranger = refinancing.loans(r, d, [{"cnp": "1891114187345", "name": "Ionescu Florin"}])
    assert all(any(p["kind"] == "other_person" for p in x["problems"]) for x in stranger)


def test_checklist_asks_per_loan_without_internal_codes(result):
    r, d = result
    ev = rq.evaluate("r01-00-m", r, d)
    assert ev["profile"]["product"] == "refinantare"                              # loan documents found: refinancing by default
    items = {i["req_id"]: i for i in ev["items"] if i["who"] == "Pentru dosar"}
    assert items["credit_refinantat"]["status"] == "incompleta" and "cont de rambursare" in items["credit_refinantat"]["reason"]
    assert items["sold_la_zi"]["status"] == "incompleta" and "59 de zile" in items["sold_la_zi"]["reason"]
    text = rq.consolidated_request(ev)
    assert "Banca Beta Test S.A., contract CC-778201: o adresă de refinanțare nouă" in text
    assert "IFN Gama Credit Test S.A., contract IMP-2024/0889" in text and "Banca Alfa" not in text and "R1" not in text
