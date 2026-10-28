"""End-to-end workflow with authentication on: analyst request -> client portal upload (CSRF) ->
background re-analysis -> diff with document attribution -> notifications, worksheet, integrity."""
import importlib
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from casegraph import store

CASE = "s03-01-t"
EXTRA = "07_bank_statement_complete.pdf"


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "w.db")
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    monkeypatch.setenv("CASEGRAPH_AUTH", "1")
    monkeypatch.setenv("CASEGRAPH_DEMO_USERS", "1")
    import casegraph.api as mod
    mod = importlib.reload(mod)
    with TestClient(mod.app) as c:
        yield c
    store.reset_case(CASE)
    monkeypatch.setenv("CASEGRAPH_AUTH", "0")
    importlib.reload(mod)


def _bearer(c, user):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": user, "password": "demo"}).json()["token"]}


def _wait(c, job_id, h):
    for _ in range(200):
        j = c.get(f"/api/jobs/{job_id}", headers=h).json()
        if j["status"] in ("done", "failed"):
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_request_upload_reanalysis_loop(api):
    op = _bearer(api, "operator")
    r = api.post(f"/api/cases/{CASE}/investigate", headers=op, json={"system": "B3", "use_llm": False}).json()["result"]
    action = r["actions"][0]
    req = api.post(f"/api/cases/{CASE}/requests", headers=op,
                   json={"kind": action["kind"], "message": action["question_ro"], "rule_ids": action["rule_id"].split(",")}).json()
    assert req["delivered_to"] == "client"

    # the client logs in with the cookie, like the browser does
    assert api.post("/api/auth/login", json={"username": "client", "password": "demo"}).status_code == 200
    assert api.get("/api/cases").status_code == 403                    # no access to the analyst API
    view = api.get(f"/api/portal/cases/{CASE}").json()
    assert view["stage"] == 3 and view["requests"][0]["status"] == "open"
    assert "findings" not in view                                       # no internal results in the portal
    assert api.get("/api/notifications").json()["unread"] == 1

    pdf = (Path(store.get_case(CASE)["extra_dir"]) / EXTRA).read_bytes()
    files = {"file": (EXTRA, pdf, "application/pdf")}
    assert api.post(f"/api/portal/cases/{CASE}/upload", files=files, data={"req_id": req["req_id"]}).status_code == 403   # no CSRF header
    csrf = {"X-CSRF-Token": api.cookies.get("cg_csrf")}
    up = api.post(f"/api/portal/cases/{CASE}/upload", files=files, data={"req_id": req["req_id"]}, headers=csrf)
    assert up.status_code == 200, up.text
    assert api.post(f"/api/portal/cases/{CASE}/upload", files=files, headers=csrf).status_code == 409   # same file twice
    assert api.post(f"/api/portal/cases/{CASE}/upload", files={"file": ("x.pdf", b"not a pdf", "application/pdf")},
                    headers=csrf).status_code == 400
    assert _wait(api, up.json()["job_id"], op)["status"] == "done"

    view = api.get(f"/api/portal/cases/{CASE}").json()
    assert view["progress"]["open_after"] < view["progress"]["open_before"]
    assert view["requests"][0]["status"] == "received"

    d = api.get(f"/api/cases/{CASE}/diff", headers=op).json()
    r07 = next(c for c in d["changes"] if c["rule_id"] == "R07")
    assert r07["direction"] == "resolved" and any(EXTRA.split("_", 1)[1] in v for v in r07["via"])
    assert d["open_after"] < d["open_before"]
    assert api.get("/api/notifications", headers=op).json()["unread"] >= 1

    api.post(f"/api/cases/{CASE}/notes", headers=op, json={"rule_id": "R07", "text": "Tranșe verificate în extras.", "flag": "verified"})
    ws = api.get(f"/api/cases/{CASE}/worksheet.md", headers=op).text
    assert "SHA-256" in ws and "Tranșe verificate" in ws and "Jurnal de audit: intact" in ws

    actions = {e["action"] for e in api.get("/api/audit", headers=_bearer(api, "supervizor")).json()["entries"]}
    assert {"document_received", "auto_reanalysis"} <= actions


def test_client_isolation_and_integrity(api):
    adm = _bearer(api, "admin")
    api.post("/api/users", headers=adm, json={"username": "alt", "password": "demo", "role": "client"})
    alt = _bearer(api, "alt")
    assert api.get(f"/api/portal/cases/{CASE}", headers=alt).status_code == 404     # other client's case looks missing
    assert api.get("/api/portal/cases", headers=alt).json() == []

    op = _bearer(api, "operator")
    api.post(f"/api/cases/{CASE}/investigate", headers=op, json={"system": "B3", "use_llm": False})
    # fork the case (adding a document copies it out of the dataset), then tamper with a copied file
    api.post(f"/api/cases/{CASE}/documents", headers=op, data={"extra_name": EXTRA})
    docs = Path(store.get_case(CASE)["docs_dir"])
    target = docs / "04_payslip.pdf"
    assert api.get(f"/api/cases/{CASE}/documents/04_payslip/page/1.png", headers=op).status_code == 200
    target.write_bytes(target.read_bytes() + b"\n% modified")
    assert api.get(f"/api/cases/{CASE}/documents/04_payslip/page/1.png", headers=op).status_code == 409
    assert api.get(f"/api/cases/{CASE}/documents/04_payslip/integrity", headers=op).json()["status"] == "modified"


def test_client_timeline_reads_like_a_story():
    """The client sees the case opened first and repeated automatic checks as one line."""
    from casegraph.workflow import client_timeline
    hist = [{"created_at": f"2026-10-28T1{i}:00:00"} for i in range(4)]
    reqs = [{"created_at": "2026-10-28T13:30:00", "doc_name": "extrasul de cont", "fulfilled_at": "2026-10-28T13:45:00"}]
    tl = client_timeline("2026-10-28T12:30:00", hist, reqs)              # the case row was re-registered after a check
    assert [t["text"] for t in tl] == ["Dosarul a fost deschis", "Documentele au fost verificate automat (de 4 ori)",
                                       "Ți-am cerut extrasul de cont", "Ai trimis extrasul de cont"]
    assert tl[0]["at"] == "2026-10-28T10:00:00" and tl[1]["at"] == "2026-10-28T13:00:00"
