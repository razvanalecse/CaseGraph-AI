"""The property sheet: pre-sale contract, land register, cadastral plan and energy certificate read and compared
(demo case p01-00-m: other cadastral number in the pre-sale contract, other street number on the certificate,
a mortgage registered in the land register)."""
import copy
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from casegraph import property as prop, requirements as rq, store
from casegraph.extract.pdf_parser import extract_document
from casegraph.pipeline import run_case

CASE = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "checklist" / "p01-00-m"
BUYER = [{"cnp": "2900528284736", "name": "Stoica Ana"}]


@pytest.fixture(autouse=True)
def _db(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "p.db")


@pytest.fixture(scope="module")
def result():
    meta = json.loads((CASE / "case.json").read_text())
    res = run_case("p01-00-m", CASE / "docs", date.fromisoformat(meta["case_date"]))
    return json.loads(res.model_dump_json()), date.fromisoformat(meta["case_date"])


def _set(r, key, value, doc_type=None):
    r = copy.deepcopy(r)
    types = {d["doc_id"]: d["doc_type"] for d in r["documents"]}
    for c in r["claims"]:
        if c["key"] == key and (doc_type is None or types[c["doc_id"]] == doc_type):
            c["value"] = value
    return r


def test_property_documents_are_classified_and_read():
    kinds = {p.name: extract_document("p", p) for p in sorted((CASE / "docs").glob("*.pdf"))[5:]}
    assert [e.document.doc_type for e in kinds.values()] == ["purchase_precontract", "land_register_extract", "cadastral_plan", "energy_certificate"]
    lr = {c.key: c.value for c in kinds["08_extras_carte_funciara.pdf"].claims}
    assert lr["cadastral_number"] == "312904-C1-U7" and lr["surface"] == "64.30" and lr["owner_name"] == "Popa Mihai"
    assert {c.key: c.value for c in kinds["10_certificat_energetic.pdf"].claims}["energy_class"] == "B"


def test_demo_differences_are_found_with_their_sources(result):
    r, d = result
    s = prop.sheet(r, d, BUYER)
    assert {p["area"] for p in s["problems"]} == {"consistency", "energy", "land_register"} and not s["ok"]
    assert s["conflicts"] == ["cadastral_number", "property_address"]
    assert s["fields"]["cadastral_number"]["doc"] == "08_extras_carte_funciara.pdf"            # the land register wins
    assert {(a["value"], a["doc"]) for a in s["fields"]["cadastral_number"]["all"]} >= {("312904-C1-U9", "07_antecontract.pdf")}


def test_consistent_property_is_ok(result):
    r, d = result
    r = _set(_set(_set(r, "cadastral_number", "312904-C1-U7"), "property_address", "Str. Fagului nr. 14, ap. 7, Cluj-Napoca, jud. Cluj"),
             "encumbrances", "Nu există")
    s = prop.sheet(r, d, BUYER)
    assert s["ok"] and s["problems"] == []


def test_old_extract_seller_not_owner_and_expired_certificate(result):
    r, d = result
    r = _set(_set(r, "seller_name", "Ionescu Florin"), "valid_until", "2025-01-01", "energy_certificate")
    s = prop.sheet(r, d + timedelta(days=40), BUYER)
    whats = " | ".join(p["what"] for p in s["problems"])
    assert "are 52 de zile" in whats and "nu e proprietarul" in whats and "a expirat la 2025-01-01" in whats


def test_checklist_uses_the_sheet_and_asks_in_plain_words(result):
    r, d = result
    ev = rq.evaluate("p01-00-m", r, d)
    assert (ev["profile"]["product"], ev["profile"]["stage"]) == ("ipotecar_achizitie", "aprobare_finala")
    items = {i["req_id"]: i["status"] for i in ev["items"] if i["who"] == "Pentru dosar"}
    assert items["antecontract"] == "indeplinita"
    assert items["carte_funciara"] == items["certificat_energetic"] == items["concordanta_imobil"] == "incompleta"
    text = rq.consolidated_request(ev)
    assert "clarificarea numărului cadastral" in text and "certificatul energetic corectat, cu adresa" in text
    assert "Banca Delta Test S.A." in text
