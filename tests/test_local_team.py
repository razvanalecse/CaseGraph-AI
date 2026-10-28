"""Local orchestration wiring, assistant dispatch and provider isolation; no live calls."""
import json
from pathlib import Path

import pytest

from casegraph import adjacent
from casegraph.analysis import run_analysis
from casegraph.llm import LLMUnavailable, LLMUsage

ROOT = Path(__file__).resolve().parents[1]


class LocalClient:
    mode = "local"
    model = "test-local"

    def __init__(self, unavailable=False):
        self.usage = LLMUsage()
        self.unavailable = unavailable
        self.helpers = []

    def tool_turn(self, system, tools, messages, **kwargs):
        if self.unavailable:
            raise LLMUnavailable("Ollama offline")
        text = messages[-1]["content"]
        text = text if isinstance(text, str) else text[0]["content"]
        name = text.rsplit("can run now: ", 1)[-1].split(",")[0].rstrip(".")
        known = text.split("Established facts you may cite: ", 1)[-1].split(".", 1)[0]
        self.usage.calls += 1
        return {"content": [{"type": "tool_use", "id": f"turn-{self.usage.calls}", "name": name,
                             "input": {"reason": "Run the next available check using the observed state.",
                                       "facts": [] if known == "none yet" else [known.split(", ")[0]]}}]}

    def json_call(self, system, user, schema, agent="other", **kwargs):
        if self.unavailable:
            raise LLMUnavailable("Ollama offline")
        self.usage.calls += 1
        self.helpers.append(agent)
        return {"investigator": {"attributions": []}, "critic": {"objections": []},
                "reporter": {"summary_ro": "Verificări [payslip.net].", "summary_en": "Checks [payslip.net]."},
                "extraction": {"fields": [], "transactions": [], "doc_type": "unknown"}}[agent]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(adjacent, "anaf_check", lambda *a, **k: {"status": "ANAF indisponibil", "error": "offline"})
    monkeypatch.setattr(adjacent, "sanctions_index", lambda: [])


def case(name):
    folder = ROOT / "data/synthetic/dev" / name
    meta = json.loads((folder / "case.json").read_text())
    return {"case_id": name, "case_date": meta["case_date"], "source": "synthetic", "docs_dir": str(folder / "docs")}


def test_local_coordinator_delegates_report_and_persists_trace():
    client = LocalClient()
    result = run_analysis(case("s01-00-m"), engine="local", client=client)
    trace = result.report["orchestration"]
    assert "reporter" in client.helpers
    assert any(a["assistant"] == "reporter" and a["model_calls"] == 1 for a in trace["assistant_activity"])
    assert result.routing == "clear"
    assert not trace["agent"]["fallback"]
    assert result.llm["mode"] == "local"
    assert all(s["status"] == "ok" for s in trace["steps"])
    assert any(e["kind"] == "assistant_call" for e in result.events)


def test_explained_case_delegates_review_before_report():
    client = LocalClient()
    result = run_analysis(case("s03-00-m"), engine="local", client=client)
    assert "critic" in client.helpers
    assert client.helpers.index("critic") < client.helpers.index("reporter")
    assert all(s["status"] == "ok" for s in result.report["orchestration"]["steps"])


def test_unresolved_salary_delegates_attribution():
    client = LocalClient()
    result = run_analysis(case("s08-00-m"), engine="local", client=client)
    tools = [s["tool"] for s in result.report["orchestration"]["steps"]]
    assert "attribute_payers_ai" in tools
    assert tools.index("attribute_payers_ai") < tools.index("check_requirements")
    assert result.routing != "clear"


def test_local_failure_uses_rules_without_switching_provider():
    client = LocalClient(unavailable=True)
    result = run_analysis(case("s01-00-m"), engine="local", client=client)
    assert result.routing == "clear"
    assert result.report["orchestration"]["agent"]["fallback"]
    assert result.llm["mode"] == "local" and result.llm["live_calls"] == 0
    assert result.report["source"] == "template"


def test_local_engine_rejects_external_client():
    client = LocalClient()
    client.mode = "live"
    with pytest.raises(ValueError, match="no external fallback"):
        run_analysis(case("s01-00-m"), engine="local", client=client)


def test_local_reader_is_allowed_for_original_documents_but_external_reader_is_blocked():
    from datetime import date
    from casegraph.coordinator import State
    c = {"source": "upload", "anonymized": False, "data_status": "original", "docs_dir": str(ROOT / "data/uploads/test-original/docs")}
    state = State("original", ROOT, date(2026, 10, 28), case=c, client=LocalClient())
    assert state.ai_status()[0]
    state.client.mode = "live"
    from casegraph import privacy
    assert state.ai_status()[0] == privacy.llm_allowed(c)[0]


def test_helper_activity_is_emitted_as_actual_assistant_events():
    events = []
    run_analysis(case("s01-00-m"), engine="local", client=LocalClient(), emit=events.append)
    assert any(e["agent"] == "report" and e["kind"] == "assistant_call" and e["data"]["model_calls"] == 1 for e in events)


def test_local_api_uses_local_team_and_preserves_saved_trace(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from casegraph import analysis, store
    from casegraph.api import app
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "api.db")
    monkeypatch.setenv("CASEGRAPH_AUTH", "0")
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    monkeypatch.setattr(analysis, "LLMClient", lambda **kwargs: LocalClient())
    with TestClient(app) as api:
        response = api.post('/api/cases/s01-00-m/investigate', json={"engine": "local", "use_llm": False})
        assert response.status_code == 200, response.text
        result = response.json()["result"]
        assert result["llm"]["mode"] == "local"
        assert any(a["assistant"] == "reporter" for a in result["report"]["orchestration"]["assistant_activity"])
        agents = api.get('/api/agents').json()
        reporter = next(a for a in agents["agents"] if a["id"] == "report")
        assert reporter["execution"]["model_calls"] >= 1


def test_local_case_deadline_falls_back_without_model_calls(monkeypatch):
    monkeypatch.setenv("CASEGRAPH_LOCAL_CASE_TIMEOUT", "0")
    client = LocalClient()
    result = run_analysis(case("s01-00-m"), engine="local", client=client)
    assert result.report["orchestration"]["agent"]["fallback"]
    assert client.usage.calls == 0 and result.routing == "clear"


def test_new_date_fields_are_normalised_and_not_confused_with_start_dates():
    from casegraph.extract.llm_extractor import _ground
    from casegraph.extract.pdf_parser import Line
    line = Line(page=1, bbox=(0, 0, 100, 20), text="Data încetării: 03/07/2022", cells=[])
    assert _ground("employment_end", "03/07/2022", line) == "2022-07-03"
    line.text = "Data începerii: 03/07/2022"
    assert _ground("employment_end", "03/07/2022", line) is None
