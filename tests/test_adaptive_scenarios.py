"""End-to-end scenario checks on temporary documents, never the active case database."""
import importlib.util
from pathlib import Path

import pytest

from casegraph import coordinator, store

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def report():
    spec = importlib.util.spec_from_file_location("adaptive_eval", ROOT / "scripts/eval_adaptive_scenarios.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    original = store.DB_PATH
    result = module.evaluate()
    assert store.DB_PATH == original
    return {r["scenario"]: r for r in result["scenarios"]}


def test_complete_case_has_no_requests_or_income_investigation(report):
    out = report["complete"]["before"]
    assert out["final"]["routing"] == "clear"
    assert not out["requests"] and out["income_investigation"] is None


def test_real_income_conflict_has_cited_investigation_before_finish(report):
    out = report["income_conflict"]["before"]
    tools = [s["tool"] for s in out["steps"]]
    assert tools.index("cross_check") < tools.index("investigate_income") < tools.index("finish")
    investigation = out["income_investigation"]
    assert investigation["sources"] and all(c["sources"] for c in investigation["sources"])
    assert investigation["requires_human_review"]
    assert out["final"]["routing"] == "human_review"


def test_document_delivery_resolves_missing_case_without_mutating_source(report):
    row = report["missing_document"]
    assert row["before"]["final"]["routing"] == "request_evidence"
    assert row["before"]["requests"]
    assert row["after"]["final"]["routing"] == "clear"
    assert not row["after"]["requests"]
    assert "assess_affordability" in row["measurement"]["avoided_tools"]
    for phase in ("before", "after"):
        tools = {s["tool"] for s in row[phase]["steps"]}
        assert {"check_authenticity", "cross_check", "check_requirements"} <= tools


def test_income_investigation_cannot_be_bypassed():
    from types import SimpleNamespace
    s = coordinator.State("guard", Path("/tmp"), __import__('datetime').date(2026, 10, 28))
    s.result = SimpleNamespace(findings=[SimpleNamespace(rule_id="R05", status=SimpleNamespace(value="contradicted"),
                                                       rule_result=SimpleNamespace(outcome="fail"))], actions=[])
    s.used = {"check_authenticity": 1, "cross_check": 1, "check_requirements": 1}
    assert "investigate_income" in coordinator.missing_before_finish(s)
    assert "finish" not in coordinator.allowed(s)


def test_incremental_resumption_matches_full_verification(report):
    row = report["missing_document"]
    comparison = row["resumption_comparison"]
    assert comparison["same_routing"] and comparison["same_finding_statuses"]
    assert comparison["incremental_parsed"] == 1
    assert comparison["reused_documents"] == comparison["full_parsed"] - 1
    assert all(s["status"] == "ok" for s in row["after"]["steps"])
