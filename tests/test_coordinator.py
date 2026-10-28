"""The coordinator agent: it picks a different route through the tools for each kind of case, explains every
step and every skipped tool, and a failing tool or AI never stops the run."""
import json
from datetime import date
from pathlib import Path

import pytest

from casegraph import adjacent, coordinator
from casegraph.llm import LLMUnavailable

ROOT = Path(__file__).resolve().parents[1]
CASES = {"clean": ROOT / "data/synthetic/dev/s01-00-m", "missing_tx": ROOT / "data/synthetic/dev/s08-00-m",
         "forged": ROOT / "data/synthetic/forensics/f01-00-m"}


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setattr(adjacent, "anaf_check", lambda cui, name: {"status": "ANAF indisponibil", "error": "offline în test"})
    monkeypatch.setattr(adjacent, "sanctions_index", lambda: [{"name": "x"}])
    monkeypatch.setattr(adjacent, "screen", lambda names, threshold=0.86: {"hits": []})


def _run(kind, **kw):
    d = CASES[kind]
    meta = json.loads((d / "case.json").read_text())
    return coordinator.coordinate(d.name, d / "docs", date.fromisoformat(meta["case_date"]), **kw)


def _tools(out):
    return [s["tool"] for s in out["steps"]]


def _skipped(out):
    return {x["tool"]: x["why"] for x in out["skipped"]}


def test_clean_case_runs_the_full_route_and_clears():
    out = _run("clean")
    assert _tools(out) == ["read_documents", "check_authenticity", "cross_check", "check_requirements", "check_employer",
                           "screen_sanctions", "assess_affordability", "finish"]
    assert out["final"]["routing"] == "clear"
    assert all(s["reason"] and s["observation"] and s["status"] == "ok" for s in out["steps"])
    assert "request_documents" in _skipped(out)


def test_missing_transactions_adds_a_request_to_the_client():
    out = _run("missing_tx")
    assert _tools(out)[-2:] == ["request_documents", "finish"]
    assert out["final"]["routing"] == "request_evidence"
    assert out["requests"] and not any(s.get("note") for s in out["steps"])


def test_forged_document_skips_affordability_and_goes_to_a_human():
    out = _run("forged")
    assert "assess_affordability" not in _tools(out)
    assert "editat" in _skipped(out)["assess_affordability"]
    assert out["final"]["routing"] == "human_review"
    assert out["final"]["reasons"][0].startswith("document care pare editat")


def test_anaf_down_is_recorded_and_the_run_goes_on():
    out = _run("clean")
    step = next(s for s in out["steps"] if s["tool"] == "check_employer")
    assert "ANAF nu răspunde" in step["observation"] and out["final"] is not None


def test_a_failing_tool_is_reported_not_fatal(monkeypatch):
    def boom(cui, name):
        raise ConnectionError("rețea căzută")
    monkeypatch.setattr(adjacent, "anaf_check", boom)
    out = _run("clean")
    step = next(s for s in out["steps"] if s["tool"] == "check_employer")
    assert step["status"] == "error" and "ConnectionError" in step["observation"]
    assert out["final"]["routing"] == "clear"


class _FakeAI:
    mode = "live"

    def __init__(self, answer):
        self.answer, self.calls = answer, 0

    def json_call(self, system, user, schema, **kw):
        self.calls += 1
        if isinstance(self.answer, Exception):
            raise self.answer
        if self.answer == "first_allowed":
            return {"tool": schema["properties"]["tool"]["enum"][0], "reason": "aleg prima unealtă permisă"}
        return self.answer


@pytest.mark.parametrize("answer", [LLMUnavailable("network error"), ValueError("bad json"),
                                    {"tool": "approve_credit", "reason": "aprob"}])
def test_llm_policy_falls_back_to_rules_and_routing_is_unchanged(answer):
    ai = _FakeAI(answer)
    out = _run("forged", policy="llm", client=ai)
    assert ai.calls > 0
    assert all(s["decided_by"] == "rules" and "politica deterministă" in s["note"] for s in out["steps"])
    assert out["final"]["routing"] == _run("forged")["final"]["routing"]


def test_api_returns_steps_and_skipped_tools(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from casegraph import store
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "c.db")
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    from casegraph.api import app
    with TestClient(app) as api:
        r = api.post("/api/cases/s01-00-m/coordinate", json={})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["final"]["routing"] == "clear" and body["steps"][0]["tool"] == "read_documents"
        assert {"tool", "label", "why"} <= set(body["skipped"][0]) and "_result" not in body
        assert api.post("/api/cases/s01-00-m/coordinate", json={"policy": "approve"}).status_code == 400


def test_llm_policy_can_only_choose_allowed_tools():
    ai = _FakeAI("first_allowed")
    out = _run("clean", policy="llm", client=ai)
    assert out["steps"][0]["tool"] == "read_documents" and out["steps"][0]["decided_by"] == "llm"
    assert out["final"]["routing"] == "clear"                # the route is computed by code, not chosen by the AI
    assert len(out["steps"]) <= coordinator.MAX_STEPS + 1


SYN = ROOT / "data/synthetic/checklist"


def _coborrower_name() -> str:
    """The co-borrower of c01-00-m, as printed on their identity record (the generator picks them)."""
    from casegraph.extract.pdf_parser import extract_document
    e = extract_document("c", ROOT / "data/synthetic/checklist/c01-00-m/docs/06_id_record_codebitor.pdf")
    return next(c.value for c in e.claims if c.key == "person_name").title()


def _run_dir(d, **kw):
    meta = json.loads((d / "case.json").read_text())
    return coordinator.coordinate(d.name, d / "docs", date.fromisoformat(meta["case_date"]), **kw)


def test_refinancing_case_checks_the_loans_and_asks_per_loan():
    out = _run_dir(SYN / "r01-00-m")
    assert "check_loans" in _tools(out) and "check_property" in _skipped(out)
    assert out["final"]["routing"] == "request_evidence" and len(out["loans"]) == 3
    assert "contract CC-778201" in out["requests"][0]["message"] and out["requests"][0]["kind"] == "checklist"


def test_mortgage_case_compares_the_property_and_goes_to_a_human():
    out = _run_dir(SYN / "p01-00-m")
    assert "check_property" in _tools(out) and "check_loans" in _skipped(out)
    assert out["final"]["routing"] == "human_review" and "imobilului" in out["final"]["reasons"][-1]


def test_coborrower_case_asks_only_the_coborrower():
    out = _run_dir(SYN / "c01-00-m")
    step = next(s for s in out["steps"] if s["tool"] == "check_requirements")
    co = _coborrower_name()
    assert f"codebitor {co}" in step["observation"] and "ținute separat" in step["observation"]
    msg = out["requests"][0]["message"]
    assert f"Codebitor {co}" in msg and "Titular" not in msg


def test_cross_check_request_covered_by_the_checklist_is_not_repeated():
    out = _run("missing_tx")
    assert [r["kind"] for r in out["requests"]] == ["checklist"]
