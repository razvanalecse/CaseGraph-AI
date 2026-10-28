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


def _established(messages) -> list[str]:
    """What a model does with the brief: cite the first fact the code lists as established (none before step 1)."""
    last = messages[-1]["content"]
    text = last if isinstance(last, str) else str(last[0].get("content", ""))
    m = text.split("Established facts you may cite: ", 1)
    first = m[1].split(".", 1)[0].split(", ")[0] if len(m) > 1 else "none yet"
    return [] if first == "none yet" else [first]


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
        return {"content": [{"type": "tool_use", "id": f"t{self.calls}", "name": call["tool"], "input": {"facts": _established(messages), "reason": call["reason"]}}],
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
                return {"content": [{"type": "tool_use", "id": "bad", "name": "check_property", "input": {"facts": _established(messages), "reason": "vreau imobilul"}}],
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
        return {"content": [{"type": "tool_use", "id": f"h{self.calls}", "name": call["tool"], "input": {"facts": _established(messages), "reason": call["reason"]}}],
                "stop_reason": "tool_use"}


def test_an_agent_cannot_finish_before_the_required_checks():
    out = _run("forged", policy="llm", client=_Hasty(None))
    tools = _tools(out)
    for must in ("check_authenticity", "cross_check", "check_requirements"):
        assert tools.index(must) < tools.index("finish")
    refused = [r for st in out["steps"] for r in st.get("rejected", []) if r["tool"] == "finish"]
    assert refused and refused[0]["why"].startswith("mai întâi:")
    assert out["final"]["routing"] == "human_review" and out["agent"]["rejected_calls"] == len(refused)


def test_a_false_claim_is_blocked_before_execution_and_stubborn_model_falls_back():
    out = _run("forged", policy="llm", client=_Hasty(None))
    last = out["steps"][-1]
    rejected = [r for step in out["steps"] for r in step.get("rejected", []) if r.get("why") == "unsupported_reason"]
    assert rejected and any("pare editat" in f for r in rejected for f in r["audit"])
    assert last["tool"] == "finish" and last["decided_by"] == "rules"
    assert out["agent"]["fallback"] and out["agent"]["blocked_claims"] >= 1
    assert out["agent"]["accepted_unsupported_claims"] == 0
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


class _Correcting(_FakeAI):
    def __init__(self):
        super().__init__("first_allowed")
        self.sent_bad_reason = False
        self.corrected = False

    def tool_turn(self, system, tools, messages, **kw):
        last = messages[-1]["content"]
        text = last if isinstance(last, str) else last[0]["content"]
        if "evidence audit rejected" in text:
            self.corrected = True
        if "finish" in text.rsplit("can run now: ", 1)[-1] and not self.sent_bad_reason:
            self.sent_bad_reason = True
            self.calls += 1
            return {"content": [{"type": "tool_use", "id": "false-reason", "name": "finish",
                                 "input": {"facts": _established(messages), "reason": "All documents are authentic; no issues."}}]}
        return super().tool_turn(system, tools, messages, **kw)


def test_agent_corrects_false_reason_in_same_conversation_without_fallback():
    ai = _Correcting()
    out = _run("forged", policy="llm", client=ai)
    assert ai.corrected
    assert not out["agent"]["fallback"]
    assert out["agent"]["blocked_claims"] >= 1
    assert out["agent"]["accepted_unsupported_claims"] == 0
    assert out["final"]["routing"] == "human_review"
    assert all(s["decided_by"] == "llm" for s in out["steps"])
    assert _tools(out).count("finish") == 1
    error = next(b for m in ai.seen if isinstance(m["content"], list) for b in m["content"]
                 if b.get("tool_use_id") == "false-reason")
    assert error["is_error"] and "Tool not executed" in error["content"]


def test_empty_reason_cannot_execute_a_tool_and_retries_are_bounded():
    out = _run("clean", policy="llm", client=_FakeAI({"tool": "read_documents", "reason": ""}))
    assert out["agent"]["turns"] == coordinator.ToolUseAgent.TRIES
    assert out["agent"]["fallback"]
    assert out["agent"]["rejected_calls"] == coordinator.ToolUseAgent.TRIES
    assert out["steps"][0]["tool"] == "read_documents"
    assert out["steps"][0]["decided_by"] == "rules"
    assert _tools(out).count("read_documents") == 1
    assert out["final"]["routing"] == "clear"


@pytest.mark.parametrize("reason", [
    "Trebuie să verificăm angajatorul pentru a ne asigura că nu există probleme legale.",
    "Verific lista pentru a ne asigura că toate documentele necesare sunt prezente.",
    "Check the documents to ensure no issues remain.",
    "Run checks to verify whether all required documents are present.",
])
def test_audit_does_not_treat_purpose_clauses_as_factual_claims(reason):
    from types import SimpleNamespace
    s = coordinator.State("purpose", ROOT, date(2026, 10, 28))
    s.forensic_high = ["edited.pdf"]
    s.result = SimpleNamespace(findings=[SimpleNamespace(status=SimpleNamespace(value="contradicted"))])
    assert coordinator.audit_reason(s, "check_requirements", reason) == []


def test_audit_keeps_false_assertions_before_a_purpose_clause():
    s = coordinator.State("purpose", ROOT, date(2026, 10, 28))
    s.forensic_high = ["edited.pdf"]
    assert coordinator.audit_reason(s, "finish", "Documentele sunt autentice; verific din nou pentru a confirma.")


def test_coordinator_job_streams_each_step_then_the_result(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from casegraph import store
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "c.db")
    monkeypatch.setenv("CASEGRAPH_LLM_MODE", "off")
    from casegraph.api import app
    with TestClient(app) as api:
        job = api.post("/api/cases/s01-00-m/coordinate/jobs", json={"policy": "rules"}).json()
        body = api.get(f"/api/coordinate/jobs/{job['job_id']}/stream").text
        assert api.post("/api/cases/s01-00-m/coordinate/jobs", json={"policy": "approve"}).status_code == 400
        assert api.get("/api/coordinate/jobs/nope/stream").status_code == 404
    events = [b.split("\n") for b in body.strip().split("\n\n") if b.startswith("event:")]
    kinds = [e[0].removeprefix("event: ") for e in events]
    assert kinds[0] == "step" and kinds[-1] == "done" and kinds.count("step") >= 7
    steps = [json.loads(e[1].removeprefix("data: ")) for e in events if e[0] == "event: step"]
    done = json.loads(events[-1][1].removeprefix("data: "))
    assert [s["tool"] for s in steps] == [s["tool"] for s in done["steps"]] and done["final"]["routing"] == "clear"


class _Asserting(_FakeAI):
    """Takes the first tool offered and rests every step on the given facts."""
    def __init__(self, facts):
        super().__init__("first_allowed")
        self.facts = facts

    def tool_turn(self, system, tools, messages, **kw):
        out = super().tool_turn(system, tools, messages, **kw)
        started = any(isinstance(m["content"], list) and m["content"][0].get("type") == "tool_result" for m in messages)
        out["content"][0]["input"]["facts"] = list(self.facts) if started else []    # nothing is established before step 1
        return out


def test_the_tool_schema_offers_only_the_closed_list_of_facts():
    schema = coordinator._tool_defs()[0]["input_schema"]
    assert schema["required"] == ["reason", "facts"] and schema["properties"]["facts"]["items"]["enum"] == list(coordinator.FACTS)


def test_a_true_fact_is_recorded_on_the_step():
    out = _run("forged", policy="llm", client=_Asserting(["documents_read"]))
    later = [st for st in out["steps"] if st["n"] > 1 and st["decided_by"] == "llm"]
    assert later and all(st["facts"] == [{"fact": "documents_read", "text": "documentele au fost citite"}] for st in later)
    assert out["agent"]["facts_verified"] == len(later) and out["final"]["routing"] == "human_review"


def test_a_false_or_unchecked_fact_blocks_the_step():
    s = coordinator.State("x", ROOT, date(2026, 10, 1))
    ok, flags = coordinator.check_facts(s, ["no_document_looks_edited", "invented_fact"])
    assert ok == [] and "nu a fost încă verificat" in flags[0] and "invented_fact" in flags[1]
    s.forensic_level, s.forensic_high = "high", ["03.pdf"]
    assert "dovezile arată contrariul" in coordinator.check_facts(s, ["no_document_looks_edited"])[1][0]
    out = _run("forged", policy="llm", client=_Asserting(["no_document_looks_edited"]))
    refused = [r for st in out["steps"] for r in st.get("rejected", [])]
    assert refused and out["agent"]["facts_refused"] >= 1                   # the claim that nothing is edited never passes
    assert out["final"]["routing"] == "human_review"
