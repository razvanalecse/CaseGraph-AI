"""Prefilled credit application: every field has a source and a status; statuses follow the checks."""
from datetime import date
from pathlib import Path

from casegraph import credit_form, store
from casegraph.pipeline import Options, run_case

ROOT = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "dev"


def _analyse(tmp_path, monkeypatch, case_id):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "f.db")
    import json
    meta = json.loads((ROOT / case_id / "case.json").read_text())
    res = run_case(case_id, ROOT / case_id / "docs", date.fromisoformat(meta["case_date"]), Options(system="B3"))
    store.save_result(case_id, "B3", res.model_dump_json(), res.routing, 1.0)
    return res


def test_clean_case_fields_are_verified_with_sources(tmp_path, monkeypatch):
    _analyse(tmp_path, monkeypatch, "s01-00-m")
    f = credit_form.build("s01-00-m", 50000, 60, 9.5)
    personal = {x["id"]: x for x in f["sections"][0]["fields"]}
    assert personal["cnp"]["status"] == "verificat" and personal["cnp"]["source"].startswith("Fișa de identificare")
    assert f["stats"]["lipsă"] == 0 and f["stats"]["verificat"] >= 14
    core = credit_form.core_banking_json(f)
    assert core["fields"]["salariu_net"]["value"] and core["fields"]["grad_indatorare"]["status"] == "calculat"
    assert credit_form.pdf(f)[:4] == b"%PDF"


def test_open_check_leaves_its_fields_to_confirm(tmp_path, monkeypatch):
    res = _analyse(tmp_path, monkeypatch, "s07-00-m")                 # employment start differs between documents
    assert any(x.rule_id == "R08" and x.status.value not in ("consistent", "explained") for x in res.findings)
    f = credit_form.build("s07-00-m", 50000, 60, 9.5)
    start = next(x for s in f["sections"] for x in s["fields"] if x["id"] == "data_angajarii")
    assert start["status"] == "de confirmat"
