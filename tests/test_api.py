"""API flow: list -> investigate -> request evidence -> add document -> counterfactual -> review."""
import pytest
from fastapi.testclient import TestClient

from casegraph import store


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "t.db")
    monkeypatch.setattr(store, "DATA", store.DATA)   # dataset stays where build put it
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    from casegraph.api import app
    with TestClient(app) as c:
        yield c
    store.reset_case("s03-01-t")


def test_demo_flow(client):
    cases = client.get("/api/cases").json()
    assert any(c["case_id"] == "s03-01-t" for c in cases)
    assert not any(c["split"] == "test" for c in cases)          # held-out hidden by default

    r = client.post("/api/cases/s03-01-t/investigate", json={"system": "B3", "use_llm": False}).json()["result"]
    st = {f["rule_id"]: f["status"] for f in r["findings"]}
    assert st["R07"] == "insufficient_evidence" and r["actions"][0]["kind"] == "request_full_statement"

    cmp = client.get("/api/cases/s03-01-t/compare").json()
    assert cmp["B0"]["findings"]["R07"] == "contradicted"

    g = client.get("/api/cases/s03-01-t/graph").json()
    assert g["nodes"] and g["edges"]

    detail = client.get("/api/cases/s03-01-t").json()
    assert detail["extra_documents"] == ["07_bank_statement_complete.pdf"]
    doc = detail["documents"][0].removesuffix(".pdf")
    assert client.get(f"/api/cases/s03-01-t/documents/{doc}/page/1.png").headers["content-type"] == "image/png"

    client.post("/api/cases/s03-01-t/documents", data={"extra_name": "07_bank_statement_complete.pdf"})
    r2 = client.post("/api/cases/s03-01-t/investigate", json={"system": "B3", "use_llm": False}).json()["result"]
    assert {f["rule_id"]: f["status"] for f in r2["findings"]}["R07"] == "explained"
    assert r2["routing"] == "clear"

    # what if the payslip net were 500 higher? -> no longer explained; edited claim marked hypothetical
    net_claim = next(c for c in r2["claims"] if c["key"] == "net" and c["doc_type"] == "payslip")
    cf = client.post("/api/cases/s03-01-t/counterfactual",
                     json={"overrides": {net_claim["claim_id"]: str(float(net_claim["value"]) + 500)}}).json()
    r07 = next(d for d in cf["diffs"] if d["rule_id"] == "R07")
    assert r07["before"] == "explained" and r07["after"] != "explained"
    assert any(c["state"] == "hypothetical" for c in cf["after"]["claims"])
    # baseline untouched
    assert client.get("/api/cases/s03-01-t").json()["result"]["routing"] == "clear"

    rv = client.post("/api/cases/s03-01-t/reviews", json={"finding_id": "s03-01-t:R07", "decision": "accept"})
    assert rv.status_code == 200
    assert client.get("/api/status").json()["reviews"] == 1


def test_upload_rejects_non_pdf(client):
    r = client.post("/api/cases", files={"files": ("x.pdf", b"hello", "application/pdf")})
    assert r.status_code == 400


def test_real_case_flow(client, tmp_path, monkeypatch):
    """Upload (anonymised) -> investigate -> annotate -> scored by the benchmark."""
    import shutil
    from pathlib import Path
    from casegraph.bench.findings import evaluate, metrics
    monkeypatch.setattr(store, "DATA", tmp_path)
    src = Path(__file__).resolve().parents[1] / "data/synthetic/dev/s03-00-m/docs"
    files = [("files", (p.name, p.read_bytes(), "application/pdf")) for p in sorted(src.glob("*.pdf"))]
    r = client.post("/api/cases", files=files, data={"case_date": "2026-11-10", "anonymize": "true"}).json()
    assert r["anonymization"]["anonymized"] and r["anonymization"]["residual"] == []
    cid = r["case_id"]
    res = client.post(f"/api/cases/{cid}/investigate", json={"system": "B3", "use_llm": False}).json()["result"]
    files_by_doc = {d["doc_id"]: d["filename"] for d in res["documents"]}
    truth = {
        "claims": [{"doc_file": files_by_doc[c["doc_id"]], "doc_type": c["doc_type"], "key": c["key"], "value": c["value"]}
                   for c in res["claims"]],
        "transactions": [{"doc_file": files_by_doc[t["doc_id"]], "booked_on": t["booked_on"], "amount": t["amount"],
                          "currency": t["currency"], "counterparty": t["counterparty"], "description": t["description"]}
                         for t in res["transactions"]],
        "findings": [{"rule_id": f["rule_id"], "status": f["status"], "acceptable_hypotheses": ["multiple_payments"],
                      "required_evidence": []} for f in res["findings"]],
    }
    assert client.post(f"/api/cases/{cid}/truth", json=truth).status_code == 200
    assert client.get(f"/api/cases/{cid}/truth").json()["findings"]
    ev = evaluate(tmp_path / "real", ["B3"])
    assert ev["n_cases"] == 1 and metrics(ev["rows"])["status_accuracy"] == 1.0


def test_operator_services(client):
    client.post("/api/cases/s03-01-t/investigate", json={"system": "B3", "use_llm": False})
    a = client.post("/api/cases/s03-01-t/ask", json={"question": "De ce e R07 deschis?"}).json()
    assert a["source"] == "rules" and "R07" in a["answer"]
    letter = client.get("/api/cases/s03-01-t/letter").json()
    assert letter["items"] and "extrasul de cont" in letter["body"].lower()
    pdf = client.get("/api/cases/s03-01-t/audit.pdf")
    assert pdf.headers["content-type"] == "application/pdf" and pdf.content.startswith(b"%PDF")
