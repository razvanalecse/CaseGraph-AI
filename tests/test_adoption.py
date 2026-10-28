"""The adoption page: security requirements are checked live; what the bank still has to do is never shown as done."""
from fastapi.testclient import TestClient

from casegraph import adoption, store


def test_open_items_carry_what_to_do(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "a.db")
    monkeypatch.setenv("CASEGRAPH_DEMO_USERS", "1")
    rows = {r["requirement"]: r for r in adoption.security_checks()}
    assert not rows["Conturi demo dezactivate"]["ok"] and rows["Conturi demo dezactivate"]["todo"]
    assert not rows["Stocare criptată pentru data/"]["ok"]                     # infrastructure, not ours to tick
    assert all(r["todo"] for r in rows.values() if not r["ok"])


def test_api_returns_the_four_parts(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "a.db")
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    from casegraph.api import app
    with TestClient(app) as api:
        api.post("/api/cases/s01-00-m/investigate", json={"use_llm": False})
        x = api.get("/api/adoption").json()
        assert [s["step"] for s in x["integration"]] == [1, 2, 3] and len(x["pilot"]) == 4
        assert x["cost"]["engine"]["analyses"] >= 1 and x["cost"]["engine"]["median_ms"] > 0
