"""SQLite store: cases, investigation results and human review decisions.

The demo dataset is registered on first start; uploaded cases are copied
under data/uploads/<case_id>/docs. Results are stored as JSON per run so every
past run (and the evidence it used) stays auditable.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from casegraph.config import ROOT

DB_PATH = ROOT / "data" / "casegraph.db"
DATA = ROOT / "data"
UPLOADS = DATA / "uploads"          # module attribute, read at call time, so tests can redirect it

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
  case_id TEXT PRIMARY KEY, source TEXT, split TEXT, family TEXT, description TEXT,
  case_date TEXT, docs_dir TEXT, extra_dir TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS results (
  run_id TEXT PRIMARY KEY, case_id TEXT, system TEXT, routing TEXT, result_json TEXT,
  created_at TEXT, duration_ms REAL
);
CREATE INDEX IF NOT EXISTS idx_results_case ON results(case_id, created_at);   -- "latest run of each case", used everywhere
CREATE TABLE IF NOT EXISTS reviews (
  review_id TEXT PRIMARY KEY, case_id TEXT, finding_id TEXT, decision TEXT, note TEXT,
  operator TEXT, created_at TEXT
);
"""


BUSY_MS = 15000                      # how long a writer waits for another writer before giving up
_READY: set[str] = set()             # database files whose schema is in place
_SCHEMA_LOCK = threading.Lock()      # switching to WAL needs the file alone: one thread prepares a new database


@contextmanager
def connect(path: Path | None = None):
    """One connection per unit of work. Several analysts (and background jobs) write at once: WAL lets readers go on
    while one writer commits, and a writer that finds the database busy waits up to BUSY_MS instead of failing with
    "database is locked". The schema is applied once per database file, not on every connection."""
    path = path or DB_PATH          # read at call time so tests can redirect it
    path.parent.mkdir(parents=True, exist_ok=True)
    if not Path(path).exists():                          # a deleted or new file needs its schema again
        _READY.discard(str(Path(path).resolve()))
    con = sqlite3.connect(path, timeout=BUSY_MS / 1000)
    con.row_factory = sqlite3.Row
    try:
        con.execute(f"PRAGMA busy_timeout = {BUSY_MS}")
        key = str(Path(path).resolve())
        if key not in _READY:
            with _SCHEMA_LOCK:
                if key not in _READY:
                    con.execute("PRAGMA journal_mode = WAL")       # stored in the file: once is enough
                    con.executescript(SCHEMA)
                    con.commit()
                    _READY.add(key)
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


def register_dataset(include_heldout: bool = False) -> int:
    """Register generated synthetic cases (dev/val; held-out only on request) and
    annotated real cases under data/real."""
    roots = [DATA / "synthetic", DATA / "real"] + ([DATA / "heldout"] if include_heldout else [])
    n = 0
    with connect() as con:
        for root in roots:
            for mf in sorted(root.rglob("case.json")):
                m = json.loads(mf.read_text())
                d = mf.parent
                con.execute(
                    "INSERT OR IGNORE INTO cases VALUES (?,?,?,?,?,?,?,?,?)",
                    (m["case_id"], "real" if root.name == "real" else "synthetic", m["split"], m["family"], m["description"], m["case_date"],
                     str(d / "docs"), str(d / "extra") if (d / "extra").exists() else None,
                     datetime.now().isoformat(timespec="seconds")))
                n += 1
    return n


def create_upload_case(files: list[tuple[str, bytes]], case_date: date, anonymize: bool = True,
                       extra_names: list[str] = (), description: str | None = None, fictitious: bool = False) -> tuple[str, dict]:
    """Store an uploaded case. With `anonymize` (default) originals live only in a
    temporary directory that is deleted after anonymisation."""
    import shutil
    case_id = "up-" + uuid.uuid4().hex[:8]
    docs = UPLOADS / case_id / "docs"
    docs.mkdir(parents=True)
    try:
        return _store_upload(case_id, docs, files, case_date, anonymize, extra_names, description, fictitious)
    except Exception:
        shutil.rmtree(docs.parent, ignore_errors=True)       # no half-created case left on disk
        raise


def _store_upload(case_id, docs, files, case_date, anonymize, extra_names, description, fictitious) -> tuple[str, dict]:
    import shutil
    import tempfile
    tmp = Path(tempfile.mkdtemp()) if anonymize else docs
    for i, (name, data) in enumerate(files, start=1):
        safe = "".join(ch for ch in Path(name).stem if ch.isalnum() or ch in "_-")[:40] or f"doc{i}"
        (tmp / f"{i:02d}_{safe}.pdf").write_bytes(data)
    summary = {"anonymized": anonymize}
    if anonymize:
        # Forensics must judge the documents as received: anonymisation itself edits the PDFs
        # (redaction + pseudonyms) and would otherwise look like tampering.
        from casegraph.forensics import ORIGINAL_REPORT, analyse_pdf
        pre = {}
        for p in sorted(tmp.glob("*.pdf")):
            try:
                pre[p.name] = analyse_pdf(p)
            except Exception:
                pass
        (docs.parent / ORIGINAL_REPORT).write_text(json.dumps(pre, ensure_ascii=False))
        from casegraph.anonymize import anonymize_case
        try:
            rep = anonymize_case(tmp, docs, extra_names)
            summary.update(replaced=rep.replaced, residual=rep.residual)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    from casegraph.privacy import mark
    mark(docs.parent, anonymized=anonymize, fictitious=fictitious)   # what external AI may see (see privacy.llm_allowed)
    with connect() as con:
        con.execute("INSERT INTO cases VALUES (?,?,?,?,?,?,?,?,?)",
                    (case_id, "upload", None, None,
                     ((description or "Dosar încărcat").strip()[:200] + (" (anonimizat)" if anonymize else "")),
                     case_date.isoformat(), str(docs), None,
                     datetime.now().isoformat(timespec="seconds")))
    return case_id, summary


def add_document(case_id: str, name: str, data: bytes) -> str:
    c = get_case(case_id)
    docs = Path(c["docs_dir"])
    if c["source"] == "synthetic":
        # never modify the generated dataset: fork the case into uploads/
        new_docs = UPLOADS / case_id / "docs"
        if not new_docs.exists():
            new_docs.mkdir(parents=True)
            for p in docs.glob("*.pdf"):
                (new_docs / p.name).write_bytes(p.read_bytes())
        with connect() as con:
            con.execute("UPDATE cases SET docs_dir=? WHERE case_id=?", (str(new_docs), case_id))
        docs = new_docs
    n = len(list(docs.glob("*.pdf"))) + 1
    safe = "".join(ch for ch in Path(name).name if ch.isalnum() or ch in "._-") or "doc.pdf"
    target = docs / (safe if safe[:2].isdigit() else f"{n:02d}_{safe}")
    while target.exists():               # an upload never replaces a document already in the case
        target = docs / f"{n:02d}_{safe}"
        n += 1
    target.write_bytes(data)
    return target.stem


def reset_case(case_id: str, keep_results: bool = False) -> None:
    """Undo added documents on a synthetic case (back to the generated set)."""
    with connect() as con:
        if not keep_results:
            con.execute("DELETE FROM results WHERE case_id=?", (case_id,))
            con.execute("DELETE FROM reviews WHERE case_id=?", (case_id,))
        row = con.execute("SELECT source FROM cases WHERE case_id=?", (case_id,)).fetchone()
        if row and row["source"] == "synthetic":
            import shutil
            shutil.rmtree(UPLOADS / case_id, ignore_errors=True)
            for root in (DATA / "synthetic", DATA / "heldout"):
                for mf in root.rglob(f"{case_id}/case.json"):
                    con.execute("UPDATE cases SET docs_dir=? WHERE case_id=?", (str(mf.parent / "docs"), case_id))


def get_case(case_id: str) -> dict:
    with connect() as con:
        row = con.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone()
    if not row:
        raise KeyError(case_id)
    c = dict(row)
    if c["source"] == "synthetic" and not Path(c["docs_dir"]).is_dir():
        # a forked working copy was removed: fall back to the generated documents instead of
        # analysing an empty folder
        reset_case(case_id, keep_results=True)
        with connect() as con:
            c = dict(con.execute("SELECT * FROM cases WHERE case_id=?", (case_id,)).fetchone())
    return c


def list_cases() -> list[dict]:
    with connect() as con:
        rows = con.execute("""
          SELECT c.*, r.routing, r.created_at AS last_run, r.duration_ms,
                 (SELECT COUNT(*) FROM reviews v WHERE v.case_id=c.case_id) AS reviews
          FROM cases c LEFT JOIN results r ON r.run_id = (
             SELECT run_id FROM results WHERE case_id=c.case_id ORDER BY created_at DESC LIMIT 1)
          ORDER BY c.source DESC, c.case_id""").fetchall()
    return [dict(r) for r in rows]


ON_SAVE: list = []        # listeners called as f(case_id, run_id, result_json, routing, previous_routing)


def save_result(case_id: str, system: str, result_json: str, routing: str, duration_ms: float) -> str:
    run_id = uuid.uuid4().hex[:12]
    with connect() as con:
        prev = con.execute("SELECT routing FROM results WHERE case_id=? AND system=? ORDER BY created_at DESC LIMIT 1",
                           (case_id, system)).fetchone()
        con.execute("INSERT INTO results VALUES (?,?,?,?,?,?,?)",
                    (run_id, case_id, system, routing, result_json, datetime.now().isoformat(timespec="microseconds"),
                     duration_ms))
    for f in ON_SAVE:
        try:
            f(case_id, run_id, result_json, routing, prev["routing"] if prev else None)
        except Exception:
            pass                               # a listener never breaks saving an analysis
    return run_id


def latest_result(case_id: str) -> dict | None:
    with connect() as con:
        row = con.execute("SELECT * FROM results WHERE case_id=? ORDER BY created_at DESC LIMIT 1",
                          (case_id,)).fetchone()
    return json.loads(row["result_json"]) if row else None


def add_review(case_id: str, finding_id: str, decision: str, note: str, operator: str) -> dict:
    rec = {"review_id": uuid.uuid4().hex[:12], "case_id": case_id, "finding_id": finding_id,
           "decision": decision, "note": note, "operator": operator,
           "created_at": datetime.now().isoformat(timespec="seconds")}
    with connect() as con:
        con.execute("INSERT INTO reviews VALUES (:review_id,:case_id,:finding_id,:decision,:note,:operator,:created_at)", rec)
    return rec


def reviews(case_id: str) -> list[dict]:
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM reviews WHERE case_id=? ORDER BY created_at", (case_id,))]


def stats() -> dict:
    with connect() as con:
        total = con.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
        runs = con.execute("""SELECT routing, COUNT(*) n, AVG(duration_ms) ms FROM results r
            WHERE run_id IN (SELECT run_id FROM results r2 WHERE r2.case_id=r.case_id ORDER BY created_at DESC LIMIT 1)
            GROUP BY routing""").fetchall()
        n_reviews = con.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
    by = {r["routing"]: r["n"] for r in runs}
    ms = [r["ms"] for r in runs if r["ms"] is not None]
    return {"cases": total, "investigated": sum(by.values()), "routing": by,
            "avg_ms": round(sum(ms) / len(ms), 1) if ms else None, "reviews": n_reviews}


# ------------------------------------------------------------------ annotation (real ground truth)

def save_truth(case_id: str, claims: list[dict], findings: list[dict], transactions: list[dict],
               annotator: str) -> Path:
    """Write an operator-annotated case in the benchmark format under data/real/<case_id>/."""
    import shutil
    c = get_case(case_id)
    out = DATA / "real" / case_id
    (out / "truth").mkdir(parents=True, exist_ok=True)
    if Path(c["docs_dir"]).resolve() != (out / "docs").resolve():
        shutil.copytree(c["docs_dir"], out / "docs", dirs_exist_ok=True)
    manifest = {"case_id": case_id, "seed": 0, "family": "real", "twin": False, "split": "real",
                "template": "real", "case_date": c["case_date"],
                "documents": sorted(p.name for p in (out / "docs").glob("*.pdf")),
                "description": c["description"], "annotator": annotator,
                "annotated_at": datetime.now().isoformat(timespec="seconds")}
    (out / "case.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    (out / "truth" / "claims.json").write_text(json.dumps(
        [{**cl, "printed": cl.get("printed", cl["value"])} for cl in claims], ensure_ascii=False, indent=2))
    (out / "truth" / "findings.json").write_text(json.dumps(findings, ensure_ascii=False, indent=2))
    (out / "truth" / "transactions.json").write_text(json.dumps(transactions, ensure_ascii=False, indent=2))
    with connect() as con:
        con.execute("UPDATE cases SET docs_dir=? WHERE case_id=?", (str(out / "docs"), case_id))
    return out


def load_truth(case_id: str) -> dict | None:
    out = DATA / "real" / case_id / "truth"
    if not out.exists():
        return None
    return {k: json.loads((out / f"{k}.json").read_text()) for k in ("claims", "findings", "transactions")}
