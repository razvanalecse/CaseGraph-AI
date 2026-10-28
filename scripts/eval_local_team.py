"""Exercise the full local coordinator and its assistants on temporary synthetic cases."""
import json
import shutil
import sys
import tempfile
from pathlib import Path

from casegraph import adjacent, store
from casegraph.analysis import run_analysis
from casegraph.config import ROOT
from casegraph.llm import LLMClient


def main():
    rows = []
    with tempfile.TemporaryDirectory(prefix="casegraph-team-") as temp:
        store.DB_PATH = Path(temp) / "isolated.db"
        adjacent.anaf_check = lambda *a, **k: {"status": "ANAF indisponibil", "error": "offline evaluation"}
        adjacent.sanctions_index = lambda: []
        for case_id in (sys.argv[1:] or ["s01-00-m", "s03-00-m", "s08-00-m", "s13-00-m"]):
            source = ROOT / "data/synthetic/dev" / case_id
            docs = Path(temp) / case_id / "docs"
            shutil.copytree(source / "docs", docs)
            meta = json.loads((source / "case.json").read_text())
            client = LLMClient(mode="local", model="qwen2.5:7b", replay_dir=ROOT / "replay/local_team")
            result = run_analysis({"case_id": case_id, "case_date": meta["case_date"], "source": "synthetic", "docs_dir": str(docs)},
                                  engine="local", client=client)
            trace = result.report["orchestration"]
            rows.append({"case": case_id, "routing": result.routing, "usage": result.llm,
                         "assistant_activity": trace["assistant_activity"], "agent": trace["agent"], "steps": trace["steps"]})
            print(case_id, result.routing, trace["agent"], trace["assistant_activity"], flush=True)
    target = ROOT / "reports/local_team_eval.json"
    previous = json.loads(target.read_text()) if target.exists() else {}
    merged = {r["case"]: r for r in previous.get("cases", [])}
    merged.update({r["case"]: r for r in rows})
    target.write_text(json.dumps({"model": "qwen2.5:7b", "mode": "local",
        "scope": "Synthetic cases, offline registries, no paid calls; temporary files and isolated database.",
        "cases": list(merged.values())}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
