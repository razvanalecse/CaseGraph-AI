"""Background agents for daily routine work (deterministic, no paid AI):

  recheck       open cases age: certificates expire, ID cards expire, statements get old, clients forget
                to answer. Finds them, drafts the new request, reminds the client, re-runs analyses on
                documents that arrived since the last one.
  email         e-mails with attachments (.eml files in data/inbox, or uploaded): each attachment is matched
                to its case (case id in the subject, else the CNP printed in the document), filed, and the
                case is re-analysed; questions without attachments become messages in the case thread.
  daily_report  the morning report for the team lead: what came in, what closed, what is late, where work
                piles up, which signals need attention; as PDF and as a webhook event.

Every run is logged (automation_runs) and audited.
"""
from __future__ import annotations

import email
import email.policy
import json
import re
import shutil
import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from casegraph import security, store, workflow
from casegraph.config import ROOT, load_config

INBOX = ROOT / "data" / "inbox"
SCHEMA = """CREATE TABLE IF NOT EXISTS automation_runs (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, at TEXT,
  by TEXT, applied INTEGER, summary TEXT, result TEXT)"""
DOC_REQUEST = {
    "salary_certificate": ("request_certificate_reissue", "Adeverința de venit din dosar a depășit {age} zile. Vă rugăm să ne trimiteți o adeverință nouă, emisă în ultimele {max} zile."),
    "id_record": ("request_missing_documents", "Actul de identitate din dosar a expirat la {date}. Vă rugăm să ne trimiteți o copie a actului de identitate valabil."),
    "bank_statement": ("request_full_statement", "Extrasul de cont din dosar se oprește la {date}. Vă rugăm să ne trimiteți un extras actualizat, pentru ultimele 2 luni."),
}


def init() -> None:
    with store.connect() as con:
        con.executescript(SCHEMA)


def _log(name: str, by: str, applied: bool, summary: str, result: dict) -> dict:
    init()
    with store.connect() as con:
        con.execute("INSERT INTO automation_runs (name, at, by, applied, summary, result) VALUES (?,?,?,?,?,?)",
                    (name, datetime.now().isoformat(timespec="seconds"), by, int(applied), summary,
                     json.dumps(result, ensure_ascii=False, default=str)))
    security.audit(by, f"automation_{name}", None, {"applied": applied, "summary": summary})
    return result | {"summary": summary}


def runs(limit: int = 30) -> list[dict]:
    init()
    with store.connect() as con:
        return [dict(r) | {"result": json.loads(r["result"] or "{}")} for r in
                con.execute("SELECT * FROM automation_runs ORDER BY id DESC LIMIT ?", (limit,))]


# ------------------------------------------------------------------ 1. periodic re-check

def recheck(by: str = "system", apply: bool = False, today: date | None = None) -> dict:
    today = today or date.today()
    max_age = int(load_config()["tolerances"]["certificate_max_age_days"])
    stale_after = 45
    remind_after = 3
    queue = {q["case_id"]: q for q in security.queue()}
    items = []
    for c in store.list_cases():
        if c["case_id"] not in queue:
            continue                                      # only cases still open in the work queue
        r = store.latest_result(c["case_id"])
        if not r:
            continue
        claims = {(x["doc_type"], x["key"]): x["value"] for x in r["claims"]}
        open_reqs = [q for q in workflow.requests(c["case_id"]) if q["status"] == "open"]
        found = []
        issue = claims.get(("salary_certificate", "issue_date"))
        if issue and (today - date.fromisoformat(issue)).days > max_age:
            found.append(("salary_certificate", f"adeverința are {(today - date.fromisoformat(issue)).days} zile (limita {max_age})",
                          {"age": (today - date.fromisoformat(issue)).days, "max": max_age}))
        valid = claims.get(("id_record", "id_valid_until"))
        if valid and date.fromisoformat(valid) < today:
            found.append(("id_record", f"actul de identitate a expirat la {valid}", {"date": valid}))
        end = claims.get(("bank_statement", "period_end"))
        if end and (today - date.fromisoformat(end)).days > stale_after:
            found.append(("bank_statement", f"extrasul se oprește la {end}, acum {(today - date.fromisoformat(end)).days} zile", {"date": end}))
        reminders = [q for q in open_reqs if (today - date.fromisoformat(q["created_at"][:10])).days >= remind_after]
        docs_dir = Path(c["docs_dir"])
        newest = max((p.stat().st_mtime for p in docs_dir.glob("*.pdf")), default=0)
        stale_analysis = newest and datetime.fromtimestamp(newest).isoformat() > (c.get("last_run") or "")
        if not (found or reminders or stale_analysis):
            continue
        actions = []
        client = workflow.client_of(c["case_id"])
        for doc, why, fmt in found:
            kind, template = DOC_REQUEST[doc]
            already = any(kind == q["kind"] for q in open_reqs)
            actions.append({"type": "request", "doc": doc, "why": why, "message": template.format(**fmt),
                            "skipped": "există deja o cerere deschisă" if already else None, "to_portal": bool(client)})
        for q in reminders:
            actions.append({"type": "reminder", "req_id": q["req_id"], "why": f"cerere fără răspuns de {(today - date.fromisoformat(q['created_at'][:10])).days} zile",
                            "to_portal": bool(client)})
        if stale_analysis:
            actions.append({"type": "reanalyze", "why": "documente noi după ultima analiză"})
        if apply:
            for a in actions:
                if a["type"] == "request" and not a["skipped"]:
                    workflow.create_request(c["case_id"], DOC_REQUEST[a["doc"]][0], a["message"], [], "agent:recheck")
                elif a["type"] == "reminder" and client:
                    workflow.notify(client, c["case_id"], "reminder", "Te rugăm să ne trimiți documentul cerut, ca să putem continua verificarea.")
                elif a["type"] == "reanalyze":
                    workflow.start_job(c["case_id"], "reverificare periodică", "agent:recheck")
            if actions:
                workflow.notify_staff(c["case_id"], "recheck", f"Reverificare: {'; '.join(a['why'] for a in actions)[:200]}")
        items.append({"case_id": c["case_id"], "description": c["description"], "assignee": queue[c["case_id"]].get("assignee"), "actions": actions})
    n_req = sum(1 for i in items for a in i["actions"] if a["type"] == "request" and not a["skipped"])
    n_rem = sum(1 for i in items for a in i["actions"] if a["type"] == "reminder")
    summary = f"{len(items)} dosare de actualizat: {n_req} cereri noi, {n_rem} memento-uri" + (" (aplicat)" if apply else " (simulare)")
    return _log("recheck", by, apply, summary, {"date": today.isoformat(), "items": items, "checked": len(queue)})


# ------------------------------------------------------------------ 2. e-mail intake

def _cnp_index() -> dict[str, str]:
    """CNP and IBAN -> case, from the latest analyses (a statement carries the IBAN, not the CNP)."""
    idx = {}
    with store.connect() as con:
        for row in con.execute("""SELECT case_id, result_json FROM results r WHERE system='B3' AND created_at =
                                  (SELECT MAX(created_at) FROM results WHERE case_id=r.case_id AND system='B3')"""):
            for c in json.loads(row["result_json"])["claims"]:
                if c["key"] in ("cnp", "iban"):
                    idx.setdefault(c["value"].replace(" ", "").upper(), row["case_id"])
    return idx


def process_email(raw: bytes, by: str = "agent:email", apply: bool = True) -> dict:
    """File one e-mail: attachments go to the matching case, questions become case messages."""
    from casegraph.intake import preview
    msg = email.message_from_bytes(raw, policy=email.policy.default)
    sender, subject = str(msg.get("From", "")), str(msg.get("Subject", ""))
    body = msg.get_body(preferencelist=("plain",))
    text = body.get_content().strip() if body else ""
    atts = [(p.get_filename() or "document.pdf", p.get_payload(decode=True)) for p in msg.iter_attachments()
            if (p.get_content_type() == "application/pdf" or (p.get_filename() or "").lower().endswith(".pdf"))]
    known = {c["case_id"] for c in store.list_cases()}
    m = re.search(r"\b((?:s\d{2}|n\d{2}|f\d{2})-\d{2}-[mt]|up-[0-9a-f]{8})\b", f"{subject} {text}", re.I)
    case_id = m.group(1) if m and m.group(1) in known else None
    how = "ID-ul dosarului din subiect" if case_id else None
    docs = []
    if atts:
        rep = preview(atts)
        cnps = _cnp_index()
        for d in rep["documents"]:
            ids = [f["value"].replace(" ", "").upper() for f in d["fields"] if f["key"] in ("cnp", "iban") and f["valid"]]
            hit = next((cnps[i] for i in ids if i in cnps), None)
            docs.append({"file": d["file"], "type": d["doc_label"], "cnp_case": hit, "forensics": d["forensics"]})
        if not case_id:
            hits = Counter(x["cnp_case"] for x in docs if x["cnp_case"])
            if hits:
                case_id, _ = hits.most_common(1)[0]
                how = "CNP-ul sau IBAN-ul din document"
    result = {"from": sender, "subject": subject, "attachments": [d["file"] for d in docs] or [a[0] for a in atts],
              "documents": docs, "case_id": case_id, "matched_by": how, "filed": [], "message": None}
    if not case_id:
        result["status"] = "neidentificat: pus în lista de alocare manuală"
        return result
    if apply:
        from casegraph.api import _receive_document              # same path as a portal upload
        for name, data in atts:
            try:
                out = _receive_document(case_id, name, data, None, by, f"e-mail de la {sender}")
                result["filed"].append(out["file"])
            except Exception as e:                               # duplicates or invalid PDFs are reported, not fatal
                result["filed"].append(f"{name}: {getattr(e, 'detail', str(e))}")
        if text and not atts:
            from casegraph import client_assistant as ca
            ca.send_direct(case_id, by, f"e-mail · {sender}", f"{subject}\n{text}"[:2000], from_staff=False)
            result["message"] = "adăugat ca mesaj în dosar"
    result["status"] = "îndosariat" if apply else "ar fi îndosariat"
    return result


def run_inbox(by: str = "system", apply: bool = True) -> dict:
    INBOX.mkdir(parents=True, exist_ok=True)
    done = INBOX / "processed"
    out = []
    for f in sorted(INBOX.glob("*.eml")):
        r = process_email(f.read_bytes(), by="agent:email", apply=apply)
        r["file"] = f.name
        out.append(r)
        if apply:
            done.mkdir(exist_ok=True)
            shutil.move(str(f), done / f.name)
    filed = sum(1 for r in out if r.get("case_id"))
    summary = f"{len(out)} e-mailuri: {filed} îndosariate automat, {len(out) - filed} pentru alocare manuală"
    return _log("email", by, apply, summary, {"emails": out})


def demo_emails() -> list[str]:
    """Write a few realistic e-mails (fictitious demo data) into the inbox."""
    from email.message import EmailMessage
    INBOX.mkdir(parents=True, exist_ok=True)
    made = []
    s03 = store.get_case("s03-01-t")
    extra = Path(s03["extra_dir"] or "") / "07_bank_statement_complete.pdf"
    other = next(Path(store.get_case("s05-00-m")["docs_dir"]).glob("*payslip*.pdf"), None)
    specs = [("cristina.taranu@exemplu.ro", "Extrasul cerut", "Bună ziua, vă trimit extrasul complet. Mulțumesc!", [extra]),
             ("client.necunoscut@exemplu.ro", "fluturas", "Atașez fluturașul pe luna trecută.", [other] if other else []),
             ("cristina.taranu@exemplu.ro", "Întrebare dosar s03-01-t", "Bună ziua, mai aveți nevoie de ceva de la mine pentru dosar?", []),
             ("newsletter@magazin.ro", "Oferte de toamnă", "Reduceri de până la 50%!", [])]
    for i, (frm, subj, body, files) in enumerate(specs, start=1):
        m = EmailMessage()
        m["From"], m["To"], m["Subject"] = frm, "dosare@banca-demo.ro", subj
        m.set_content(body)
        for f in files:
            if f and f.exists():
                m.add_attachment(f.read_bytes(), maintype="application", subtype="pdf", filename=f.name)
        p = INBOX / f"demo_{i}.eml"
        p.write_bytes(bytes(m))
        made.append(p.name)
    return made


# ------------------------------------------------------------------ 3. daily report

def daily_report(day: date | None = None, by: str = "system", send: bool = False) -> dict:
    from casegraph import case_network, monitoring
    day = day or date.today()
    d0, d1 = day.isoformat(), (day + timedelta(days=1)).isoformat()
    with store.connect() as con:
        def q(sql, *a):
            try:
                return con.execute(sql, a).fetchall()
            except Exception:
                return []
        new_cases = q("SELECT case_id FROM cases WHERE created_at >= ? AND created_at < ?", d0, d1)
        analysed = q("SELECT case_id, routing FROM results WHERE system='B3' AND created_at >= ? AND created_at < ?", d0, d1)
        reqs = q("SELECT * FROM doc_requests WHERE created_at >= ? AND created_at < ?", d0, d1)
        recv = q("SELECT * FROM doc_requests WHERE fulfilled_at >= ? AND fulfilled_at < ?", d0, d1)
        waiting = q("SELECT case_id, created_at FROM doc_requests WHERE status='open'")
        msgs = q("SELECT role FROM portal_chat WHERE at >= ? AND at < ?", d0, d1)
    queue = security.queue()
    overdue = [x for x in queue if x["overdue"]]
    load = Counter(x["assignee"] or "neasignat" for x in queue)
    routing = Counter(r["routing"] for r in analysed)
    net = case_network.network()["stats"]
    mon = monitoring.report()
    long_wait = [w for w in waiting if (day - date.fromisoformat(w["created_at"][:10])).days >= 3]
    report = {
        "date": d0, "generated_at": datetime.now().isoformat(timespec="seconds"),
        "headline": {"new_cases": len(new_cases), "analyses": len(analysed), "cleared": routing.get("clear", 0),
                     "to_review": routing.get("human_review", 0), "requests_sent": len(reqs), "documents_received": len(recv),
                     "client_messages": sum(1 for m in msgs if m["role"] in ("client", "client_direct"))},
        "queue": {"open": len(queue), "overdue": len(overdue), "load": dict(load),
                  "overdue_cases": [{"case_id": x["case_id"], "assignee": x["assignee"], "due_at": x["due_at"]} for x in overdue[:10]]},
        "bottlenecks": ([f"{len(long_wait)} cereri către clienți fără răspuns de cel puțin 3 zile"] if long_wait else []) +
                       ([f"{load['neasignat']} dosare neasignate în coadă"] if load.get("neasignat") else []) +
                       [f"{a}: {n} dosare" for a, n in load.most_common() if a != "neasignat" and n > 1.5 * (len(queue) / max(len(load), 1))],
        "signals": {"edited_documents": 0, "network_unreviewed": net.get("unreviewed", 0), "linked_cases": net.get("linked_cases", 0),
                    "alerts": [a["title"] for a in mon["alerts"]]},
    }
    with store.connect() as con:
        rows = con.execute("""SELECT result_json FROM results r WHERE system='B3' AND created_at =
                              (SELECT MAX(created_at) FROM results WHERE case_id=r.case_id AND system='B3')""").fetchall()
    report["signals"]["edited_documents"] = sum(json.loads(r["result_json"]).get("report", {}).get("forensics", {}).get("level") == "high" for r in rows)
    h = report["headline"]
    summary = (f"{h['analyses']} analize, {h['cleared']} fără probleme, {h['to_review']} la analist; "
               f"{report['queue']['overdue']} peste termen; {h['documents_received']} documente primite")
    if send:
        from casegraph import integrations
        integrations.emit("report.daily", {"date": d0, "summary": summary, "headline": h, "queue": report["queue"]})
        with store.connect() as con:
            con.executescript(security.SCHEMA)
            sups = [r["username"] for r in con.execute("SELECT username FROM users WHERE role IN ('supervisor','admin') AND active=1")]
        for u in sups:
            workflow.notify(u, None, "daily_report", f"Raportul zilei {d0}: {summary}")
    if not send:                       # a preview on screen or as a PDF is a read: no run in the log, no audit entry
        return report | {"summary": summary}
    return _log("daily_report", by, send, summary, report)


def report_pdf(report: dict) -> bytes:
    import io

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from casegraph.services import _font
    f, fb = _font(), _font(bold=True)
    ss = getSampleStyleSheet()
    base = ParagraphStyle("b", parent=ss["Normal"], fontName=f, fontSize=10, leading=13)
    h1 = ParagraphStyle("h1", parent=base, fontName=fb, fontSize=18, leading=22, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=base, fontName=fb, fontSize=12, leading=15, spaceBefore=10, spaceAfter=4)
    h = report["headline"]
    rows = [["Dosare noi", h["new_cases"]], ["Analize", h["analyses"]], ["Fără probleme deschise", h["cleared"]],
            ["Trimise la analist", h["to_review"]], ["Cereri către clienți", h["requests_sent"]], ["Documente primite", h["documents_received"]],
            ["Mesaje de la clienți", h["client_messages"]], ["Dosare în coadă", report["queue"]["open"]], ["Peste termen", report["queue"]["overdue"]]]
    t = Table([[a, str(b)] for a, b in rows], colWidths=[260, 120])
    t.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), f), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cbd5e1")),
                           ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9"))]))
    story = [Paragraph(f"Raportul zilei · {report['date']}", h1), Paragraph("CaseGraph AI · verificarea dosarelor", base), Spacer(1, 8),
             t, Paragraph("Încărcarea echipei", h2)]
    story += [Paragraph(f"{a}: {n} dosare", base) for a, n in report["queue"]["load"].items()]
    story += [Paragraph("Unde se blochează munca", h2)] + [Paragraph("• " + b, base) for b in (report["bottlenecks"] or ["nimic deosebit"])]
    s = report["signals"]
    story += [Paragraph("Semnale", h2), Paragraph(f"Dosare cu documente editate: {s['edited_documents']} · dosare legate în rețea: "
                                                   f"{s['linked_cases']} (neverificate: {s['network_unreviewed']})", base)]
    story += [Paragraph("• " + a, base) for a in s["alerts"]]
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, title=f"Raportul zilei {report['date']}").build(story)
    return buf.getvalue()


# ------------------------------------------------------------------ scheduler

_started = False


def start_scheduler() -> None:
    """Once a day, at the configured hour: re-check open cases (applied) and send the daily report."""
    global _started
    if _started:
        return
    _started = True

    def loop():
        last = None
        while True:
            try:
                s = security.get_settings()
                on = int(s.get("automations.enabled", {}).get("value") or 0)
                hour = int(s.get("automations.daily_hour", {}).get("value") or 7)
                now = datetime.now()
                if on and now.hour == hour and last != now.date():
                    last = now.date()
                    recheck("planificator", apply=True)
                    run_inbox("planificator", apply=True)
                    daily_report(by="planificator", send=True)
            except Exception:
                pass
            time.sleep(60)

    threading.Thread(target=loop, daemon=True).start()
