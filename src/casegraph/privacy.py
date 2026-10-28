"""GDPR: right to erasure (art. 17) and storage limitation (art. 5(1)(e)).

erase_case removes every stored trace of a case (analyses, reviews, notes, requests, jobs,
notifications, queue entry, client link, forensic cache, document files) and returns an erasure
certificate. The certificate keeps only what proves the erasure happened: the case id, counts per table,
the SHA-256 fingerprints of the deleted files (not their content), who erased it and why, and the audit
entry that records it, chained to the rest of the audit trail.

The audit trail itself is not rewritten: its entries reference the case id and actions, never document
content, and deleting them would break the tamper-evident chain.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime, timedelta
from pathlib import Path

from casegraph import security, store

SCHEMA = """CREATE TABLE IF NOT EXISTS erasures (certificate_id TEXT PRIMARY KEY, case_id TEXT, erased_at TEXT,
  erased_by TEXT, reason TEXT, certificate TEXT);"""
TABLES = [("results", "case_id"), ("reviews", "case_id"), ("notes", "case_id"), ("doc_requests", "case_id"),
          ("jobs", "case_id"), ("notifications", "case_id"), ("assignments", "case_id"), ("client_cases", "case_id")]


def init() -> None:
    with store.connect() as con:
        con.executescript(SCHEMA)


def erase_case(case_id: str, by: str, reason: str) -> dict:
    init()
    if not reason.strip():
        raise ValueError("motivul ștergerii e obligatoriu")
    c = store.get_case(case_id)
    folders = {Path(c["docs_dir"])}
    if c.get("extra_dir"):
        folders.add(Path(c["extra_dir"]))
    working = store.UPLOADS / case_id
    owned = c["source"] in ("upload", "real") or working.exists()
    files = sorted({p for f in folders | {working} if f.exists() for p in f.rglob("*.pdf")})
    fingerprints = [{"file": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]
    counts = {}
    with store.connect() as con:
        for table, col in TABLES:
            try:
                counts[table] = con.execute(f"DELETE FROM {table} WHERE {col}=?", (case_id,)).rowcount
            except Exception:
                counts[table] = 0                      # table not created on this install
        try:
            counts["forensics"] = sum(con.execute("DELETE FROM forensics WHERE sha256=?", (f["sha256"],)).rowcount for f in fingerprints)
        except Exception:
            counts["forensics"] = 0
        if c["source"] != "synthetic":
            counts["cases"] = con.execute("DELETE FROM cases WHERE case_id=?", (case_id,)).rowcount
    deleted_files = 0
    if working.exists():
        deleted_files += sum(1 for _ in working.rglob("*.pdf"))
        shutil.rmtree(working, ignore_errors=True)
    if c["source"] in ("upload", "real"):
        for f in folders:
            root = f.parent if f.name in ("docs", "extra") else f
            if root.exists() and store.DATA in root.parents:
                deleted_files += sum(1 for _ in root.rglob("*.pdf"))
                shutil.rmtree(root, ignore_errors=True)
    elif c["source"] == "synthetic":
        store.reset_case(case_id)                      # generated test data stays; the working copy is gone
    cert_id = "ER-" + hashlib.sha256(f"{case_id}{datetime.now().isoformat()}".encode()).hexdigest()[:12].upper()
    security.audit(by, "gdpr_erasure", case_id, {"certificate": cert_id, "reason": reason[:200], "files": deleted_files})
    chain = security.verify_chain()
    cert = {"certificate_id": cert_id, "case_id": case_id, "erased_at": datetime.now().isoformat(timespec="seconds"),
            "erased_by": by, "reason": reason.strip()[:500], "source": c["source"], "records_deleted": counts,
            "files_deleted": deleted_files, "document_fingerprints": fingerprints,
            "audit": {"entries": chain["entries"], "head": chain.get("head"), "chain_ok": chain["ok"]},
            "kept": "Jurnalul de audit păstrează doar identificatorul dosarului și acțiunile, nu conținutul documentelor.",
            "dataset_note": "Dosar din setul de test generat: fișierele generate rămân, copia de lucru și analizele au fost șterse."
            if c["source"] == "synthetic" else None}
    with store.connect() as con:
        con.execute("INSERT INTO erasures VALUES (?,?,?,?,?,?)", (cert_id, case_id, cert["erased_at"], by, cert["reason"],
                                                                 json.dumps(cert, ensure_ascii=False)))
    return cert


def erasures(limit: int = 50) -> list[dict]:
    init()
    with store.connect() as con:
        return [json.loads(r["certificate"]) for r in con.execute("SELECT certificate FROM erasures ORDER BY erased_at DESC LIMIT ?", (limit,))]


def retention_days() -> int:
    return int(security.get_settings().get("retention.days", {}).get("value") or 0)


def expired(days: int | None = None) -> list[dict]:
    """Uploaded or real cases with no activity for longer than the retention period (0 = off)."""
    days = retention_days() if days is None else days
    if days <= 0:
        return []
    limit = (datetime.now() - timedelta(days=days)).isoformat()
    out = []
    for c in store.list_cases():
        if c["source"] not in ("upload", "real"):
            continue
        last = max(x for x in (c.get("last_run"), c.get("created_at")) if x)
        if last < limit:
            out.append({"case_id": c["case_id"], "description": c["description"], "last_activity": last})
    return out


def purge(by: str, dry_run: bool = True) -> dict:
    cands = expired()
    if dry_run:
        return {"dry_run": True, "would_erase": cands, "retention_days": retention_days()}
    certs = [erase_case(c["case_id"], by, f"retenție expirată ({retention_days()} zile)") for c in cands]
    return {"dry_run": False, "erased": [c["certificate_id"] for c in certs], "retention_days": retention_days()}


def certificate_pdf(cert: dict) -> bytes:
    import io

    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

    from casegraph.services import _font
    font = _font()
    buf = io.BytesIO()
    ss = getSampleStyleSheet()
    for st in ss.byName.values():
        st.fontName = font
    doc = SimpleDocTemplate(buf, pagesize=A4, title=f"Certificat de ștergere {cert['certificate_id']}")
    rows = [["Certificat", cert["certificate_id"]], ["Dosar", cert["case_id"]], ["Data", cert["erased_at"]],
            ["Șters de", cert["erased_by"]], ["Motiv", cert["reason"]], ["Fișiere șterse", str(cert["files_deleted"])],
            ["Înregistrări șterse", ", ".join(f"{k}: {v}" for k, v in cert["records_deleted"].items() if v)],
            ["Jurnal de audit", f"{'intact' if cert['audit']['chain_ok'] else 'RUPT'} · {cert['audit']['entries']} înregistrări · capăt {cert['audit']['head']}"]]
    story = [Paragraph("Certificat de ștergere a datelor (GDPR art. 17)", ss["Title"]), Spacer(1, 12),
             Table(rows, colWidths=[130, 360], style=[("FONTNAME", (0, 0), (-1, -1), font), ("FONTSIZE", (0, 0), (-1, -1), 9),
                                                     ("VALIGN", (0, 0), (-1, -1), "TOP")]), Spacer(1, 12),
             Paragraph("Amprentele SHA-256 ale documentelor șterse (permit verificarea, nu reconstituirea conținutului):", ss["Normal"])]
    story += [Paragraph(f"{f['file']}: {f['sha256']}", ss["Code"]) for f in cert["document_fingerprints"]]
    story += [Spacer(1, 12), Paragraph(cert["kept"], ss["Normal"])]
    if cert.get("dataset_note"):
        story.append(Paragraph(cert["dataset_note"], ss["Normal"]))
    doc.build(story)
    return buf.getvalue()


# ------------------------------------------------------------------ external AI gate

MARKER = "privacy.json"          # next to docs/: {"anonymized": bool, "fictitious": bool}


def mark(case_dir: Path, anonymized: bool, fictitious: bool = False) -> None:
    (case_dir / MARKER).write_text(json.dumps({"anonymized": anonymized, "fictitious": fictitious,
                                               "at": datetime.now().isoformat(timespec="seconds")}))


def data_status(case: dict) -> str:
    """"anonimizat", "fictiv" or "original". Demo datasets are fictitious; data/real holds anonymised copies
    only; an uploaded case says what it is in its marker (older uploads: from the description)."""
    if case.get("source") != "upload":
        return "anonimizat" if case.get("source") == "real" or "/data/real/" in str(case.get("docs_dir", "")) else "fictiv"
    m = Path(case["docs_dir"]).parent / MARKER
    if m.exists():
        d = json.loads(m.read_text())
        return "anonimizat" if d.get("anonymized") else "fictiv" if d.get("fictitious") else "original"
    return "anonimizat" if "(anonimizat)" in (case.get("description") or "") else "original"


def llm_allowed(case: dict) -> tuple[bool, str]:
    """External AI only ever sees anonymised or fictitious documents."""
    st = data_status(case)
    if st == "original":
        return False, ("Dosarul conține documente neanonimizate, așa că nu poate fi trimis la AI-ul extern. "
                       "Analiza gratuită, locală, funcționează normal; pentru AI, încarcă din nou dosarul cu anonimizarea pornită.")
    return True, st
