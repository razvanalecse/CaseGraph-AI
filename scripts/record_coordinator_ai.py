"""The coordinator with Claude choosing the steps, on the demo cases; the answers are recorded under replay/.

    PYTHONPATH=src .venv/bin/python scripts/record_coordinator_ai.py --mode live   f01-00-m r01-00-m ...   # costs a few cents
    PYTHONPATH=src .venv/bin/python scripts/record_coordinator_ai.py --mode replay  # free, from the recording

The AI only chooses the steps here (the document reader stays with the parser), the final routing is computed by
code as always, and every step falls back to the rules if Claude is unavailable or over budget. The run is written
to reports/coordinator_ai.json with, per case, the steps, who decided each one, the routing next to the rules-only
routing, and the cost.
"""
from __future__ import annotations

import argparse
import json
import tempfile
from datetime import date
from pathlib import Path

from casegraph import adjacent, store

ROOT = Path(__file__).resolve().parents[1]
CASES = {"f01-00-m": "data/synthetic/forensics/f01-00-m", "r01-00-m": "data/synthetic/checklist/r01-00-m",
         "p01-00-m": "data/synthetic/checklist/p01-00-m", "s08-00-m": "data/synthetic/dev/s08-00-m",
         "c01-00-m": "data/synthetic/checklist/c01-00-m", "s01-00-m": "data/synthetic/dev/s01-00-m"}
OUT = ROOT / "reports" / "coordinator_ai.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["live", "replay"], default="replay")
    ap.add_argument("--refresh", action="store_true", help="replay only: rewrite the recorded reasons from the replayed answers")
    ap.add_argument("cases", nargs="*")
    a = ap.parse_args()
    store.DB_PATH = Path(tempfile.mkdtemp()) / "c.db"
    adjacent.anaf_check = lambda cui, name, **k: {"status": "ANAF indisponibil", "error": "fără rețea în înregistrare"}  # same input live and replayed
    from casegraph.coordinator import coordinate
    from casegraph.llm import LLMClient, spent_usd
    old = json.loads(OUT.read_text()) if OUT.exists() else {"cases": {}}
    ids = a.cases or list(old["cases"]) or list(CASES)
    for cid in ids:
        d = ROOT / CASES[cid]
        meta = json.loads((d / "case.json").read_text())
        day = date.fromisoformat(meta["case_date"])
        case = {"source": "synthetic", "docs_dir": str(d / "docs")}
        before, client = spent_usd(), LLMClient(mode=a.mode)
        out = coordinate(cid, d / "docs", day, case=case, policy="llm", client=client, ai_reader=False)
        rules = coordinate(cid, d / "docs", day, case=case)
        row = {"routing": out["final"]["routing"], "rules_routing": rules["final"]["routing"],
               "steps": [{k: s.get(k) for k in ("n", "tool", "decided_by", "reason", "note", "facts", "rejected") if s.get(k) is not None}
                         for s in out["steps"]],
               "agent": {k: out["agent"].get(k) for k in ("turns", "facts_verified", "facts_refused", "rejected_calls", "fallback")},
               "rules_steps": [s["tool"] for s in rules["steps"]],
               "decided_by_claude": sum(s["decided_by"] == "llm" for s in out["steps"]), "calls": client.usage.calls,
               "replayed": client.usage.replayed}
        if a.mode == "live":
            row["usd"] = round(spent_usd() - before, 4)
            old["cases"][cid] = row
        else:
            rec = old["cases"].get(cid, {})
            row["matches_recording"] = [s["tool"] for s in row["steps"]] == [s["tool"] for s in rec.get("steps", [])]
            if row["matches_recording"] and a.refresh:          # same recorded answers, read again (e.g. reasons no longer cut)
                for mine, theirs in zip(rec["steps"], row["steps"]):
                    if mine["decided_by"] == "llm":
                        mine["reason"] = theirs["reason"]
        print(f"{cid}: {row['decided_by_claude']}/{len(row['steps'])} steps chosen by Claude, routing {row['routing']} "
              f"(rules: {row['rules_routing']}), calls {row['calls']} live / {row['replayed']} replayed"
              + (f", ${row['usd']}" if 'usd' in row else f", same steps as recorded: {row['matches_recording']}"))
    if a.mode == "replay" and a.refresh:
        OUT.write_text(json.dumps(old, ensure_ascii=False, indent=1))
    if a.mode == "live":
        old["model"] = LLMClient().model
        old["format"] = "tool_use"                     # one conversation per case, native tool use (coordinator.ToolUseAgent)
        old["usd_total"] = round(sum(c.get("usd", 0) for c in old["cases"].values()), 4)
        OUT.write_text(json.dumps(old, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
