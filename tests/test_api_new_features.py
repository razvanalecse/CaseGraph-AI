"""The newer endpoints through the real app: intake preview and create, the mixed pile, the credit form,
portfolio questions, the executive one-pager, learning from corrections and the external-AI gate."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from casegraph import learning, store

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "data" / "synthetic" / "dev" / "s01-00-m" / "docs"
S01_DATE = __import__("json").loads((DOCS.parent / "case.json").read_text())["case_date"]


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "n.db")
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    monkeypatch.setenv("CASEGRAPH_LEARNING", "1")
    from casegraph.api import app
    with TestClient(app) as c:
        yield c
    learning.ENABLED = False
    learning._invalidate()


def _pdfs():
    return [("files", (p.name, p.read_bytes(), "application/pdf")) for p in sorted(DOCS.glob("*.pdf"))]


def test_intake_preview_then_create(client):
    pre = client.post("/api/intake/preview", files=_pdfs())
    assert pre.status_code == 200 and len(pre.json()["documents"]) == 5
    made = client.post("/api/cases", files=_pdfs(), data={"case_date": S01_DATE}).json()
    cid = made["case_id"]
    assert made["anonymization"]["anonymized"] and client.get(f"/api/cases/{cid}").json()["data_status"] == "anonimizat"
    r = client.post(f"/api/cases/{cid}/investigate", json={"use_llm": False}).json()["result"]
    assert r["routing"] in ("clear", "request_evidence", "human_review")


def test_original_upload_is_refused_by_external_ai(client):
    cid = client.post("/api/cases", files=_pdfs(), data={"case_date": S01_DATE, "anonymize": "false"}).json()["case_id"]
    assert client.get(f"/api/cases/{cid}").json()["data_status"] == "original"
    r = client.post(f"/api/cases/{cid}/investigate", json={"use_llm": True})
    assert r.status_code == 403 and "neanonimizate" in r.json()["detail"]
    assert client.post(f"/api/cases/{cid}/investigate", json={"use_llm": False}).status_code == 200


def test_pile_sorts_and_files(client):
    z = client.get("/api/intake/pile/demo.zip").content
    pre = client.post("/api/intake/pile", files=[("files", ("teanc.zip", z, "application/zip"))]).json()
    assert pre["files"] == 30 and len(pre["groups"]) == 6 and "cases" not in pre
    out = client.post("/api/intake/pile", files=[("files", ("teanc.zip", z, "application/zip"))], data={"apply": "true"}).json()
    assert len(out["cases"]) == 6 and all(c["routing"] for c in out["cases"])


def test_credit_form_ask_and_executive(client):
    client.post("/api/cases/s01-00-m/investigate", json={"use_llm": False})
    f = client.get("/api/cases/s01-00-m/credit-form?amount=40000&months=48&rate=8").json()
    assert f["fields_total"] > 20 and f["stats"]["lipsă"] == 0
    assert client.get("/api/cases/s01-00-m/credit-form.pdf").content[:4] == b"%PDF"
    assert "salariu_net" in client.get("/api/cases/s01-00-m/credit-form/core.json").json()["fields"]
    a = client.get("/api/ask", params={"q": "câte dosare au salariul peste 1.000 lei?"}).json()
    assert a["understood"] == ["salariul net peste 1.000 lei"] and a["count"] >= 1
    assert client.get("/api/executive.pdf").content[:4] == b"%PDF"


def test_correction_is_learned_through_the_api(client):
    demo = {c["description"]: c["case_id"] for c in client.get("/api/cases").json() if (c.get("description") or "").startswith(learning.DEMO_PREFIX)}
    assert len(demo) == 2
    a = next(v for k, v in demo.items() if "Ionescu" in k)            # the certificate that prints 7.430 lei
    b = next(v for k, v in demo.items() if "Popa" in k)
    doc = client.get(f"/api/cases/{a}").json()["documents"][0].removesuffix(".pdf")
    out = client.post(f"/api/cases/{a}/corrections", json={"doc_id": doc, "key": "declared_income", "value": "7.430 lei"}).json()
    assert out["learned"]
    r = client.post(f"/api/cases/{b}/investigate", json={"use_llm": False}).json()["result"]
    learned = [c for c in r["claims"] if c["key"] == "declared_income"]
    assert learned and learned[0]["extractor"] == "learned"
    assert client.get("/api/learning").json()["corrections"] == 1
