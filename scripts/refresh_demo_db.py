"""Bring the app database in line with the documents on disk after the demo data was regenerated.

    PYTHONPATH=src .venv/bin/python scripts/refresh_demo_db.py [--upload-dates-from OLD.db]

For every synthetic and real case: the case date comes from its case.json, a working copy of a synthetic case is
dropped (back to the generated documents), and the case is analysed again so stored results match the documents.
Uploaded cases keep their documents; with --upload-dates-from, their case dates are taken from an older database.
Nothing else is touched: users, the audit trail, requests and notes stay as they are.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import time
from datetime import date
from pathlib import Path

from casegraph import forensics, store
from casegraph.pipeline import Options, run_case


def manifest(case_id: str) -> Path | None:
    for root in (store.DATA / "synthetic", store.DATA / "heldout", store.DATA / "real"):
        for mf in root.rglob(f"{case_id}/case.json"):
            return mf
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upload-dates-from", type=Path)
    a = ap.parse_args()
    store.register_dataset()
    with store.connect() as con:
        rows = [dict(r) for r in con.execute("SELECT case_id, source, case_date FROM cases")]
    old = {}
    if a.upload_dates_from:
        with sqlite3.connect(a.upload_dates_from) as c:
            old = dict(c.execute("SELECT case_id, case_date FROM cases WHERE source='upload'").fetchall())
    redated = analysed = 0
    for r in rows:
        if r["source"] == "upload":
            if r["case_id"] in old and old[r["case_id"]] != r["case_date"]:
                with store.connect() as con:
                    con.execute("UPDATE cases SET case_date=? WHERE case_id=?", (old[r["case_id"]], r["case_id"]))
                redated += 1
            continue
        mf = manifest(r["case_id"])
        if not mf:
            continue
        if r["source"] == "synthetic" and "/uploads/" in store.get_case(r["case_id"])["docs_dir"]:
            store.reset_case(r["case_id"])
        new_date = json.loads(mf.read_text())["case_date"]
        if new_date != r["case_date"]:
            with store.connect() as con:
                con.execute("UPDATE cases SET case_date=?, docs_dir=? WHERE case_id=?", (new_date, str(mf.parent / "docs"), r["case_id"]))
            redated += 1
        c = store.get_case(r["case_id"])
        t0 = time.perf_counter()
        res = run_case(r["case_id"], Path(c["docs_dir"]), date.fromisoformat(c["case_date"]), Options(system="B3"))
        forensics.apply_to_result(res, Path(c["docs_dir"]))
        store.save_result(r["case_id"], "B3", res.model_dump_json(), res.routing, (time.perf_counter() - t0) * 1000)
        analysed += 1
    print(f"{len(rows)} cases: {redated} dates updated, {analysed} analysed again")


if __name__ == "__main__":
    main()
