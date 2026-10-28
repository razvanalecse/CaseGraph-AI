"""API keys and signed webhooks, delivered to a real local HTTP server."""
import importlib
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from casegraph import integrations, store

got = []


class Receiver(BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        got.append(({k.lower(): v for k, v in self.headers.items()}, body))
        self.send_response(204 if json.loads(body)["event"] != "fail" else 500)
        self.end_headers()

    def log_message(self, *a):
        pass


@pytest.fixture()
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "i.db")
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    monkeypatch.setenv("CASEGRAPH_AUTH", "1")
    import casegraph.api as mod
    mod = importlib.reload(mod)
    with TestClient(mod.app) as c:
        yield c
    monkeypatch.setenv("CASEGRAPH_AUTH", "0")
    importlib.reload(mod)


def test_api_key_and_signed_webhook(api):
    srv = HTTPServer(("127.0.0.1", 0), Receiver)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    got.clear()
    tok = api.post("/api/auth/login", json={"username": "admin", "password": "demo"}).json()["token"]
    adm = {"Authorization": f"Bearer {tok}"}
    hook = api.post("/api/integrations/webhooks", headers=adm,
                    json={"url": f"http://127.0.0.1:{srv.server_port}/hook", "events": ["case.analyzed"]}).json()
    key = api.post("/api/integrations/keys", headers=adm, json={"name": "core-banking", "role": "operator"}).json()
    assert key["key"].startswith("cg_")
    with store.connect() as con:
        assert key["key"] not in json.dumps([dict(r) for r in con.execute("SELECT * FROM api_keys")])   # only the hash

    h = {"X-API-Key": key["key"]}
    assert api.get("/api/cases", headers=h).status_code == 200
    assert api.get("/api/integrations/overview", headers=h).status_code == 403      # operator key, admin page
    r = api.post("/api/cases/s01-00-m/investigate", headers=h, json={"system": "B3", "use_llm": False})
    assert r.status_code == 200                                                       # no CSRF needed for API keys
    for _ in range(100):
        if got:
            break
        time.sleep(0.05)
    headers, body = got[0]
    assert headers["x-casegraph-event"] == "case.analyzed"
    assert integrations.sign(hook["secret"], headers["x-casegraph-timestamp"], body) == headers["x-casegraph-signature"]
    assert json.loads(body)["data"]["case_id"] == "s01-00-m"

    api.post(f"/api/integrations/keys/{key['key_id']}/revoke", headers=adm)
    assert api.get("/api/cases", headers=h).status_code == 401
    entries = api.get("/api/audit", headers=adm).json()["entries"]
    assert any(e["username"] == "api:core-banking" for e in entries)
    srv.shutdown()


def test_inbox_rejects_bad_signature(api):
    tok = api.post("/api/auth/login", json={"username": "admin", "password": "demo"}).json()["token"]
    hook = api.post("/api/integrations/webhooks", headers={"Authorization": f"Bearer {tok}"},
                    json={"url": "inbox", "events": ["ping"]}).json()
    ts = str(int(time.time()))
    body = b'{"event":"ping"}'
    good = {"X-CaseGraph-Timestamp": ts, "X-CaseGraph-Signature": integrations.sign(hook["secret"], ts, body), "X-CaseGraph-Event": "ping"}
    assert api.post(f"/api/hooks/inbox/{hook['hook_id']}", content=body, headers=good).status_code == 200
    bad = good | {"X-CaseGraph-Signature": "sha256=" + "0" * 64}
    assert api.post(f"/api/hooks/inbox/{hook['hook_id']}", content=body, headers=bad).status_code == 401
    old = good | {"X-CaseGraph-Timestamp": str(int(time.time()) - 3600)}
    assert api.post(f"/api/hooks/inbox/{hook['hook_id']}", content=body, headers=old).status_code == 401   # replay
