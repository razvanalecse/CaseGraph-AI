"""Compare the coordinator's engines on the same cases: the rules, and the tool-use agent on each local model.

    PYTHONPATH=src .venv/bin/python scripts/eval_agents.py                      # all engines, recorded answers reused
    PYTHONPATH=src .venv/bin/python scripts/eval_agents.py qwen3:14b            # one model

The local models run through Ollama (free, on this machine). Every answer is recorded under replay/agent_eval/, so a
second run of the same code gives the same result in seconds, without the models. The reference route is the
rules policy's, which runs every check; the measured question is what each agent does with the freedom it has.

Per engine: route agreement with the reference, unsafe misses (agent says "clear" where the reference does not),
steps, calls the code refused (and the agent then corrected), claims in the reasons that the evidence contradicts,
whether authenticity was checked before the numbers were used, fallbacks to the rules, and time per case.
Written to reports/agent_eval.json.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

from casegraph import adjacent, store

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get("AGENT_EVAL_OUT", ROOT / "reports" / "agent_eval.json"))   # a second run in parallel writes elsewhere
REPLAY = ROOT / "replay" / "agent_eval"
MODELS = ["qwen2.5:7b", "qwen3:14b", "qwen3:32b"]
# engine key -> (model, options). "shuffled" lists the tools in a random order per case (does the agent decide, or take
# the first tool offered?); "team" also lets the coordinator delegate to the AI assistants (reader, investigator,
# critic, reporter), all on the same local model.
ENGINES = {m: (m, {}) for m in MODELS} | {
    "qwen3:14b shuffled": ("qwen3:14b", {"shuffle_tools": True}),
    "qwen3:14b team": ("qwen3:14b", {"specialists": True, "ai_reader": True}),
}
DEMO = ["forensics/f01-00-m", "checklist/r01-00-m", "checklist/p01-00-m", "checklist/c01-00-m", "dev/s08-00-m"]


def cases() -> list[Path]:
    dev = sorted((ROOT / "data/synthetic/dev").iterdir())[::4]            # every fourth case: all families, both templates
    picked = [ROOT / "data/synthetic" / d for d in DEMO] + [d for d in dev if d.name != "s08-00-m"]
    return [d for d in picked if (d / "case.json").exists()]


def run(d: Path, policy: str, client=None, **opts) -> tuple[dict, float]:
    from casegraph.coordinator import coordinate
    meta = json.loads((d / "case.json").read_text())
    t = time.perf_counter()
    out = coordinate(d.name, d / "docs", date.fromisoformat(meta["case_date"]), case={"source": "synthetic", "docs_dir": str(d / "docs")},
                     policy=policy, client=client, read_cache=None, **({"ai_reader": False} | opts))
    return out, time.perf_counter() - t


def main() -> None:
    store.DB_PATH = Path(tempfile.mkdtemp()) / "e.db"
    adjacent.anaf_check = lambda cui, name, **k: {"status": "ANAF indisponibil", "error": "fără rețea în evaluare"}
    from casegraph.llm import LLMClient
    models = [a for a in sys.argv[1:] if not a.startswith("-")] or list(ENGINES)
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    ref = {}
    rows = {"rules": []}
    for d in cases():
        out, sec = run(d, "rules")
        ref[d.name] = out
        rows["rules"].append({"case": d.name, "route": out["final"]["routing"], "steps": len(out["steps"]), "seconds": round(sec, 2)})
    engines = dict(old.get("engines", {}))
    engines["rules"] = summarize(rows["rules"], ref, policy="rules")
    for model in models:
        name, opts = ENGINES.get(model, (model, {}))
        per = []
        for d in cases():
            client = LLMClient(mode="local", model=name, replay_dir=REPLAY)
            out, sec = run(d, "llm", client, **opts)
            tools = [s["tool"] for s in out["steps"]]
            prev = next((r for r in (old.get("engines", {}).get(model) or {}).get("per_case", []) if r["case"] == d.name), {})
            per.append({"case": d.name, "route": out["final"]["routing"], "reference": ref[d.name]["final"]["routing"],
                        "steps": len(tools), "reference_steps": len(ref[d.name]["steps"]),
                        "llm_steps": sum(s["decided_by"] == "llm" for s in out["steps"]),
                        "rejected": out["agent"]["rejected_calls"], "claims": out["agent"]["unsupported_claims"],
                        "claim_examples": [f for s in out["steps"] for f in s.get("audit", [])][:2],
                        "fallback": out["agent"]["fallback"],
                        "blocked_claims": out["agent"].get("blocked_claims", 0),
                        "facts_verified": out["agent"].get("facts_verified", 0), "facts_refused": out["agent"].get("facts_refused", 0),
                        "same_order": tools == [s["tool"] for s in ref[d.name]["steps"]],
                        "assistant_calls": len(out.get("assistant_activity") or []),
                        "assistant_answers": sum(a.get("status") == "returned" for a in out.get("assistant_activity") or []),
                        "auth_first": "check_authenticity" in tools and tools.index("check_authenticity") < min(
                            [tools.index(t) for t in ("cross_check", "assess_affordability") if t in tools] or [99]),
                        "skipped_vs_rules": sorted(set(s["tool"] for s in ref[d.name]["steps"]) - set(tools)),
                        "extra_vs_rules": sorted(set(tools) - set(s["tool"] for s in ref[d.name]["steps"])),
                        "seconds": round(sec, 2) if client.usage.calls else prev.get("seconds"),
                        "trace": [{"tool": s["tool"], "reason": s["reason"][:300], **({"rejected": s["rejected"]} if s.get("rejected") else {}),
                                   **({"audit": s["audit"]} if s.get("audit") else {})} for s in out["steps"]] if d.name in [p.split("/")[1] for p in DEMO] else None})
            print(f"{model:12} {d.name}: {per[-1]['route']:16} ref {per[-1]['reference']:16} steps {per[-1]['steps']:2} "
                  f"refused {per[-1]['rejected']} claims {per[-1]['claims']} {per[-1]['seconds']}s", flush=True)
        engines[model] = summarize(per, ref, policy="llm")
    report = {"generated": date.today().isoformat(), "cases": [d.name for d in cases()], "reference": "rules", "engines": engines,
              "note": "Modele locale prin Ollama, temperatură 0; răspunsurile sunt înregistrate în replay/agent_eval/."}
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(f"-> {OUT.relative_to(ROOT)}")


def summarize(per: list[dict], ref: dict, policy: str) -> dict:
    n = len(per)
    if policy == "rules":
        return {"kind": "rules", "cases": n, "route_agreement": 1.0, "unsafe_misses": 0, "avg_steps": round(sum(r["steps"] for r in per) / n, 1),
                "avg_seconds": round(sum(r["seconds"] for r in per) / n, 2), "per_case": per}
    secs = [r["seconds"] for r in per if r["seconds"] is not None]
    return {"kind": "local", "cases": n,
            "route_agreement": round(sum(r["route"] == r["reference"] for r in per) / n, 3),
            "unsafe_misses": sum(r["route"] == "clear" and r["reference"] != "clear" for r in per),
            "avg_steps": round(sum(r["steps"] for r in per) / n, 1),
            "avg_reference_steps": round(sum(r["reference_steps"] for r in per) / n, 1),
            "agent_share": round(sum(r["llm_steps"] for r in per) / max(1, sum(r["steps"] for r in per)), 3),
            "refused_calls": sum(r["rejected"] for r in per), "cases_with_refusals": sum(r["rejected"] > 0 for r in per),
            "unsupported_claims": sum(r["claims"] for r in per), "cases_with_claims": sum(r["claims"] > 0 for r in per),
            "auth_first": round(sum(r["auth_first"] for r in per) / n, 3),
            "fallbacks": sum(bool(r["fallback"]) for r in per),
            "blocked_claims": sum(r.get("blocked_claims", 0) for r in per),
            "facts_verified": sum(r.get("facts_verified", 0) for r in per), "facts_refused": sum(r.get("facts_refused", 0) for r in per),
            "same_order_as_rules": round(sum(r.get("same_order", False) for r in per) / n, 3),
            "assistant_calls": sum(r.get("assistant_calls", 0) for r in per),
            "assistant_answers": sum(r.get("assistant_answers", 0) for r in per),
            "avg_seconds": round(sum(secs) / len(secs), 1) if secs else None, "usd": 0.0, "per_case": per}


if __name__ == "__main__":
    main()
