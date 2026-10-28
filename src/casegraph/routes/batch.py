"""Batch processing of the whole portfolio, streamed live."""
from __future__ import annotations

import json
import queue
import threading
import time
import uuid
from datetime import date, datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from casegraph import forensics, security, store, workflow
from casegraph.pipeline import Options, run_case
from casegraph.routes.common import _extractions

router = APIRouter()


BATCH_CANCEL: set[str] = set()
BATCH_SCHEMA = """CREATE TABLE IF NOT EXISTS batch_runs (batch_id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT,
  started_by TEXT, scope TEXT, workers INTEGER, saved INTEGER, cases INTEGER, total_ms REAL, engine_ms REAL,
  counts TEXT, changed TEXT, cancelled INTEGER)"""


def _batch_rows(scope: str, ids: str | None) -> list[dict]:
    rows = [c for c in store.list_cases() if c["source"] != "upload" or scope != "all"]
    if ids:
        want = set(ids.split(","))
        return [c for c in rows if c["case_id"] in want]
    if scope == "new":
        return [c for c in rows if not c.get("routing")]
    if scope.startswith("routing:"):
        return [c for c in rows if c.get("routing") == scope.split(":", 1)[1]]
    if scope.startswith("family:"):
        return [c for c in rows if c.get("family") == scope.split(":", 1)[1]]
    if scope.startswith("source:"):
        return [c for c in rows if c.get("source") == scope.split(":", 1)[1]]
    return rows


POLICY_LOCK = threading.Lock()


@router.get("/api/batch/stream")
def batch_stream(request: Request, save: bool = False, limit: int = 500, scope: str = "all", ids: str | None = None,
                 workers: int = 1, policy_key: str | None = None, policy_value: float | None = None):
    """Run the selected cases through the engine (rules, investigator, critic, planner, forensics; no LLM),
    optionally in parallel, and stream one event per case, including whether its verdict changed since
    the last saved analysis. With save=1 results are stored like normal analyses."""
    from concurrent.futures import ThreadPoolExecutor
    rows = _batch_rows(scope, ids)[:max(1, min(limit, 1000))]
    workers = max(1, min(workers, 8))
    user = request.state.user["username"]
    batch_id = uuid.uuid4().hex[:10]
    q: queue.Queue = queue.Queue()

    def one(c):
        if batch_id in BATCH_CANCEL:
            return None
        t0 = time.perf_counter()
        try:
            prev = store.latest_result(c["case_id"])
            docs = Path(c["docs_dir"])
            res = run_case(c["case_id"], docs, date.fromisoformat(c["case_date"]), Options(system="B3"),
                           extractions=_extractions(c["case_id"], docs))
            forensics.apply_to_result(res, docs)
            ms = (time.perf_counter() - t0) * 1000
            if save:
                store.save_result(c["case_id"], "B3", res.model_dump_json(), res.routing, ms)
                security.assign_on_result(c["case_id"], res.routing)
            before = prev["routing"] if prev else None
            fchanged = [f.rule_id for f in res.findings if prev and next(
                (p["status"] for p in prev["findings"] if p["rule_id"] == f.rule_id), f.status.value) != f.status.value]
            return {"case_id": c["case_id"], "description": c["description"], "routing": res.routing, "before": before,
                    "changed": before is not None and before != res.routing, "findings_changed": fchanged,
                    "open": sum(f.status.value in workflow.OPEN for f in res.findings), "documents": len(res.documents),
                    "forensics": res.report.get("forensics", {}).get("level", "clean"), "ms": round(ms, 1),
                    "action": next((a.question_ro for a in res.actions if a.customer_contact), None)}
        except Exception as e:
            return {"case_id": c["case_id"], "error": str(e)[:200], "ms": round((time.perf_counter() - t0) * 1000, 1)}

    policy = None
    if policy_key:
        if policy_key not in security.EDITABLE or policy_key.startswith(("llm.", "sla.", "retention.")) or policy_value is None:
            raise HTTPException(400, "pragul nu poate fi simulat")
        typ, lo, hi, label = security.EDITABLE[policy_key]
        if not lo <= policy_value <= hi:
            raise HTTPException(400, f"valoarea trebuie să fie între {lo} și {hi}")
        policy = (policy_key, typ(policy_value), label)
        save = False                                   # a simulation never overwrites real analyses

    def work():
        started = datetime.now().isoformat(timespec="seconds")
        t_all = time.perf_counter()
        restore = None
        if policy:                                     # temporary override of one rule threshold, restored below
            POLICY_LOCK.acquire()
            from casegraph.config import load_config
            a, b = policy[0].split(".")
            cfg = load_config()
            restore = (cfg.setdefault(a, {}), b, cfg[a].get(b))
            cfg[a][b] = policy[1]
        tally = {"clear": 0, "request_evidence": 0, "human_review": 0, "forensic_high": 0, "failed": 0}
        changed, engine_ms, n = [], 0.0, 0
        q.put(("start", {"batch_id": batch_id, "n": len(rows), "workers": workers}))
        with ThreadPoolExecutor(workers) as ex:
            for r in ex.map(one, rows):
                if r is None:
                    continue
                n += 1
                engine_ms += r["ms"]
                if "error" in r:
                    tally["failed"] += 1
                else:
                    tally[r["routing"]] += 1
                    tally["forensic_high"] += r["forensics"] == "high"
                    if r["changed"]:
                        changed.append({"case_id": r["case_id"], "before": r["before"], "after": r["routing"]})
                q.put(("case", r | {"i": n - 1, "n": len(rows)}))
        if restore:
            restore[0][restore[1]] = restore[2]
            POLICY_LOCK.release()
        total = (time.perf_counter() - t_all) * 1000
        cancelled = batch_id in BATCH_CANCEL
        BATCH_CANCEL.discard(batch_id)
        with store.connect() as con:
            con.executescript(BATCH_SCHEMA)
            con.execute("INSERT INTO batch_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (batch_id, started, datetime.now().isoformat(timespec="seconds"), user,
                         (ids and "selecție" or scope) + (f" · simulare {policy[0]}={policy[1]}" if policy else ""),
                         workers, int(save), n, round(total), round(engine_ms), json.dumps(tally), json.dumps(changed), int(cancelled)))
        security.audit(user, "batch_run", None, {"batch": batch_id, "cases": n, "saved": save, "workers": workers,
                                                "changed": len(changed), "cancelled": cancelled, **tally})
        q.put(("done", {"batch_id": batch_id, "cases": n, "total_ms": round(total), "engine_ms": round(engine_ms),
                        "changed": changed, "cancelled": cancelled, "workers": workers,
                        "policy": {"key": policy[0], "value": policy[1], "label": policy[2]} if policy else None, **tally}))

    threading.Thread(target=work, daemon=True).start()

    def gen():
        while True:
            kind, payload = q.get()
            yield f"event: {kind}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
            if kind == "done":
                break
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.post("/api/batch/{batch_id}/cancel")
def batch_cancel(batch_id: str):
    BATCH_CANCEL.add(batch_id)
    return {"ok": True}


@router.get("/api/batch/history")
def batch_history():
    with store.connect() as con:
        con.executescript(BATCH_SCHEMA)
        return [dict(r) | {"counts": json.loads(r["counts"]), "changed": json.loads(r["changed"])}
                for r in con.execute("SELECT * FROM batch_runs ORDER BY started_at DESC LIMIT 20")]


@router.get("/api/batch/scopes")
def batch_scopes():
    rows = store.list_cases()
    settings = security.get_settings()
    fam = sorted({c["family"] for c in rows if c.get("family")})
    return {"all": len(rows), "new": sum(not c.get("routing") for c in rows),
            "routing": {k: sum(c.get("routing") == k for c in rows) for k in ("clear", "request_evidence", "human_review")},
            "families": {f: sum(c.get("family") == f for c in rows) for f in fam},
            "sources": {k: sum(c["source"] == k for c in rows) for k in ("synthetic", "real", "upload")},
            "policies": {k: v for k, v in settings.items() if not k.startswith(("llm.", "sla.", "retention."))}}
