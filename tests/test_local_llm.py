"""The free local agent: the coordinator's tool-use loop on an open model through Ollama. The Ollama server is
replaced by a stub here, so the test checks the translation both ways and the recording, not the model."""
import json
from datetime import date
from pathlib import Path

import pytest

from casegraph import adjacent, coordinator
from casegraph.llm import LLMClient, LLMUnavailable

ROOT = Path(__file__).resolve().parents[1]
CASE = ROOT / "data/synthetic/forensics/f01-00-m"


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setattr(adjacent, "anaf_check", lambda cui, name, **k: {"status": "ANAF indisponibil", "error": "offline în test"})


def _stub(sent):
    """An Ollama that calls the first tool the last message says can run now."""
    def chat(self, body):
        sent.append(body)
        last = body["messages"][-1]["content"]
        name = last.rsplit("can run now: ", 1)[1].split(",")[0].rstrip(".")
        known = last.split("Established facts you may cite: ", 1)[1].split(".", 1)[0]
        facts = [] if known == "none yet" else [known.split(", ")[0]]
        return {"message": {"role": "assistant", "content": "",
                            "tool_calls": [{"function": {"name": name, "arguments": {"reason": f"aleg {name}", "facts": facts}}}]}}
    return chat


def _run(client):
    meta = json.loads((CASE / "case.json").read_text())
    return coordinator.coordinate(CASE.name, CASE / "docs", date.fromisoformat(meta["case_date"]), policy="llm", client=client, ai_reader=False)


def test_local_agent_runs_the_same_loop_and_records_it(tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(LLMClient, "_ollama", _stub(sent))
    out = _run(LLMClient(mode="local", replay_dir=tmp_path))
    assert all(s["decided_by"] == "llm" for s in out["steps"]) and out["final"]["routing"] == "human_review"
    msgs = sent[-1]["messages"]
    assert msgs[0]["role"] == "system" and any(m["role"] == "tool" and m["tool_name"] == "read_documents" for m in msgs)
    assert any(m["role"] == "assistant" and m["tool_calls"][0]["function"]["name"] == "read_documents" for m in msgs)
    assert sent[-1]["tools"][0]["function"]["parameters"]["required"] == ["reason", "facts"]
    # recorded: the same run again needs no model at all
    monkeypatch.setattr(LLMClient, "_ollama", lambda self, body: (_ for _ in ()).throw(AssertionError("called the model")))
    again = _run(LLMClient(mode="local", replay_dir=tmp_path))
    assert [s["tool"] for s in again["steps"]] == [s["tool"] for s in out["steps"]]


def test_ollama_down_hands_the_run_to_the_rules(tmp_path, monkeypatch):
    def down(self, body):
        raise LLMUnavailable("local model unavailable (URLError); is Ollama running?")
    monkeypatch.setattr(LLMClient, "_ollama", down)
    out = _run(LLMClient(mode="local", replay_dir=tmp_path))
    assert all(s["decided_by"] == "rules" and "Ollama" in s["note"] for s in out["steps"])
    assert out["final"]["routing"] == "human_review"


def test_local_mode_uses_the_local_model_name(monkeypatch):
    assert LLMClient(mode="local").model != LLMClient(mode="replay").model


def test_the_engine_comparison_is_served_without_traces(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from casegraph import store
    from casegraph.routes import cases
    report = {"cases": ["f01-00-m"], "engines": {"rules": {"kind": "rules", "per_case": [{"case": "f01-00-m", "route": "human_review", "steps": 7}]},
              "qwen3:14b": {"kind": "local", "route_agreement": 1.0, "per_case": [{"case": "f01-00-m", "route": "human_review", "trace": [{"tool": "x"}]}]}}}
    monkeypatch.setattr(cases, "_report", lambda name: report if name == "agent_eval.json" else None)
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "c.db")
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    from casegraph.api import app
    with TestClient(app) as api:
        body = api.get("/api/agents/eval").json()
    assert body["engines"]["qwen3:14b"]["route_agreement"] == 1.0
    assert "trace" not in body["engines"]["qwen3:14b"]["per_case"][0]
