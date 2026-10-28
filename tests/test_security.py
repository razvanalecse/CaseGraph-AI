"""Authentication, roles, tamper-evident audit trail, settings, SLA queue."""
import importlib

import pytest
from fastapi.testclient import TestClient

from casegraph import security, store


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "s.db")
    security.init()
    return tmp_path


def test_login_and_wrong_password(db):
    security.create_user("ana", "secret1", "operator")
    assert security.login("ana", "secret1")["role"] == "operator"
    assert security.login("ana", "wrong") is None
    with store.connect() as con:
        row = con.execute("SELECT pw_hash FROM users WHERE username='ana'").fetchone()
    assert "secret1" not in row[0]                       # only the PBKDF2 hash is stored


def test_roles_are_cumulative(db):
    op, sup = {"role": "operator"}, {"role": "supervisor"}
    assert security.allowed(sup, "operator") and not security.allowed(op, "supervisor")
    assert not security.allowed(None, "operator")


def test_audit_chain_detects_tampering(db):
    for i in range(5):
        security.audit("ana", "POST reviews", f"c{i}", {"n": i})
    assert security.verify_chain() == {"ok": True, "entries": 5, "head": security.verify_chain()["head"]}
    with store.connect() as con:                         # someone edits history directly in the database
        con.execute("UPDATE audit SET detail='{\"n\": 99}' WHERE seq=3")
    v = security.verify_chain()
    assert v["ok"] is False and v["broken_at"] == 3


def test_settings_are_validated_and_applied(db):
    from casegraph.config import load_config
    with pytest.raises(ValueError):
        security.set_setting("tolerances.certificate_max_age_days", 9999, "admin")
    with pytest.raises(ValueError):
        security.set_setting("not.a.setting", 1, "admin")
    security.set_setting("tolerances.certificate_max_age_days", 45, "admin")
    assert load_config()["tolerances"]["certificate_max_age_days"] == 45
    security.set_setting("tolerances.certificate_max_age_days", 30, "admin")


def test_sla_queue(db):
    with store.connect() as con:
        con.execute("INSERT INTO cases VALUES ('c1','synthetic','dev','s02','x','2026-10-01','d',NULL,'now')")
    security.assign_on_result("c1", "human_review")
    q = security.queue()
    assert q[0]["case_id"] == "c1" and q[0]["priority"] == "ridicată"
    security.assign("c1", "ana")
    assert security.queue()[0]["assignee"] == "ana"
    security.assign_on_result("c1", "clear")
    assert security.queue() == []


def test_http_auth_enforced(db, monkeypatch):
    monkeypatch.setenv("CASEGRAPH_AUTH", "1")
    monkeypatch.setenv("CASEGRAPH_DEMO_USERS", "1")
    import casegraph.api as api
    api = importlib.reload(api)
    try:
        with TestClient(api.app) as c:
            assert c.get("/api/cases").status_code == 401
            r = c.post("/api/auth/login", json={"username": "operator", "password": "demo"})
            assert r.status_code == 200
            h = {"Authorization": f"Bearer {r.json()['token']}"}
            assert c.get("/api/cases", headers=h).status_code == 200
            assert c.get("/api/audit", headers=h).status_code == 403          # operators cannot read the audit trail
            assert c.put("/api/settings", headers=h, json={"key": "tolerances.gross_to_net_ron", "value": 3}).status_code == 403
            a = c.post("/api/auth/login", json={"username": "admin", "password": "demo"}).json()["token"]
            ah = {"Authorization": f"Bearer {a}"}
            assert c.put("/api/settings", headers=ah, json={"key": "tolerances.gross_to_net_ron", "value": 2}).status_code == 200
            log = c.get("/api/audit", headers=ah).json()
            assert log["chain"]["ok"] and any(e["action"] == "PUT settings" for e in log["entries"])
    finally:
        monkeypatch.setenv("CASEGRAPH_AUTH", "0")
        importlib.reload(api)


def test_tokens_hashed_and_lockout(tmp_path, monkeypatch):
    from casegraph import security, store
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "t.db")
    security.create_user("ana", "parola1", "operator")
    s = security.login("ana", "parola1")
    with store.connect() as con:
        stored = [r[0] for r in con.execute("SELECT token FROM sessions")]
    assert s["token"] not in stored                       # only the hash is kept
    assert security.user_for_token(s["token"])["username"] == "ana"
    for _ in range(security.MAX_FAILED):
        assert security.login("ana", "gresit") is None
        security.audit("ana", "login_failed")
    assert security.locked_out("ana")
    assert not security.locked_out("altcineva")


def test_totp_two_factor(tmp_path, monkeypatch):
    import time
    from casegraph import security, store
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "t.db")
    security.create_user("sef", "parola1", "admin")
    sec = security.setup_2fa("sef")["secret"]
    now = int(time.time()) // 30
    assert not security.enable_2fa("sef", "000000")
    assert security.enable_2fa("sef", security._totp(sec, now))
    assert security.login("sef", "parola1") == {"need_2fa": True}
    assert security.login("sef", "parola1", security._totp(sec, now)) is None            # a code works only once
    assert security.login("sef", "parola1", security._totp(sec, now + 1))["role"] == "admin"
    assert security.login("sef", "gresit", security._totp(sec, now + 1)) is None
    # RFC 6238 test vector (SHA-1, T=59 s): 94287082 -> last 6 digits
    import base64
    assert security._totp(base64.b32encode(b"12345678901234567890").decode(), 1) == "287082"
