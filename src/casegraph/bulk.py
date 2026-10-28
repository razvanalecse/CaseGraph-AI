"""A mixed pile of documents in, ready-to-work cases out.

The morning back-office job: a ZIP (or a drop of loose PDFs) with documents from several applicants, in
no particular order and with meaningless file names. Each file is classified and read, then files are
grouped per applicant by the identifiers they share:

  CNP (strongest) · IBAN · the applicant's name (case- and diacritics-insensitive, word order ignored)

Every group becomes a case: anonymised, analysed (rules, investigator, critic, forensics), with the
client requests written and the case put in the queue. Files that cannot be tied to anyone are listed,
not guessed. The case date is the most recent document date plus a week (the application is filed after
the last document is issued), never later than today; the operator can change it.
"""
from __future__ import annotations

import io
import json
import random
import re
import tempfile
import time
import zipfile
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from casegraph import romania as ro

REQUIRED = ["id_record", "employment_contract", "salary_certificate", "payslip", "bank_statement"]
DOC_RO = {"id_record": "Fișă de identificare", "employment_contract": "Contract de muncă", "salary_certificate": "Adeverință de venit",
          "payslip": "Fluturaș", "bank_statement": "Extras de cont", "addendum": "Act adițional",
          "payment_confirmation": "Dovadă de plată", "unknown": "Nerecunoscut"}
MAX_FILES = 120
MAX_PDF_BYTES = 15 * 1024 * 1024
MAX_ZIP_BYTES = 300 * 1024 * 1024   # everything unpacked from one archive


def unpack(uploads: list[tuple[str, bytes]], rejected: list | None = None) -> list[tuple[str, bytes]]:
    """Usable PDFs from the upload, opening ZIP archives (one level, PDFs only, size-capped). Files that
    cannot be used (damaged, password-protected, not a PDF, a damaged archive) go to `rejected` with the reason."""
    from casegraph.intake import pdf_problem
    out, total = [], 0
    rej = rejected if rejected is not None else []

    def take(name, blob):
        problem = pdf_problem(blob)
        if problem:
            rej.append({"file": name, "reason": problem})
        else:
            out.append((name, blob))

    for name, data in uploads:
        if data[:4] == b"PK\x03\x04":
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    for info in z.infolist():
                        base = Path(info.filename).name
                        if info.is_dir() or base.startswith(".") or not base.lower().endswith(".pdf"):
                            continue
                        if info.file_size > MAX_PDF_BYTES or total + info.file_size > MAX_ZIP_BYTES:
                            rej.append({"file": base, "reason": "prea mare"})
                            continue
                        try:
                            blob = z.read(info)
                        except Exception:
                            rej.append({"file": base, "reason": "nu poate fi extras din arhivă"})
                            continue
                        total += len(blob)
                        take(base, blob)
            except zipfile.BadZipFile:
                rej.append({"file": name, "reason": "arhiva ZIP este deteriorată"})
        elif data.startswith(b"%PDF"):
            take(name, data)
        else:
            rej.append({"file": name, "reason": "nu este PDF sau ZIP"})
    if len(out) > MAX_FILES:
        rej.extend({"file": n, "reason": f"peste limita de {MAX_FILES} fișiere"} for n, _ in out[MAX_FILES:])
    return out[:MAX_FILES]


def _name_key(name: str) -> str:
    return " ".join(sorted(w for w in re.sub(r"[^a-z ]", " ", ro.fold(name)).split() if len(w) > 1))


def read_pile(files: list[tuple[str, bytes]]) -> list[dict]:
    """Classify and read every file; keep the identifiers and dates needed for grouping."""
    from casegraph.extract.pdf_parser import extract_document
    docs = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, (name, data) in enumerate(files):
            p = Path(tmp) / f"{i:03d}.pdf"
            p.write_bytes(data)
            t0 = time.perf_counter()
            try:
                ex = extract_document("bulk", p)
            except Exception as e:
                docs.append({"i": i, "file": name, "doc_type": "unknown", "error": str(e)[:120], "keys": {}})
                continue
            c = {cl.key: cl.value for cl in ex.claims}
            person = c.get("person_name") or c.get("holder_name") or c.get("payer_name")
            dates = [c.get(k) for k in ("issue_date", "period_end", "value_date", "signing_date") if c.get(k)]
            docs.append({"i": i, "file": name, "doc_type": ex.doc_type, "pages": ex.document.pages,
                         "keys": {"cnp": c.get("cnp") if c.get("cnp") and ro.cnp_is_valid(c["cnp"]) else None,
                                  "iban": (c.get("iban") or c.get("payer_iban") or "").replace(" ", "") or None,
                                  "name": _name_key(person) if person else None},
                         "person": person, "dates": dates, "ms": round((time.perf_counter() - t0) * 1000, 1)})
    return docs


def group(docs: list[dict]) -> tuple[list[dict], list[dict]]:
    """Union documents that share a CNP, an IBAN or a (normalised) applicant name."""
    parent = list(range(len(docs)))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    by: dict[tuple, int] = {}
    for idx, d in enumerate(docs):
        for k in ("cnp", "iban", "name"):
            v = d["keys"].get(k)
            if v:
                if (k, v) in by:
                    parent[find(idx)] = find(by[(k, v)])
                else:
                    by[(k, v)] = idx
    buckets: dict[int, list[dict]] = {}
    for idx, d in enumerate(docs):
        if any(d["keys"].values()):
            buckets.setdefault(find(idx), []).append(d)
    loose = [d for d in docs if not any(d["keys"].values())]
    groups = []
    for members in buckets.values():
        names = Counter(d["person"].title() for d in members if d.get("person"))
        cnps = {d["keys"]["cnp"] for d in members if d["keys"].get("cnp")}
        types = Counter(d["doc_type"] for d in members)
        all_dates = sorted(x for d in members for x in d["dates"])
        latest = date.fromisoformat(all_dates[-1]) if all_dates else date.today()
        how = "CNP" if cnps else "IBAN" if any(d["keys"].get("iban") for d in members) else "nume"
        groups.append({
            "applicant": names.most_common(1)[0][0] if names else "Solicitant necunoscut",
            "cnp_masked": (next(iter(cnps))[:1] + "••••••••" + next(iter(cnps))[-4:]) if len(cnps) == 1 else None,
            "conflict": len(cnps) > 1,                 # two valid CNPs in one group: an analyst must look
            "linked_by": how,
            "documents": sorted(({"file": d["file"], "type": d["doc_type"], "type_ro": DOC_RO.get(d["doc_type"], d["doc_type"])} for d in members),
                                key=lambda x: REQUIRED.index(x["type"]) if x["type"] in REQUIRED else 99),
            "missing": [DOC_RO[t] for t in REQUIRED if t not in types],
            "duplicates": [DOC_RO.get(t, t) for t, n in types.items() if n > 1 and t != "unknown"],
            "case_date": min(latest + timedelta(days=7), date.today()).isoformat(),
            "_files": [d["i"] for d in members],
        })
    groups.sort(key=lambda g: g["applicant"])
    return groups, [{"file": d["file"], "type_ro": DOC_RO.get(d["doc_type"], d["doc_type"])} for d in loose]


def demo_pile(n_cases: int = 6, seed: int = 7) -> bytes:
    """A shuffled ZIP of fictitious demo documents from several applicants, renamed like scanner output."""
    from casegraph.config import ROOT
    rnd = random.Random(seed)
    pool = ["data/synthetic/dev/s01-00-m", "data/synthetic/dev/s03-00-m", "data/synthetic/dev/s07-00-m",
            "data/synthetic/dev/s02-00-m", "data/synthetic/forensics/f01-00-m", "data/synthetic/dev/s06-00-m",
            "data/synthetic/dev/s12-00-m", "data/synthetic/dev/s09-00-m"]
    files = []
    for d in pool[:n_cases]:
        for p in sorted((ROOT / d / "docs").glob("*.pdf")):
            files.append(p.read_bytes())
    rnd.shuffle(files)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for i, data in enumerate(files, start=1):
            z.writestr(f"scan_{20261027:d}_{i:03d}.pdf", data)
    return buf.getvalue()


def file_cases(files: list[tuple[str, bytes]], groups: list[dict], by: str, anonymize: bool = True) -> list[dict]:
    """Create, analyse and queue one case per group."""
    from casegraph import forensics, security, store
    from casegraph.pipeline import Options, run_case
    out = []
    for g in groups:
        payload = [files[i] for i in g["_files"]]
        cid, _ = store.create_upload_case(payload, date.fromisoformat(g["case_date"]), anonymize, [g["applicant"]],
                                          f"Din teancul amestecat: {g['applicant']}, {len(payload)} documente")
        c = store.get_case(cid)
        docs = Path(c["docs_dir"])
        t0 = time.perf_counter()                       # analysis time only (anonymisation is not part of it)
        res = run_case(cid, docs, date.fromisoformat(g["case_date"]), Options(system="B3"))
        forensics.apply_to_result(res, docs)
        ms = (time.perf_counter() - t0) * 1000
        store.save_result(cid, "B3", res.model_dump_json(), res.routing, ms)
        security.assign_on_result(cid, res.routing)
        open_q = sum(f.status.value in ("contradicted", "insufficient_evidence") for f in res.findings)
        out.append({"case_id": cid, "applicant": g["applicant"], "documents": len(payload), "routing": res.routing,
                    "open": open_q, "forensics": (res.report or {}).get("forensics", {}).get("level"),
                    "requests": len([a for a in res.actions if a.customer_contact]), "ms": round(ms)})
    security.audit(by, "bulk_intake", None, {"cases": [o["case_id"] for o in out], "files": len(files)})
    return out


def strip(groups: list[dict]) -> list[dict]:
    return [{k: v for k, v in g.items() if not k.startswith("_")} for g in groups]


def as_json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False)
