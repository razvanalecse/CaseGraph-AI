"""Reproduce three adaptive workflows offline, without changing active cases.

Default is the deterministic coordinator. --mode local exercises native model tool use
through Ollama. Results label the engine explicitly; deterministic traces are not LLM evidence.
"""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from datetime import date
from pathlib import Path

from casegraph import store
from casegraph.config import ROOT
from casegraph.coordinator import coordinate
from casegraph.extract.incremental import DocumentReadCache
from casegraph.llm import LLMClient


def evaluate(mode="rules", model="qwen2.5:7b"):
    rows = []
    with tempfile.TemporaryDirectory(prefix="casegraph-adaptive-") as temp:
        base = Path(temp)
        original_db = store.DB_PATH
        store.DB_PATH = base / "isolated.db"
        try:
            clean = ROOT / "data/synthetic/dev/s01-00-m"
            # Select a real fixture by its extracted findings, not by a fabricated trace.
            candidates = sorted((ROOT / "data/synthetic/dev").glob("*/case.json"))
            scenarios = [("complete", clean), ("missing_document", clean)]
            from casegraph.extract.pdf_parser import extract_document
            from casegraph.pipeline import Options, run_case
            for meta_path in candidates:
                meta = json.loads(meta_path.read_text())
                result = run_case(meta_path.parent.name, meta_path.parent / "docs", date.fromisoformat(meta["case_date"]), Options(system="B3"))
                if any(f.rule_id in {"R05", "R06", "R07"} and f.rule_result.outcome == "fail"
                       and f.status.value == "contradicted" for f in result.findings):
                    scenarios.insert(1, ("income_conflict", meta_path.parent))
                    break
            if len(scenarios) != 3:
                raise RuntimeError("No independently detected unresolved income fixture available")
            for name, fixture in scenarios:
                folder = base / name
                shutil.copytree(fixture / "docs", folder)
                day = date.fromisoformat(json.loads((fixture / "case.json").read_text())["case_date"])
                removed = None
                if name == "missing_document":
                    removed = next(p for p in folder.glob("*.pdf") if extract_document(name, p).document.doc_type == "payslip")
                    payload = removed.read_bytes()
                    removed.unlink()
                cache = DocumentReadCache()
                def run(read_cache=cache):
                    client = LLMClient(mode=mode, model=model, replay_dir=ROOT / "replay/adaptive") if mode != "rules" else None
                    out = coordinate(name, folder, day, case={"source": "synthetic", "docs_dir": str(folder)},
                                     policy="rules" if mode == "rules" else "llm", client=client, ai_reader=False, read_cache=read_cache,
                                     anaf_check=lambda *a, **k: {"status": "ANAF indisponibil", "error": "offline scenario"})
                    result = out.pop("_result", None)
                    out["finding_statuses"] = {f.rule_id: f.status.value for f in result.findings} if result else {}
                    out["model_calls"] = client.usage.calls if client else 0
                    out["execution_engine"] = "rules_fallback" if out.get("agent", {}).get("fallback") else ("rules" if mode == "rules" else "native_tool_use")
                    return out
                before = run()
                row = {"scenario": name, "fixture": fixture.name, "before": before}
                if removed:
                    removed.write_bytes(payload)
                    row["after"] = run()
                    row["resumption"] = "Unchanged PDF extractions reused by SHA-256; mandatory checks run again."
                    if mode == "rules":
                        full = run(read_cache=None)
                        row["full_reanalysis"] = full
                        row["resumption_comparison"] = {
                            "same_routing": row["after"]["final"] == full["final"],
                            "same_finding_statuses": row["after"]["finding_statuses"] == full["finding_statuses"],
                            "full_parsed": full["reading"]["parsed"],
                            "incremental_parsed": row["after"]["reading"]["parsed"],
                            "reused_documents": row["after"]["reading"]["reused"],
                            "full_duration_ms": full["duration_ms"],
                            "incremental_duration_ms": row["after"]["duration_ms"],
                            "note": "One offline sample; parser work avoided is measured, latency is not a population estimate."}

                # Baseline counts only document-applicable tools, never irrelevant mortgage/refinancing checks.
                applicable = {"read_documents", "check_authenticity", "cross_check", "check_requirements",
                              "check_employer", "screen_sanctions", "assess_affordability", "finish"}
                if name != "complete":
                    applicable.add("request_documents" if removed else "investigate_income")
                ran = {s["tool"] for s in before["steps"]}
                row["measurement"] = {"baseline": "Eager applicable core tools; not a measured manual workflow.",
                    "baseline_tools": sorted(applicable), "avoided_tools": sorted(applicable - ran),
                    "avoided_calls": len(applicable - ran), "actual_calls": len(before["steps"]),
                    "human_reviews_required": int(before["metrics"]["human_review_required"]),
                    "customer_requests": len(before["requests"])}
                rows.append(row)
        finally:
            store.DB_PATH = original_db
    return {"explanation_guard": "pre_execution_v1", "engine": mode, "model": model if mode != "rules" else None,
            "scope": "Synthetic scenarios; review requirements are not measured human interventions. External registries are offline.",
            "scenarios": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["rules", "local", "replay"], default="rules")
    parser.add_argument("--model", default="qwen2.5:7b")
    parser.add_argument("--incremental-only", action="store_true", help="Keep existing model evidence and update only the rules resumption measurement")
    args = parser.parse_args()
    report = evaluate("rules" if args.incremental_only else args.mode, args.model)
    path = ROOT / "reports/adaptive_scenarios.json"
    if args.incremental_only:
        existing = json.loads(path.read_text()) if path.exists() else report.copy()
        existing["incremental_evaluation"] = report
        saved = existing
    else:
        saved = report
        if path.exists():
            previous = json.loads(path.read_text())
            if "incremental_evaluation" in previous:
                saved["incremental_evaluation"] = previous["incremental_evaluation"]
    path.write_text(json.dumps(saved, indent=2, ensure_ascii=False))
    print(path)
    for r in report["scenarios"]:
        print(r["scenario"], r["before"]["final"]["routing"], r["measurement"])
