"""Document checklist: requirements chosen by product, stage, participant and income; documents attributed to the
right person; co-borrowers kept out of the holder's cross-checks; one consolidated request without duplicates."""
import json
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from casegraph import requirements as rq, store
from casegraph.pipeline import run_case

SYN = Path(__file__).resolve().parents[1] / "data" / "synthetic"


def _coborrower_name() -> str:
    """The co-borrower of c01-00-m, as printed on their identity record (the generator picks them)."""
    from casegraph.extract.pdf_parser import extract_document
    e = extract_document("c", Path(__file__).resolve().parents[1] / "data/synthetic/checklist/c01-00-m/docs/06_id_record_codebitor.pdf")
    return next(c.value for c in e.claims if c.key == "person_name").title()


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "r.db")


def _run(case_dir):
    meta = json.loads((case_dir / "case.json").read_text())
    res = run_case(case_dir.name, case_dir / "docs", date.fromisoformat(meta["case_date"]))
    return res, json.loads(res.model_dump_json()), date.fromisoformat(meta["case_date"])


def _item(ev, req_id, who_role="Titular"):
    return next(i for i in ev["items"] if i["req_id"] == req_id and i["who"].startswith(who_role))


def test_clean_case_is_complete_and_asks_nothing():
    _, r, d = _run(SYN / "dev" / "s01-00-m")
    ev = rq.evaluate("s01-00-m", r, d)
    assert ev["complete"] and rq.consolidated_request(ev) is None
    assert _item(ev, "venit_salariu")["status"] == "indeplinita" and _item(ev, "credit_refinantat", "Pentru dosar")["status"] == "neaplicabila"


def test_expired_identity_card_is_incomplete_and_requested():
    _, r, d = _run(SYN / "dev" / "s19-00-m")
    ev = rq.evaluate("s19-00-m", r, d)
    assert _item(ev, "identitate")["status"] == "incompleta" and "expirat" in _item(ev, "identitate")["reason"]
    assert "Act de identitate valabil" in rq.consolidated_request(ev) and not ev["complete"]


def test_statement_present_but_failing_the_cross_checks_is_incomplete_without_jargon_for_the_client():
    _, r, d = _run(SYN / "dev" / "s08-00-m")
    ev = rq.evaluate("s08-00-m", r, d)
    assert _item(ev, "extras_cont")["status"] == "incompleta" and "R14" in _item(ev, "extras_cont")["reason"]
    text = rq.consolidated_request(ev)
    assert "Extras de cont" in text and "R14" not in text


def test_coborrower_documents_are_attributed_and_kept_out_of_the_holder_checks():
    res, r, d = _run(SYN / "checklist" / "c01-00-m")
    assert res.routing == "clear" and all(f.status.value == "consistent" for f in res.findings if f.rule_id == "R02")
    co = _coborrower_name()
    assert [p["name"] for p in res.report["coborrowers"]] == [co]
    ev = rq.evaluate("c01-00-m", r, d)
    roles = {p["role"] for p in ev["profile"]["participants"]}
    assert roles == {"titular", "codebitor"}
    owners = {x["filename"]: x["how"] for x in ev["documents"]}
    assert owners["06_id_record_codebitor.pdf"] == "CNP" and owners["05_bank_statement.pdf"] == "nume"
    assert _item(ev, "extras_cont", "Codebitor")["status"] == "lipsa" and _item(ev, "extras_cont")["status"] == "indeplinita"
    text = rq.consolidated_request(ev)
    assert f"Codebitor {co}" in text and "Titular" not in text and text.count("Extras de cont") == 1


def test_refinancing_profile_adds_manual_items_until_the_analyst_confirms_them():
    _, r, d = _run(SYN / "dev" / "s01-00-m")
    parts = rq.profile("s01-00-m", r)["participants"]
    rq.save_profile("s01-00-m", {"product": "refinantare", "stage": "preaprobare", "participants": parts}, "ana")
    ev = rq.evaluate("s01-00-m", r, d)
    assert _item(ev, "credit_refinantat", "Pentru dosar")["status"] == "necesita_confirmare" and not ev["complete"]
    assert "adresa de refinanțare" in rq.consolidated_request(ev)
    for req in ("credit_refinantat", "sold_la_zi"):
        rq.confirm("s01-00-m", req, "dosar", "ana", "primit pe e-mail")
    ev = rq.evaluate("s01-00-m", r, d)
    assert ev["complete"] and "confirmat de ana" in _item(ev, "sold_la_zi", "Pentru dosar")["reason"]


def test_profile_is_validated():
    with pytest.raises(ValueError):
        rq.save_profile("x", {"product": "nevoi_personale", "stage": "preaprobare", "participants": [
            {"cnp": "2900528284736", "role": "titular", "income": "salariu"}, {"cnp": "1891114187345", "role": "titular", "income": "salariu"}]}, "ana")
    with pytest.raises(ValueError):
        rq.save_profile("x", {"product": "leasing", "stage": "preaprobare", "participants": []}, "ana")


def test_api_flow(monkeypatch):
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    from casegraph.api import app
    with TestClient(app) as api:
        assert api.get("/api/cases/c01-00-m/checklist").status_code == 400                 # not investigated yet
        api.post("/api/cases/c01-00-m/investigate", json={"use_llm": False})
        ev = api.get("/api/cases/c01-00-m/checklist").json()
        assert len(ev["profile"]["participants"]) == 2 and ev["request_text"]
        r = api.post("/api/cases/c01-00-m/checklist/request").json()
        assert r["request"]["kind"] == "checklist" and _coborrower_name() in r["request"]["message"]
        parts = ev["profile"]["participants"]
        assert api.put("/api/cases/c01-00-m/checklist/profile", json={"product": "refinantare", "stage": "preaprobare",
                                                                        "participants": parts}).status_code == 200
        assert api.post("/api/cases/c01-00-m/checklist/confirm", json={"req_id": "nope", "participant": "dosar"}).status_code == 404
