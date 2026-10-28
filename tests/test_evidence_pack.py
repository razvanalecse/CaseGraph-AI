"""The evidence dossier: every value links to a crop of the original document; a changed file is refused."""
import json
from datetime import date
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from casegraph import store
from casegraph.evidence_pack import DocumentChanged, _exhibits, evidence_pdf
from casegraph.pipeline import run_case

ROOT = Path(__file__).resolve().parents[1] / "data" / "synthetic"


def _result(case_dir):
    meta = json.loads((case_dir / "case.json").read_text())
    return run_case(case_dir.name, case_dir / "docs", date.fromisoformat(meta["case_date"]))


def test_every_cited_value_has_an_exhibit_and_a_working_link():
    case = ROOT / "dev" / "s08-00-m"
    r = _result(case)
    exhibits, ref, finding_refs = _exhibits(r)
    cited = {cid for f in r.findings for cid in f.rule_result.claim_ids}
    assert cited and cited <= set(ref)                                   # nothing a check relies on is left without proof
    doc = pymupdf.open(stream=evidence_pdf(r, {"docs_dir": str(case / "docs")}))
    links = [l for p in doc for l in p.get_links()]
    assert len(links) >= len(exhibits) and all(l["kind"] == pymupdf.LINK_GOTO and 0 <= l["page"] < doc.page_count for l in links)
    boxes = {(e["span"].doc_id, e["span"].page, e["span"].bbox) for e in exhibits}          # two values on one line share a crop
    assert sum(len(p.get_images()) for p in doc) >= len(boxes)


def test_edited_document_signals_are_exhibits_too():
    case = ROOT / "forensics" / "f01-00-m"
    text = "".join(p.get_text() for p in pymupdf.open(stream=evidence_pdf(_result(case), {"docs_dir": str(case / "docs")})))
    assert "Semne de editare" in text and "F1 · Text acoperit de o casetă" in text and "9 126,00" in text


def test_changed_file_is_refused(tmp_path):
    case = ROOT / "dev" / "s01-00-m"
    r = _result(case)
    docs = tmp_path / "docs"
    docs.mkdir()
    for p in (case / "docs").glob("*.pdf"):
        (docs / p.name).write_bytes(p.read_bytes())
    slip = next(docs.glob("*payslip*.pdf"))
    slip.write_bytes(slip.read_bytes() + b"\n%edited")
    with pytest.raises(DocumentChanged):
        evidence_pdf(r, {"docs_dir": str(docs)})


def test_api_serves_the_dossier(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "e.db")
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    from casegraph.api import app
    with TestClient(app) as api:
        assert api.get("/api/cases/s01-00-m/evidence.pdf").status_code == 400          # not investigated yet
        api.post("/api/cases/s01-00-m/investigate", json={"use_llm": False})
        r = api.get("/api/cases/s01-00-m/evidence.pdf")
        assert r.status_code == 200 and r.content.startswith(b"%PDF")
