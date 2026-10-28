"""The unexpected-situations page: every scenario runs live and passes its own checks."""
import pytest
from fastapi.testclient import TestClient

from casegraph import resilience, store


@pytest.mark.parametrize("scenario_id", [s.id for s in resilience.SCENARIOS])
def test_scenario_passes_its_checks(scenario_id):
    r = resilience.run(scenario_id)
    assert r["ok"], [c for c in r["checks"] if not c["ok"]]
    assert r["observed"] and r["run"]["steps"]


def test_api_lists_and_runs_scenarios(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "r.db")
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    from casegraph.api import app
    with TestClient(app) as api:
        assert [s["id"] for s in api.get("/api/resilience").json()] == [s.id for s in resilience.SCENARIOS]
        assert api.post("/api/resilience/anaf_down").json()["ok"]
        assert api.post("/api/resilience/nope").status_code == 404
