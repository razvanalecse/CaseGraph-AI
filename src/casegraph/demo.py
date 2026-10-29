"""One-click demo reset: the same starting point for every presentation.

Due dates are spread around "now" (a few overdue, most due later today or this week), part of the queue is
assigned to the demo analysts, the client-portal case goes back to its first visit, and notifications are
cleared. Case analyses and uploaded documents are kept. Only the fictitious demo cases are touched.
"""
from __future__ import annotations

import hashlib
from datetime import datetime, timedelta

from casegraph import security, store, workflow

CLIENT_CASE = "s03-01-t"                      # the case linked to the demo client account
SCENARIO = ["f01-00-m", "s08-00-m", "r01-00-m", "p01-00-m", "c01-00-m"]   # the cases of the 5-minute jury scenario (JURY.md)
TEAM = ["operator", "andrei", "ioana"]


def _h(case_id: str) -> int:
    return int(hashlib.sha256(case_id.encode()).hexdigest()[:8], 16)


def _drop_pile_cases(con) -> int:
    """Cases created from the demo pile are removed, so the pile demo can be shown again from scratch."""
    import shutil
    ids = [r["case_id"] for r in con.execute("SELECT case_id FROM cases WHERE description LIKE 'Din teancul amestecat%'")]
    for cid in ids:
        for t in ("results", "assignments", "reviews", "notifications", "doc_requests", "jobs", "notes", "client_cases"):
            try:
                con.execute(f"DELETE FROM {t} WHERE case_id=?", (cid,))
            except Exception:
                pass                                   # table not created yet
        con.execute("DELETE FROM cases WHERE case_id=?", (cid,))
        shutil.rmtree(store.UPLOADS / cid, ignore_errors=True)
    return len(ids)


def _analyse(cid: str) -> bool:
    """A fresh analysis of one demo case with the rules (no AI), as the investigate button would run it."""
    import time
    from datetime import date
    from pathlib import Path
    from casegraph import forensics
    from casegraph.pipeline import Options, run_case
    try:
        c = store.get_case(cid)
    except KeyError:
        return False                                   # dataset not generated on this machine
    t0 = time.perf_counter()
    res = run_case(cid, Path(c["docs_dir"]), date.fromisoformat(c["case_date"]), Options(system="B3"))
    forensics.apply_to_result(res, Path(c["docs_dir"]))
    store.save_result(cid, "B3", res.model_dump_json(), res.routing, (time.perf_counter() - t0) * 1000)
    return True


def _prepare_scenario() -> list[str]:
    """The scenario cases get a fresh analysis, and their checklist profiles and confirmations are cleared,
    so the checklist tab is there and starts from what the documents show."""
    from casegraph import requirements
    requirements.init()
    done = []
    for cid in SCENARIO:
        with store.connect() as con:
            con.execute("DELETE FROM case_profile WHERE case_id=?", (cid,))
            con.execute("DELETE FROM requirement_confirmations WHERE case_id=?", (cid,))
        if _analyse(cid):
            done.append(cid)
    return done


def prepare_portfolio() -> int:
    """Every synthetic case never analysed gets its first analysis, so a fresh install opens on a full portfolio
    (dashboard, queue, network) instead of an empty one. Uploaded and real cases are left alone."""
    with store.connect() as con:
        ids = [r["case_id"] for r in con.execute(
            "SELECT case_id FROM cases WHERE source='synthetic' AND case_id NOT IN (SELECT DISTINCT case_id FROM results)")]
    done = 0
    for cid in ids:
        try:
            done += _analyse(cid)
        except Exception:                               # one unreadable demo case must not stop the others
            pass
    return done


def needs_first_run() -> bool:
    with store.connect() as con:
        return con.execute("SELECT COUNT(*) FROM results").fetchone()[0] == 0


def reset() -> dict:
    security.init()
    workflow.init()
    portfolio = prepare_portfolio()                     # first, so every analysed case is queued and gets a due date below
    security.backfill_queue()
    now = datetime.now()
    with store.connect() as con:
        pile = _drop_pile_cases(con)
        rows = [dict(r) for r in con.execute("SELECT case_id, priority FROM assignments ORDER BY case_id")]
        overdue = assigned = 0
        for i, r in enumerate(rows):
            h = _h(r["case_id"])
            if h % 12 == 0:                          # about 1 in 12 slightly overdue: something to act on
                due = now - timedelta(minutes=30 + h % 150)
                overdue += 1
            else:
                due = now + timedelta(hours=2 + h % 70)
            who = TEAM[h % 3] if h % 3 == 0 or h % 5 == 0 else None
            assigned += who is not None
            con.execute("UPDATE assignments SET due_at=?, assignee=?, updated_at=? WHERE case_id=?",
                        (due.isoformat(timespec="minutes"), who, now.isoformat(timespec="seconds"), r["case_id"]))
        con.execute("UPDATE notifications SET read_at=? WHERE read_at IS NULL", (now.isoformat(timespec="seconds"),))
    from casegraph import learning
    learning.reset_demo(); learning.seed_demo()          # the "new certificate template" demo starts unlearned
    workflow.reset(CLIENT_CASE)
    if not workflow.client_of(CLIENT_CASE):
        workflow.link_client(CLIENT_CASE, "client", "system")
    prepared = _prepare_scenario()
    security.audit("system", "demo_reset", None, {"cases": len(rows), "overdue": overdue, "assigned": assigned, "pile_removed": pile,
                                                  "scenario": prepared, "portfolio_analysed": portfolio})
    return {"cases": len(rows), "overdue": overdue, "assigned": assigned, "client_case": CLIENT_CASE, "pile_removed": pile,
            "scenario": prepared, "portfolio_analysed": portfolio}

