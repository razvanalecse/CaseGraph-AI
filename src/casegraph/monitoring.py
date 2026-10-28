"""Post-deployment monitoring (EU AI Act art. 72): how the system behaves over time, and alerts when
it drifts. Everything is computed from stored analyses, reviews, jobs, webhook deliveries, the work
queue and the audit trail.
"""
from __future__ import annotations

import json
import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from casegraph import security, store

OPEN = ("insufficient_evidence", "contradicted")


def _rows(sql: str, args=()) -> list:
    with store.connect() as con:
        try:
            return con.execute(sql, args).fetchall()
        except Exception:                      # table not created yet on a fresh install
            return []


def report() -> dict:
    runs = _rows("SELECT case_id, routing, created_at, duration_ms, result_json FROM results WHERE system='B3' ORDER BY created_at")
    if runs:
        t0 = datetime.fromisoformat(runs[0]["created_at"])
        t1 = datetime.fromisoformat(runs[-1]["created_at"])
    else:
        t0 = t1 = datetime.now()
    hourly = (t1 - t0) <= timedelta(days=2)
    key = (lambda t: t[:13] + ":00") if hourly else (lambda t: t[:10])
    series: dict[str, dict] = defaultdict(lambda: {"runs": 0, "clear": 0, "request_evidence": 0, "human_review": 0,
                                                   "ms": [], "forensic_high": 0, "open": 0})
    for r in runs:
        b = series[key(r["created_at"])]
        res = json.loads(r["result_json"])
        b["runs"] += 1
        b[r["routing"]] += 1
        b["ms"].append(r["duration_ms"] or 0)
        b["forensic_high"] += res.get("report", {}).get("forensics", {}).get("level") == "high"
        b["open"] += sum(f["status"] in OPEN for f in res["findings"])
    points = []
    for k in sorted(series):
        b = series[k]
        ms = sorted(b.pop("ms"))
        points.append(b | {"bucket": k, "p50_ms": round(ms[len(ms) // 2], 1) if ms else 0,
                           "human_share": round(b["human_review"] / b["runs"], 3) if b["runs"] else 0,
                           "avg_open": round(b["open"] / b["runs"], 2) if b["runs"] else 0})

    reviews = Counter(r["decision"] for r in _rows("SELECT decision FROM reviews"))
    jobs = Counter(r["status"] for r in _rows("SELECT status FROM jobs"))
    dl = _rows("SELECT ok FROM deliveries WHERE attempt=(SELECT MAX(attempt) FROM deliveries d2 WHERE d2.delivery_id=deliveries.delivery_id)")
    hooks_ok = sum(r["ok"] for r in dl)
    reqs = _rows("SELECT created_at, fulfilled_at, status FROM doc_requests")
    waits = sorted((datetime.fromisoformat(r["fulfilled_at"]) - datetime.fromisoformat(r["created_at"])).total_seconds() / 3600
                   for r in reqs if r["fulfilled_at"])
    queue = security.queue()
    since = (datetime.now() - timedelta(hours=24)).isoformat()
    failed_logins = len(_rows("SELECT 1 FROM audit WHERE action IN ('login_failed','login_blocked') AND at > ?", (since,)))
    chain = security.verify_chain()
    from casegraph.llm import spent_usd
    budget = float(os.environ.get("CASEGRAPH_BUDGET_USD", "1.50"))
    spent = spent_usd()

    total = len(runs)
    human_all = sum(p["human_review"] for p in points) / total if total else 0
    last = points[-1] if points else None
    p50_all = sorted(r["duration_ms"] or 0 for r in runs)[total // 2] if total else 0
    alerts = []

    def alert(level, title, detail):
        alerts.append({"level": level, "title": title, "detail": detail})

    if not chain["ok"]:
        alert("critical", "Jurnal de audit modificat", f"Lanțul se rupe la înregistrarea #{chain['broken_at']}.")
    if last and last["runs"] >= 5 and last["human_share"] - human_all > 0.15:
        alert("warning", "Mai multe dosare la analist decât de obicei",
              f"{last['human_share']:.0%} în ultimul interval față de {human_all:.0%} în medie: verifică un nou tip de document sau o schimbare de șablon.")
    if last and last["runs"] >= 5 and p50_all and last["p50_ms"] > 2 * p50_all:
        alert("warning", "Analize mai lente", f"Mediana {last['p50_ms']} ms față de {round(p50_all, 1)} ms în medie.")
    if total and sum(p["forensic_high"] for p in points) / total > 0.05:
        alert("warning", "Multe documente editate", "Peste 5% din analize au semnal criminalistic ridicat.")
    if jobs.get("failed"):
        alert("warning", "Reanalize eșuate", f"{jobs['failed']} joburi au eșuat; detaliile sunt în jurnal.")
    if dl and hooks_ok < len(dl):
        alert("warning", "Webhook-uri nelivrate", f"{len(dl) - hooks_ok} din {len(dl)} notificări n-au ajuns după 3 încercări.")
    overdue = [q for q in queue if q["overdue"]]
    if overdue:
        alert("warning", "Dosare peste SLA", f"{len(overdue)} dosare au depășit termenul.")
    if failed_logins >= 10:
        alert("warning", "Încercări repetate de autentificare", f"{failed_logins} eșecuri în ultimele 24 de ore.")
    if budget and spent >= budget:
        alert("info", "Plafonul de cost LLM e atins", f"Cheltuit {spent:.2f} USD, plafon {budget:.2f} USD: agenții LLM sunt opriți, regulile și criminalistica rulează în continuare.")
    elif budget and spent / budget >= 0.8:
        alert("info", "Plafonul de cost LLM aproape atins", f"Cheltuit {spent:.2f} USD din {budget:.2f} USD.")
    if reviews.get("override", 0) and sum(reviews.values()) >= 10 and reviews["override"] / sum(reviews.values()) > 0.2:
        alert("warning", "Analiștii suprascriu des sistemul", "Peste 20% din revizuiri sunt suprascrieri: revizuiește regulile implicate.")

    return {"generated_at": datetime.now().isoformat(timespec="seconds"), "granularity": "oră" if hourly else "zi",
            "series": points, "alerts": alerts,
            "kpis": {"runs": total, "cases": len({r["case_id"] for r in runs}), "p50_ms": round(p50_all, 1),
                     "human_share": round(human_all, 3), "reviews": dict(reviews),
                     "override_rate": round(reviews.get("override", 0) / sum(reviews.values()), 3) if reviews else None,
                     "jobs": dict(jobs), "webhooks": {"delivered": hooks_ok, "total": len(dl)},
                     "requests": {"total": len(reqs), "fulfilled": len(waits),
                                  "median_wait_h": round(waits[len(waits) // 2], 2) if waits else None},
                     "queue": {"open": len(queue), "overdue": len(overdue)}, "failed_logins_24h": failed_logins,
                     "chain_ok": chain["ok"], "audit_entries": chain["entries"], "llm": {"spent": round(spent, 2), "budget": budget}}}
