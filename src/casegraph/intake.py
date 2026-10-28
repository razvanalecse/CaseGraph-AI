"""Intake preview: what a set of PDFs contains, before a case is created.

For each file: document type, the key identifiers and amounts with checksum validation, scan/OCR
use and forensic level. Across files: duplicates, missing document types, and whether the person,
CNP, employer and account agree. Files are processed in a temporary directory that is deleted
afterwards; nothing is stored.
"""
from __future__ import annotations

import hashlib
import shutil
import tempfile
from pathlib import Path

from casegraph import romania as ro
from casegraph.extract.pdf_parser import extract_document
from casegraph.forensics import analyse_pdf
from casegraph.plan import REQUIRED_DOCS
from casegraph.workflow import DOC_RO

SHOW = {"person_name": "Nume", "cnp": "CNP", "employer_name": "Angajator", "employer_cui": "CUI angajator",
        "iban": "IBAN", "net": "Salariu net", "gross": "Salariu brut", "declared_income": "Venit declarat",
        "pay_month": "Luna", "reference_month": "Luna de referință", "issue_date": "Emis la",
        "period_start": "Perioadă de la", "period_end": "Perioadă până la", "start_date": "Angajat din",
        "amount": "Sumă transferată", "value_date": "Data valutei", "payer_name": "Expeditor", "payee_name": "Beneficiar",
        "status": "Stare", "payee_iban": "IBAN beneficiar"}
CHECKS = {"cnp": ro.cnp_is_valid, "employer_cui": lambda v: ro.cui_is_valid(ro.normalize_cui(v)),
          "iban": lambda v: ro.iban_is_valid(v.replace(" ", "").upper()),
          "payee_iban": lambda v: ro.iban_is_valid(v.replace(" ", "").upper())}


MAX_BYTES = 15 * 1024 * 1024
MAX_PAGES = 30


def pdf_problem(data: bytes) -> str | None:
    """Why an uploaded file cannot be taken as a document, in Romanian; None when it is a usable PDF."""
    import pymupdf
    if not data.startswith(b"%PDF"):
        return "nu este un fișier PDF"
    if len(data) > MAX_BYTES:
        return "depășește 15 MB"
    try:
        with pymupdf.open(stream=data, filetype="pdf") as d:
            if d.needs_pass:
                return "este protejat cu parolă; trimite-l fără parolă"
            if not 1 <= d.page_count <= MAX_PAGES:
                return f"are {d.page_count} pagini (acceptăm între 1 și {MAX_PAGES})"
            for i in range(d.page_count):        # a damaged file can open and still fail on its pages
                d.load_page(i).get_text("text")
    except Exception:
        return "este deteriorat și nu poate fi citit"
    return None


def _thumb(path: Path) -> str | None:
    """First page as a small JPEG data URL, so the operator recognises the document at a glance."""
    import base64

    import pymupdf
    try:
        with pymupdf.open(path) as d:
            pix = d[0].get_pixmap(dpi=36)
            return "data:image/jpeg;base64," + base64.b64encode(pix.tobytes("jpeg", jpg_quality=70)).decode()
    except Exception:
        return None


def preview(files: list[tuple[str, bytes]]) -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="cg-intake-"))
    try:
        docs, seen = [], {}
        for i, (name, data) in enumerate(files, start=1):
            safe = "".join(ch for ch in Path(name).stem if ch.isalnum() or ch in "_-")[:40] or f"doc{i}"
            path = tmp / f"{i:02d}_{safe}.pdf"
            path.write_bytes(data)
            sha = hashlib.sha256(data).hexdigest()
            entry = {"file": name, "size_kb": round(len(data) / 1024), "sha256": sha, "duplicate_of": seen.get(sha)}
            seen.setdefault(sha, name)
            try:
                ex = extract_document("intake", path)
                fo = analyse_pdf(path)
                entry["thumb"] = _thumb(path)
                fields = []
                for c in ex.claims:
                    if c.key in SHOW:
                        ok = CHECKS[c.key](c.value) if c.key in CHECKS else None
                        fields.append({"key": c.key, "label": SHOW[c.key], "value": c.value, "currency": c.currency, "valid": ok})
                entry.update(doc_type=ex.doc_type, doc_label=DOC_RO.get(ex.doc_type, "Document nerecunoscut"),
                             pages=ex.document.pages, ocr_pages=ex.ocr_pages, fields=fields,
                             transactions=len(ex.transactions), forensics=fo["level"],
                             forensic_signals=[f"{s['title']}: {s['detail']}" for s in fo["signals"] if s["severity"] != "info"][:3])
            except Exception as e:                    # unreadable or unsupported file: say so, keep going
                entry.update(doc_type="unknown", doc_label="Nu poate fi citit", error=str(e)[:160], fields=[], forensics="clean")
            docs.append(entry)

        def values(key):
            out = {}
            for d in docs:
                for f in d["fields"]:
                    if f["key"] == key:
                        # names: same words in any order ("STOICA ELENA" = "Elena Stoica")
                        v = " ".join(sorted(ro.fold(f["value"]).split())) if key in ("person_name", "employer_name") \
                            else f["value"].replace(" ", "").upper()
                        out.setdefault(v, {"value": f["value"], "files": []})["files"].append(d["file"])
            return list(out.values())

        consistency = []
        for key, label in (("person_name", "Numele solicitantului"), ("cnp", "CNP"), ("employer_cui", "CUI angajator"), ("iban", "IBAN")):
            vals = values(key)
            if vals:
                consistency.append({"key": key, "label": label, "agree": len(vals) == 1, "values": vals})
        types = {d["doc_type"] for d in docs}
        missing = [label for t, label in REQUIRED_DOCS.items() if t not in types]
        problems = []
        if missing:
            problems.append(f"Lipsesc: {', '.join(missing)}.")
        problems += [f"„{c['label']}” diferă între documente." for c in consistency if not c["agree"]]
        problems += [f"{d['file']} e identic cu {d['duplicate_of']}." for d in docs if d.get("duplicate_of")]
        problems += [f"{d['file']}: {d['doc_label'].lower()}." for d in docs if d["doc_type"] == "unknown"]
        invalid = [f"{d['file']}: {f['label']} cu cifră de control greșită ({f['value']})." for d in docs for f in d["fields"] if f["valid"] is False]
        problems += invalid
        flagged = [d["file"] for d in docs if d["forensics"] == "high"]
        if flagged:
            problems.append(f"Semne de editare a conținutului în: {', '.join(flagged)}.")
        ready = not missing and not flagged and all(c["agree"] for c in consistency)
        return {"documents": docs, "missing": missing, "consistency": consistency, "problems": problems,
                "ready": ready, "present": sorted(DOC_RO.get(t, t) for t in types if t != "unknown")}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
