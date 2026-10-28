"""GDPR erasure: every trace goes, a certificate stays, the audit chain stays intact."""
import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from casegraph import store


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "p.db")
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    monkeypatch.setenv("CASEGRAPH_AUTH", "1")
    import casegraph.api as mod
    mod = importlib.reload(mod)
    with TestClient(mod.app) as c:
        yield c
    monkeypatch.setenv("CASEGRAPH_AUTH", "0")
    importlib.reload(mod)


def test_erase_uploaded_case(api):
    adm = {"Authorization": "Bearer " + api.post("/api/auth/login", json={"username": "admin", "password": "demo"}).json()["token"]}
    files = [("files", (p.name, p.read_bytes(), "application/pdf")) for p in sorted(Path("data/synthetic/dev/s01-00-m/docs").glob("*.pdf"))]
    cid = api.post("/api/cases", headers=adm, files=files, data={"anonymize": "false"}).json()["case_id"]
    api.post(f"/api/cases/{cid}/investigate", headers=adm, json={"system": "B3", "use_llm": False})
    api.post(f"/api/cases/{cid}/notes", headers=adm, json={"text": "verificat", "flag": "note"})
    docs = Path(store.get_case(cid)["docs_dir"])
    assert docs.exists()

    op = {"Authorization": "Bearer " + api.post("/api/auth/login", json={"username": "operator", "password": "demo"}).json()["token"]}
    assert api.post(f"/api/cases/{cid}/erase", headers=op, json={"reason": "cerere client"}).status_code == 403
    cert = api.post(f"/api/cases/{cid}/erase", headers=adm, json={"reason": "cerere client art. 17"}).json()
    assert cert["records_deleted"]["results"] >= 1 and cert["records_deleted"]["notes"] == 1 and cert["records_deleted"]["cases"] == 1
    assert len(cert["document_fingerprints"]) == 5 and cert["audit"]["chain_ok"]
    assert not docs.exists() and api.get(f"/api/cases/{cid}", headers=adm).status_code == 404
    pdf = api.get(f"/api/privacy/certificates/{cert['certificate_id']}.pdf", headers=adm)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert api.get("/api/audit", headers=adm).json()["chain"]["ok"]
