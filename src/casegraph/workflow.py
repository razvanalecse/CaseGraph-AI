"""Case workflow around the engine: client portal, document requests, automatic re-analysis,
run history and diff, analyst notes, and evidence integrity.

The loop: an analyst turns a planned action into a request -> the client sees it in the portal and
uploads a PDF -> a background job re-runs the investigation -> the diff between the two runs says
which checks changed and which new document is cited in the changed findings -> client and analyst
are notified. Every step lands in the audit trail (security.audit).

Clients see plain-language status and the requests addressed to them, never the internal findings.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

from casegraph import security, store
from casegraph.services import RULE_RO

SCHEMA = """
CREATE TABLE IF NOT EXISTS client_cases (case_id TEXT PRIMARY KEY, username TEXT, linked_by TEXT, linked_at TEXT);
CREATE TABLE IF NOT EXISTS doc_requests (req_id TEXT PRIMARY KEY, case_id TEXT, kind TEXT, rule_ids TEXT, message TEXT,
  status TEXT, created_by TEXT, created_at TEXT, fulfilled_at TEXT, fulfilled_doc TEXT, run_before TEXT, run_after TEXT);
CREATE TABLE IF NOT EXISTS notifications (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT, case_id TEXT, kind TEXT,
  text TEXT, created_at TEXT, read_at TEXT);
CREATE TABLE IF NOT EXISTS jobs (job_id TEXT PRIMARY KEY, case_id TEXT, reason TEXT, status TEXT, created_at TEXT,
  finished_at TEXT, run_id TEXT, error TEXT, duration_ms REAL);
CREATE TABLE IF NOT EXISTS notes (note_id TEXT PRIMARY KEY, case_id TEXT, run_id TEXT, rule_id TEXT, username TEXT,
  flag TEXT, text TEXT, created_at TEXT);
"""
OPEN = ("insufficient_evidence", "contradicted")
CLIENT_DOC = {"id_record": "Actul de identitate"}          # what the client calls it (the bank says "fișa de identificare")
DOC_RO = {"id_record": "Fișa de identificare", "employment_contract": "Contractul de muncă", "addendum": "Actul adițional",
          "salary_certificate": "Adeverința de venit", "payment_confirmation": "Dovada de plată (confirmare transfer sau plată cu cardul)", "payslip": "Fluturașul de salariu", "bank_statement": "Extrasul de cont",
          "unknown": "Document"}
STATUS_RO = {"consistent": "Consistent", "explained": "Explicat", "contradicted": "Contrazis",
             "insufficient_evidence": "Dovezi insuficiente"}
_lock = threading.Lock()


def init() -> None:
    with store.connect() as con:
        con.executescript(SCHEMA)


def now() -> str:
    return datetime.now().isoformat(timespec="microseconds")


# ------------------------------------------------------------------ runs, history and diff

def runs(case_id: str) -> list[dict]:
    with store.connect() as con:
        rows = con.execute("SELECT run_id, system, routing, created_at, duration_ms, result_json FROM results "
                           "WHERE case_id=? AND system='B3' ORDER BY created_at", (case_id,)).fetchall()
    out = []
    for r in rows:
        raw = json.loads(r["result_json"])
        out.append({"run_id": r["run_id"], "routing": r["routing"], "created_at": r["created_at"],
                    "duration_ms": r["duration_ms"], "open": sum(f["status"] in OPEN for f in raw["findings"]),
                    "documents": len(raw["documents"])})
    return out


def run_result(case_id: str, run_id: str | None = None) -> tuple[str, dict] | None:
    with store.connect() as con:
        if run_id:
            row = con.execute("SELECT run_id, result_json FROM results WHERE case_id=? AND run_id=?", (case_id, run_id)).fetchone()
        else:
            row = con.execute("SELECT run_id, result_json FROM results WHERE case_id=? AND system='B3' "
                              "ORDER BY created_at DESC LIMIT 1", (case_id,)).fetchone()
    return (row["run_id"], json.loads(row["result_json"])) if row else None


def _cited_docs(f: dict) -> set[str]:
    ids = list(f["rule_result"]["claim_ids"]) + list(f["rule_result"]["tx_ids"])
    ids += [e for h in f.get("hypotheses", []) if h["status"] == "supported" for e in h["supporting"]]
    return {i.split(":")[0] for i in ids if ":" in i}


def diff(before: dict | None, after: dict) -> dict:
    """What changed between two analyses of the same case, and which new documents are cited in the
    findings that changed. Attribution is by citation only: a new document is named when the changed
    finding's evidence points into it, never inferred from timing."""
    a_docs = {d["sha256"]: d for d in after["documents"]}
    b_docs = {d["sha256"]: d for d in (before or {"documents": []})["documents"]}
    added = [a_docs[h] for h in a_docs if h not in b_docs]
    removed = [b_docs[h] for h in b_docs if h not in a_docs]
    added_ids = {d["doc_id"] for d in added}
    bf = {f["rule_id"]: f for f in (before or {"findings": []})["findings"]}
    changes = []
    for f in after["findings"]:
        old = bf.get(f["rule_id"])
        if old and old["status"] == f["status"]:
            continue
        via = sorted(_cited_docs(f) & added_ids)
        changes.append({"rule_id": f["rule_id"], "title": RULE_RO.get(f["rule_id"], f["rule_id"]),
                        "before": old["status"] if old else None, "after": f["status"],
                        "direction": ("resolved" if old and old["status"] in OPEN and f["status"] not in OPEN else
                                      "opened" if f["status"] in OPEN and (not old or old["status"] not in OPEN) else "changed"),
                        "summary": f["summary"],
                        "via": [next(d["filename"] for d in added if d["doc_id"] == i) for i in via]})
    ob = sum(f["status"] in OPEN for f in (before or {"findings": []})["findings"]) if before else None
    oa = sum(f["status"] in OPEN for f in after["findings"])
    return {"routing_before": before["routing"] if before else None, "routing_after": after["routing"],
            "open_before": ob, "open_after": oa, "changes": changes,
            "documents_added": [d["filename"] for d in added], "documents_removed": [d["filename"] for d in removed]}


def diff_runs(case_id: str, run_a: str | None = None, run_b: str | None = None) -> dict | None:
    hist = runs(case_id)
    if not hist:
        return None
    b = run_b or hist[-1]["run_id"]
    idx = next(i for i, r in enumerate(hist) if r["run_id"] == b)
    a = run_a or (hist[idx - 1]["run_id"] if idx > 0 else None)
    after = run_result(case_id, b)[1]
    before = run_result(case_id, a)[1] if a else None
    return {"run_before": a, "run_after": b, **diff(before, after)}


def reset(case_id: str) -> None:
    """Forget the workflow state of a case (used when a demo case is restarted)."""
    init()
    with store.connect() as con:
        for t in ("doc_requests", "jobs", "notes", "notifications", "portal_chat"):
            try:
                con.execute(f"DELETE FROM {t} WHERE case_id=?", (case_id,))
            except Exception:
                pass                                  # table not created yet


# ------------------------------------------------------------------ evidence integrity

def check_document(case_id: str, doc_id: str, path: Path, run_id: str | None = None) -> dict:
    """Compare the file on disk with the fingerprint recorded in the analysis. A mismatch means the
    document changed after it was analysed, so the old analysis must not cite it."""
    rr = run_result(case_id, run_id)
    if not rr:
        return {"status": "unanalysed"}
    doc = next((d for d in rr[1]["documents"] if d["doc_id"] == doc_id), None)
    if not doc:
        return {"status": "not_in_run", "run_id": rr[0]}
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"status": "ok" if sha == doc["sha256"] else "modified", "run_id": rr[0], "expected": doc["sha256"], "actual": sha}


# ------------------------------------------------------------------ notifications

def notify(username: str, case_id: str | None, kind: str, text: str) -> None:
    init()
    with store.connect() as con:
        con.execute("INSERT INTO notifications (username, case_id, kind, text, created_at) VALUES (?,?,?,?,?)",
                    (username, case_id, kind, text, now()))


def notify_staff(case_id: str, kind: str, text: str) -> None:
    """The assignee if the case has one, otherwise every operator-level account."""
    with store.connect() as con:
        con.executescript(security.SCHEMA)
        a = con.execute("SELECT assignee FROM assignments WHERE case_id=?", (case_id,)).fetchone()
        users = [a["assignee"]] if a and a["assignee"] else [r["username"] for r in con.execute(
            "SELECT username FROM users WHERE role IN ('operator','supervisor','admin') AND active=1")]
    for u in users:
        notify(u, case_id, kind, text)


def notifications(username: str, limit: int = 30) -> dict:
    init()
    with store.connect() as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM notifications WHERE username=? ORDER BY id DESC LIMIT ?",
                                             (username, limit))]
    return {"unread": sum(r["read_at"] is None for r in rows), "items": rows}


def mark_read(username: str) -> None:
    with store.connect() as con:
        con.execute("UPDATE notifications SET read_at=? WHERE username=? AND read_at IS NULL", (now(), username))


# ------------------------------------------------------------------ clients and requests

def link_client(case_id: str, username: str, by: str) -> None:
    init()
    with store.connect() as con:
        con.executescript(security.SCHEMA)
        u = con.execute("SELECT role FROM users WHERE username=?", (username,)).fetchone()
        if not u or u["role"] != "client":
            raise ValueError("utilizatorul nu există sau nu are rol de client")
        con.execute("INSERT OR REPLACE INTO client_cases VALUES (?,?,?,?)", (case_id, username, by, now()))


def client_of(case_id: str) -> str | None:
    init()
    with store.connect() as con:
        r = con.execute("SELECT username FROM client_cases WHERE case_id=?", (case_id,)).fetchone()
    return r["username"] if r else None


def client_cases(username: str) -> list[str]:
    init()
    with store.connect() as con:
        return [r["case_id"] for r in con.execute("SELECT case_id FROM client_cases WHERE username=? ORDER BY linked_at DESC", (username,))]


def requests(case_id: str) -> list[dict]:
    init()
    with store.connect() as con:
        return [dict(r) | {"rule_ids": json.loads(r["rule_ids"] or "[]")} for r in
                con.execute("SELECT * FROM doc_requests WHERE case_id=? ORDER BY created_at DESC", (case_id,))]


def create_request(case_id: str, kind: str, message: str, rule_ids: list[str], by: str) -> dict:
    init()
    if not message.strip() or len(message) > 2000:
        raise ValueError("mesajul cererii trebuie să aibă între 1 și 2000 de caractere")
    rr = run_result(case_id)
    req = {"req_id": uuid.uuid4().hex[:10], "case_id": case_id, "kind": kind, "rule_ids": json.dumps(rule_ids),
           "message": message.strip(), "status": "open", "created_by": by, "created_at": now(), "fulfilled_at": None,
           "fulfilled_doc": None, "run_before": rr[0] if rr else None, "run_after": None}
    with store.connect() as con:
        con.execute("INSERT INTO doc_requests VALUES (:req_id,:case_id,:kind,:rule_ids,:message,:status,:created_by,"
                    ":created_at,:fulfilled_at,:fulfilled_doc,:run_before,:run_after)", req)
    client = client_of(case_id)
    if client:
        notify(client, case_id, "request", "Ai o cerere nouă de document: " + message.strip()[:140])
    return req | {"rule_ids": rule_ids, "delivered_to": client}


def cancel_request(case_id: str, req_id: str) -> None:
    with store.connect() as con:
        con.execute("UPDATE doc_requests SET status='cancelled' WHERE case_id=? AND req_id=? AND status='open'", (case_id, req_id))


def fulfil(case_id: str, req_id: str | None, filename: str) -> list[str]:
    """Mark the named request (or every open one when none is named) as answered by `filename`."""
    with store.connect() as con:
        q = "UPDATE doc_requests SET status='received', fulfilled_at=?, fulfilled_doc=? WHERE case_id=? AND status='open'"
        args = [now(), filename, case_id]
        if req_id:
            q += " AND req_id=?"
            args.append(req_id)
        con.execute(q, args)
        return [r["req_id"] for r in con.execute(
            "SELECT req_id FROM doc_requests WHERE case_id=? AND fulfilled_doc=? AND run_after IS NULL", (case_id, filename))]


# ------------------------------------------------------------------ re-analysis jobs

def _investigate(case_id: str) -> tuple[str, dict, float]:
    from casegraph.analysis import run_analysis
    c = store.get_case(case_id)
    docs = Path(c["docs_dir"])
    t0 = time.perf_counter()
    res = run_analysis(c)
    from casegraph import forensics
    forensics.apply_to_result(res, docs)
    ms = (time.perf_counter() - t0) * 1000
    run_id = store.save_result(case_id, "B3", res.model_dump_json(), res.routing, ms)
    security.assign_on_result(case_id, res.routing)
    return run_id, json.loads(res.model_dump_json()), ms


def start_job(case_id: str, reason: str, by: str, req_ids: list[str] = (), background: bool = True) -> str:
    init()
    job_id = uuid.uuid4().hex[:10]
    with store.connect() as con:
        con.execute("INSERT INTO jobs (job_id, case_id, reason, status, created_at) VALUES (?,?,?,?,?)",
                    (job_id, case_id, reason, "queued", now()))
    args = (job_id, case_id, reason, by, list(req_ids))
    if background:
        threading.Thread(target=_run_job, args=args, daemon=True).start()
    else:
        _run_job(*args)
    return job_id


def _run_job(job_id: str, case_id: str, reason: str, by: str, req_ids: list[str]) -> None:
    with store.connect() as con:
        con.execute("UPDATE jobs SET status='running' WHERE job_id=?", (job_id,))
    try:
        with _lock:                                   # one analysis at a time keeps SQLite writes ordered
            before = run_result(case_id)
            run_id, after, ms = _investigate(case_id)
        d = diff(before[1] if before else None, after)
        with store.connect() as con:
            con.execute("UPDATE jobs SET status='done', finished_at=?, run_id=?, duration_ms=? WHERE job_id=?",
                        (now(), run_id, ms, job_id))
            for r in req_ids:
                con.execute("UPDATE doc_requests SET run_after=? WHERE req_id=?", (run_id, r))
        security.audit(by, "auto_reanalysis", case_id, {"job": job_id, "reason": reason, "run_id": run_id,
                                                         "open_before": d["open_before"], "open_after": d["open_after"]})
        resolved = [c for c in d["changes"] if c["direction"] == "resolved"]
        staff_txt = (f"Reanaliză după {reason}: întrebări deschise {d['open_before']} → {d['open_after']}"
                     + (f"; clarificate: {', '.join(c['title'] for c in resolved)}" if resolved else ""))
        notify_staff(case_id, "reanalysis", staff_txt)
        client = client_of(case_id)
        if client:
            notify(client, case_id, "reanalysis", client_message(after, d))
    except Exception as e:                            # the job records the failure; nothing is half-saved
        with store.connect() as con:
            con.execute("UPDATE jobs SET status='failed', finished_at=?, error=? WHERE job_id=?", (now(), str(e)[:500], job_id))
        security.audit(by, "auto_reanalysis_failed", case_id, {"job": job_id, "error": str(e)[:200]})


def job(job_id: str) -> dict | None:
    init()
    with store.connect() as con:
        r = con.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
    return dict(r) if r else None


def last_job(case_id: str) -> dict | None:
    init()
    with store.connect() as con:
        r = con.execute("SELECT * FROM jobs WHERE case_id=? ORDER BY created_at DESC LIMIT 1", (case_id,)).fetchone()
    return dict(r) if r else None


# ------------------------------------------------------------------ client-facing view

def client_message(after: dict, d: dict) -> str:
    if d["open_before"] is not None and d["open_after"] < d["open_before"]:
        n = d["open_before"] - d["open_after"]
        return f"Documentul tău a clarificat {n} {'întrebare' if n == 1 else 'întrebări'}." + (
            " Verificările automate s-au încheiat." if d["open_after"] == 0 else "")
    return "Am verificat documentul trimis. Analistul te contactează dacă mai e nevoie de ceva."


def client_timeline(created_at: str | None, hist: list[dict], reqs: list[dict]) -> list[dict]:
    """The case's story for the client: opened, checked, asked, sent. The case is "opened" at its first known
    moment, and repeated automatic checks in a row are one line ("de 4 ori"), not four."""
    opened = min([created_at, *(h["created_at"] for h in hist)], key=lambda x: x or "9")
    timeline = [{"at": opened, "text": "Dosarul a fost deschis"}]
    for h in hist:
        timeline.append({"at": h["created_at"], "text": "Documentele au fost verificate automat", "auto": True})
    for r in reqs:
        timeline.append({"at": r["created_at"], "text": f"Ți-am cerut {r.get('doc_name', 'un document')}"})
        if r.get("fulfilled_at"):
            timeline.append({"at": r["fulfilled_at"], "text": f"Ai trimis {r.get('doc_name', 'documentul')}"})
    timeline.sort(key=lambda x: x["at"] or "")
    grouped = []
    for t in timeline:
        if t.get("auto") and grouped and grouped[-1].get("auto"):
            grouped[-1] = t | {"count": grouped[-1].get("count", 1) + 1}
        else:
            grouped.append(t)
    return [{"at": t["at"], "text": t["text"] if t.get("count", 1) == 1 else f"{t['text']} (de {t['count']} ori)"}
            for t in grouped][-8:]


def client_view(case_id: str) -> dict:
    """What the client is allowed to see: progress, open requests, document list, notifications.
    No rule results, no routing labels, no internal reasoning."""
    c = store.get_case(case_id)
    rr = run_result(case_id)
    reqs = [r for r in requests(case_id) if r["status"] != "cancelled"]
    open_reqs = [r for r in reqs if r["status"] == "open"]
    j = last_job(case_id)
    running = bool(j and j["status"] in ("queued", "running"))
    docs = []
    if rr:
        seen: dict[str, int] = {}
        for d in rr[1]["documents"]:
            name = CLIENT_DOC.get(d["doc_type"]) or DOC_RO.get(d["doc_type"], d["filename"])
            seen[name] = seen.get(name, 0) + 1
            docs.append({"name": name if seen[name] == 1 else f"{name} (trimis ulterior)", "filename": d["filename"]})
    else:
        docs = [{"name": p.stem, "filename": p.name} for p in sorted(Path(c["docs_dir"]).glob("*.pdf"))]
    routing = rr[1]["routing"] if rr else None
    if running:
        stage, headline, text = 2, "Verificăm documentele trimise", "Rezultatul apare aici în câteva momente."
    elif open_reqs:
        stage, headline, text = 3, "Avem nevoie de un document", "Încarcă documentul cerut mai jos ca să continuăm verificarea."
    elif not rr:
        stage, headline, text = 1, "Am primit documentele", "Urmează verificarea automată."
    elif routing == "clear":
        stage, headline, text = 4, "Verificările automate s-au încheiat", "Nu mai există întrebări deschise. Decizia finală aparține analistului."
    else:
        stage, headline, text = 4, "Dosarul este la analist", "Un analist verifică manual câteva detalii. Te anunțăm dacă e nevoie de ceva."
    hist = runs(case_id)
    progress = None
    if len(hist) >= 2:
        progress = {"open_before": hist[0]["open"], "open_after": hist[-1]["open"]}
    # friendly extras: the analyst in charge, a guide per request, a timeline, a progress percentage
    from casegraph import client_assistant as ca
    analyst = None
    with store.connect() as con:
        con.executescript(security.SCHEMA)
        a = con.execute("""SELECT u.name, u.username FROM assignments s JOIN users u ON u.username=s.assignee
                           WHERE s.case_id=?""", (case_id,)).fetchone()
        if a:
            analyst = {"name": a["name"], "username": a["username"]}
    for r in reqs:
        doc = ca._doc_for_request(r)
        if doc:
            r["doc"] = doc
            r["doc_name"] = ca.GUIDE[doc]["name"]
            r["how"] = ca.GUIDE[doc]["how"]
            r["tip"] = ca.GUIDE[doc]["tip"]
    timeline = client_timeline(c["created_at"], hist, reqs)
    pct = {1: 25, 2: 50, 3: 60, 4: 90}[stage] if not (stage == 4 and routing == "clear") else 100
    if running:
        pct = 70
    return {"case_id": case_id, "description": "Verificare documente venit salarial", "stage": stage, "headline": headline,
            "text": text, "running": running, "requests": reqs, "documents": docs, "progress": progress,
            "updated_at": hist[-1]["created_at"] if hist else None, "analyst": analyst, "timeline": timeline,
            "progress_pct": pct, "done": stage == 4 and routing == "clear" and not open_reqs}


# ------------------------------------------------------------------ analyst notes and worksheet

def add_note(case_id: str, rule_id: str | None, text: str, flag: str, username: str) -> dict:
    init()
    if flag not in ("note", "verified", "follow_up"):
        raise ValueError("flag invalid")
    if not text.strip() and flag == "note":
        raise ValueError("nota este goală")
    rr = run_result(case_id)
    n = {"note_id": uuid.uuid4().hex[:10], "case_id": case_id, "run_id": rr[0] if rr else None, "rule_id": rule_id,
         "username": username, "flag": flag, "text": text.strip()[:4000], "created_at": now()}
    with store.connect() as con:
        con.execute("INSERT INTO notes VALUES (:note_id,:case_id,:run_id,:rule_id,:username,:flag,:text,:created_at)", n)
    return n


def notes(case_id: str) -> list[dict]:
    init()
    with store.connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM notes WHERE case_id=? ORDER BY created_at DESC", (case_id,))]


def worksheet(case_id: str) -> str:
    """A Markdown worksheet of the current analysis: findings, documents with fingerprints, requests,
    notes (with the run they were written against) and the chain head of the audit trail."""
    rr = run_result(case_id)
    if not rr:
        raise ValueError("dosarul nu a fost analizat")
    run_id, r = rr
    lines = [f"# Fișă de lucru · {case_id}", "", f"- Analiză: `{run_id}` · rezultat: **{r['routing']}**",
             f"- Generată: {datetime.now().isoformat(timespec='seconds')}", "", "## Verificări", ""]
    by_rule: dict[str, list] = {}
    for n in notes(case_id):
        by_rule.setdefault(n["rule_id"] or "-", []).append(n)
    for f in r["findings"]:
        lines.append(f"- **{f['rule_id']} {RULE_RO.get(f['rule_id'], '')}**: {STATUS_RO.get(f['status'], f['status'])}. {f['summary']}")
        for n in by_rule.get(f["rule_id"], []):
            stale = "" if n["run_id"] == run_id else f" _(scrisă pe analiza {n['run_id']})_"
            lines.append(f"  - {n['username']} [{n['flag']}]: {n['text']}{stale}")
    lines += ["", "## Documente", ""]
    for d in r["documents"]:
        lines.append(f"- {d['filename']} · {d['doc_type']} · {d['pages']} pag. · SHA-256 `{d['sha256']}`")
    reqs = requests(case_id)
    if reqs:
        lines += ["", "## Cereri către client", ""]
        for q in reqs:
            lines.append(f"- {q['created_at'][:16]} [{q['status']}] {q['message']}" + (f" → {q['fulfilled_doc']}" if q["fulfilled_doc"] else ""))
    general = by_rule.get("-", [])
    if general:
        lines += ["", "## Note generale", ""] + [f"- {n['username']}: {n['text']}" for n in general]
    chain = security.verify_chain()
    lines += ["", "---", f"Jurnal de audit: {'intact' if chain['ok'] else 'RUPT'} · {chain['entries']} înregistrări"
              + (f" · capăt {chain.get('head')}" if chain["ok"] else ""),
              "Fișa pregătește decizia; nu aprobă și nu respinge dosarul."]
    return "\n".join(lines) + "\n"
