"""The coordinator with Claude choosing the steps, replayed from the recorded run (reports/coordinator_ai.json):
the same steps as recorded, the same routing as the rules-only policy, and no paid call."""
import json
from datetime import date
from pathlib import Path

import pytest

from casegraph import adjacent, store
from casegraph.coordinator import coordinate
from casegraph.llm import LLMClient

ROOT = Path(__file__).resolve().parents[1]
REC = json.loads((ROOT / "reports" / "coordinator_ai.json").read_text())
DIRS = {"f01-00-m": "forensics", "r01-00-m": "checklist", "p01-00-m": "checklist", "s08-00-m": "dev", "c01-00-m": "checklist", "s01-00-m": "dev"}


@pytest.fixture(autouse=True)
def _offline(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "c.db")
    monkeypatch.setattr(adjacent, "anaf_check", lambda cui, name, **k: {"status": "ANAF indisponibil", "error": "fără rețea în înregistrare"})


CURRENT = REC.get("format") == "tool_use"          # recorded with the tool-use agent, not the earlier per-step chooser
pytestmark = pytest.mark.skipif(not CURRENT, reason="the Claude run was recorded with the earlier agent; re-record it with "
                                "scripts/record_coordinator_ai.py --mode live (paid, needs the user's go-ahead)")


@pytest.mark.parametrize("case_id", sorted(REC["cases"]))
def test_recorded_claude_run_replays_exactly(case_id):
    d = ROOT / "data" / "synthetic" / DIRS[case_id] / case_id
    day = date.fromisoformat(json.loads((d / "case.json").read_text())["case_date"])
    client = LLMClient(mode="replay")
    out = coordinate(case_id, d / "docs", day, case={"source": "synthetic", "docs_dir": str(d / "docs")},
                     policy="llm", client=client, ai_reader=False)
    rec = REC["cases"][case_id]
    assert [s["tool"] for s in out["steps"]] == [s["tool"] for s in rec["steps"]]
    assert sum(s["decided_by"] == "llm" for s in out["steps"]) == rec["decided_by_claude"] > 0
    assert out["final"]["routing"] == rec["rules_routing"]            # the route is computed by code, whoever picks the steps
    assert client.usage.calls == 0                                     # replayed, nothing paid


def test_claude_chose_differently_shaped_routes_per_case():
    tools = {cid: [s["tool"] for s in r["steps"]] for cid, r in REC["cases"].items()}
    assert "check_loans" in tools["r01-00-m"] and "check_loans" not in tools["p01-00-m"]
    assert "check_property" in tools["p01-00-m"] and "assess_affordability" not in tools["f01-00-m"]
    assert REC["usd_total"] < 1.0                                      # the cap approved for the run
    assert all(r["agent"]["fallback"] is None and r["agent"]["facts_verified"] > 0 for r in REC["cases"].values())
