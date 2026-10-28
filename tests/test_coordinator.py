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

    def tool_turn(self, system, tools, messages, **kw):
        self.calls += 1
        self.seen = messages
        if isinstance(self.answer, Exception):
            raise self.answer
        if self.answer == "first_allowed":                       # the tools the last message says can run now
            last = messages[-1]["content"]
            text = last if isinstance(last, str) else last[0]["content"]
            name = text.rsplit("can run now: ", 1)[1].split(",")[0].rstrip(".")
            call = {"tool": name, "reason": "aleg prima unealtă permisă"}
        else:
            call = self.answer
        return {"content": [{"type": "tool_use", "id": f"t{self.calls}", "name": call["tool"], "input": {"reason": call["reason"]}}],
                "stop_reason": "tool_use"}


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
    assert all(s["decided_by"] == "llm" for s in out["steps"])
    assert out["final"]["routing"] == "clear"                # the route is computed by code, not chosen by the AI
    assert len(out["steps"]) <= coordinator.MAX_STEPS + 1


def test_the_agent_sees_every_tool_result_in_one_conversation():
    ai = _FakeAI("first_allowed")
    out = _run("clean", policy="llm", client=ai)
    results = [b for m in ai.seen if isinstance(m["content"], list) for b in m["content"] if b.get("type") == "tool_result"]
    assert len(results) == len(out["steps"]) - 1             # every step but finish came back to Claude as a tool result
    assert out["steps"][0]["observation"].split(" (")[0][:40] in results[0]["content"]
    assert out["agent"]["turns"] == len(out["steps"]) and out["agent"]["fallback"] is None


def test_a_tool_that_cannot_run_goes_back_to_claude_as_an_error():
    class _Stubborn(_FakeAI):
        def tool_turn(self, system, tools, messages, **kw):
            if self.calls == 1:                                  # second answer: a tool whose precondition fails
                self.calls += 1
                return {"content": [{"type": "tool_use", "id": "bad", "name": "check_property", "input": {"reason": "vreau imobilul"}}],
                        "stop_reason": "tool_use"}
            return super().tool_turn(system, tools, messages, **kw)
    ai = _Stubborn("first_allowed")
    out = _run("clean", policy="llm", client=ai)
    err = next(b for m in ai.seen if isinstance(m["content"], list) for b in m["content"] if b.get("tool_use_id") == "bad")
    assert err["is_error"] and "check_property cannot run now" in err["content"]
    assert "check_property" not in _tools(out) and all(s["decided_by"] == "llm" for s in out["steps"])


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


class _Hasty(_FakeAI):
    """Wants to finish as soon as the documents are read, and claims they are authentic."""
    def tool_turn(self, system, tools, messages, **kw):
        last = messages[-1]["content"]
        text = last if isinstance(last, str) else last[0]["content"]
        ok = text.rsplit("can run now: ", 1)[1].rstrip(".").split(", ")
        self.calls += 1
        if "read_documents" in ok:
            call = {"tool": "read_documents", "reason": "citesc"}
        elif "finish" in ok:
            call = {"tool": "finish", "reason": "Toate documentele sunt autentice, închid."}
        elif self.calls % 2:                                     # every other turn it tries to close early
            call = {"tool": "finish", "reason": "închid"}
        else:
            call = {"tool": ok[0], "reason": "continui"}
        return {"content": [{"type": "tool_use", "id": f"h{self.calls}", "name": call["tool"], "input": {"reason": call["reason"]}}],
                "stop_reason": "tool_use"}


def test_an_agent_cannot_finish_before_the_required_checks():
    out = _run("forged", policy="llm", client=_Hasty(None))
    tools = _tools(out)
    for must in ("check_authenticity", "cross_check", "check_requirements"):
        assert tools.index(must) < tools.index("finish")
    refused = [r for st in out["steps"] for r in st.get("rejected", []) if r["tool"] == "finish"]
    assert refused and refused[0]["why"].startswith("mai întâi:")
    assert out["final"]["routing"] == "human_review" and out["agent"]["rejected_calls"] == len(refused)


def test_a_false_claim_in_the_reason_is_flagged_not_believed():
    out = _run("forged", policy="llm", client=_Hasty(None))
    last = out["steps"][-1]
    assert last["tool"] == "finish" and any("pare editat" in f for f in last["audit"])
    assert out["agent"]["unsupported_claims"] >= 1 and out["final"]["routing"] == "human_review"


def test_audit_accepts_a_true_reason():
    s = coordinator.State("x", ROOT, date(2026, 10, 1))
    assert coordinator.audit_reason(s, "read_documents", "Încep prin a citi documentele.") == []


@pytest.mark.parametrize("reason", [
    "După verificarea autenticității, rulez verificările încrucișate.",          # names the check, claims nothing
    "Toate verificările obligatorii (autenticitate, verificări încrucișate) au fost făcute.",
    "Cer documentele lipsă pentru a completa dosarul înainte de aprobare.",      # approval is the analyst's later step
])
def test_audit_does_not_flag_reasons_that_only_name_a_topic(reason):
    s = coordinator.State("x", ROOT, date(2026, 10, 1))
    s.forensic_high, s.forensic_level = ["03.pdf"], "high"
    assert coordinator.audit_reason(s, "cross_check", reason) == []


def test_audit_flags_the_claims_themselves():
    s = coordinator.State("x", ROOT, date(2026, 10, 1))
    s.forensic_high, s.forensic_level = ["03.pdf"], "high"
    assert coordinator.audit_reason(s, "finish", "Documentele sunt autentice, închid.")
    assert coordinator.audit_reason(s, "finish", "Recomand aprobarea creditului.")
