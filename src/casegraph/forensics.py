"""Document forensics: signs that a PDF was edited after it was produced.

Signals (each with page and box, so the UI can point at the spot):
  high    covered_text      a filled box drawn over existing text, usually with new text on top.
                            The text under the box is still in the file and is recovered.
  high    overlapping_text  two different texts printed in the same place
  medium  font_outlier      an amount set in a font/size used nowhere else in the document,
                            while the other amounts share one font
  info    incremental_edit  the file was saved again after creation (extra %%EOF sections) and the
                            modification date is later than the creation date (common in real files)
  info    editor_producer   produced or last saved by a general PDF editor
  info    dates_differ      modification date later than creation date

These are integrity signals for an analyst, not a fraud score. Scanned pages (a full-page image with
an invisible OCR layer) are skipped for the text-layer checks, because their text is not printed.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pymupdf

from casegraph import store

EDITORS = ("ilovepdf", "smallpdf", "sejda", "pdfescape", "pdf-xchange", "foxit phantom", "foxit pdf editor",
           "nitro", "pdfelement", "wondershare", "pdffiller", "dochub", "inkscape", "pdf candy", "soda pdf",
           "libreoffice draw", "acrobat pro", "adobe acrobat 2", "adobe acrobat dc", "preview")
AMOUNT = re.compile(r"^[-+]?\d{1,3}(?:[.,\s]\d{3})*(?:[.,]\d{2})$|^[-+]?\d+[.,]\d{2}$")
CURRENCY = re.compile(r"\s*(?:RON|LEI|lei|EUR|USD|GBP|£|€)\.?$|^(?:RON|EUR|USD|GBP|£|€)\s*")
SEVERITY = {"high": 3, "medium": 2, "info": 1}
TITLE = {"covered_text": "Text acoperit de o casetă", "overlapping_text": "Texte suprapuse",
         "font_outlier": "Sumă scrisă cu alt font", "incremental_edit": "Fișier editat după creare",
         "editor_producer": "Salvat cu un editor PDF", "dates_differ": "Data modificării diferă de creare"}
FORENSICS_VERSION = "6"


def _pdf_date(s: str | None) -> datetime | None:
    m = re.match(r"D:(\d{14})", s or "")
    try:
        return datetime.strptime(m.group(1), "%Y%m%d%H%M%S") if m else None
    except ValueError:
        return None


def _area(r) -> float:
    return max(0.0, r[2] - r[0]) * max(0.0, r[3] - r[1])


def _inter(a, b) -> float:
    return _area((max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])))


def _is_light(color) -> bool:
    return color is not None and len(color) >= 3 and min(color[:3]) >= 0.93


def _scanned(page) -> bool:
    """A page whose content is one big image (scan or photo) with at most an OCR text layer."""
    area = page.rect.width * page.rect.height
    for info in page.get_image_info():
        if _area(info["bbox"]) > 0.6 * area:
            return True
    return False


def _spans(page) -> list[dict]:
    out = []
    for s in page.get_texttrace():
        text = "".join(chr(c[0]) for c in s["chars"]).strip()
        if not text or s["type"] == 3 or s["opacity"] == 0:     # invisible text is not printed
            continue
        horizontal = abs(s["dir"][0] - 1) < 0.01 and abs(s["dir"][1]) < 0.01
        out.append({"text": text, "bbox": tuple(s["bbox"]), "font": s["font"], "size": round(s["size"], 1),
                    "seqno": s["seqno"], "color": s["color"], "opacity": s["opacity"], "horizontal": horizontal,
                    "chars": [(chr(c[0]), tuple(c[3])) for c in s["chars"] if chr(c[0]).strip()]})
    return out


def analyse_pdf(path: Path, doc_type: str | None = None) -> dict:
    signals: list[dict] = []
    data = path.read_bytes()
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        meta = doc.metadata or {}
        created, modified = _pdf_date(meta.get("creationDate")), _pdf_date(meta.get("modDate"))
        eofs = data.count(b"%%EOF")
        producer = " ".join(x for x in (meta.get("producer"), meta.get("creator")) if x)
        number_fonts: Counter = Counter()
        amounts: list[tuple[int, dict]] = []
        all_fonts: Counter = Counter()
        scanned_pages = 0
        for pno, page in enumerate(doc, start=1):
            if _scanned(page):
                scanned_pages += 1
                continue
            spans = _spans(page)
            for s in spans:
                all_fonts[(s["font"], s["size"])] += 1
                if AMOUNT.match(CURRENCY.sub("", s["text"].replace("\u00a0", " ")).strip()):
                    number_fonts[(s["font"], s["size"])] += 1
                    amounts.append((pno, s))
            # covered text: a light filled box painted after a text span that it hides
            boxes = [d for d in page.get_drawings() if d.get("fill") is not None and _is_light(d["fill"])
                     and _area(d["rect"]) < 0.2 * page.rect.width * page.rect.height]
            for b in boxes:
                r = tuple(b["rect"])
                seq = b.get("seqno", 0)
                inside = lambda cb: r[0] <= (cb[0] + cb[2]) / 2 <= r[2] and r[1] <= (cb[1] + cb[3]) / 2 <= r[3]
                under = [(ch, cb) for x in spans if x["seqno"] < seq and x["horizontal"] and x["opacity"] >= 0.99
                         for ch, cb in x["chars"] if inside(cb)]
                if len(under) < 2:
                    continue
                over = [(ch, cb) for x in spans if x["seqno"] > seq for ch, cb in x["chars"] if inside(cb)]
                def join(cs):
                    out, prev = "", None
                    for ch, cb in sorted(cs, key=lambda t: (round(t[1][1]), t[1][0])):
                        if prev and (cb[0] - prev[2] > 0.12 * (cb[3] - cb[1]) or abs(cb[1] - prev[1]) > 2):
                            out += " "
                        out, prev = out + ch, cb
                    return out
                hidden, shown = join(under), join(over)
                signals.append({"kind": "covered_text", "severity": "high", "page": pno, "bbox": [round(v, 1) for v in r],
                                "detail": f"Sub casetă se află „{hidden[:80]}”" + (f", peste ea scrie „{shown[:80]}”." if shown else "."),
                                "hidden": hidden[:200], "shown": shown[:200]})
            # overlapping texts: different glyphs printed on top of each other (horizontal, opaque text only,
            # so watermarks and rotated stamps are ignored); compared glyph by glyph, not by span boxes
            solid = [x for x in spans if x["horizontal"] and x["opacity"] >= 0.99 and x["chars"]]
            for i, a in enumerate(solid):
                for b2 in solid[i + 1:]:
                    ov = _inter(a["bbox"], b2["bbox"])
                    if a["text"] == b2["text"] or ov <= 0.5 * min(_area(a["bbox"]), _area(b2["bbox"])) \
                            or ov <= 0.3 * max(_area(a["bbox"]), _area(b2["bbox"])):
                        continue                  # forged overprints are similar in size; a long line over a word is layout
                    if any(sum(ch in ".·_-…─━═│|+ " for ch in t) > 0.5 * len(t) for t in (a["text"], b2["text"])):
                        continue                  # a value written on a dotted or underlined blank of a form
                    if not 0.67 <= a["size"] / max(b2["size"], 0.1) <= 1.5:
                        continue
                    clash = sum(1 for ca, ra in a["chars"] for cb, rb in b2["chars"]
                                if ca != cb and _inter(ra, rb) > 0.5 * min(_area(ra), _area(rb)) > 0)
                    same = sum(1 for ca, ra in a["chars"] for cb, rb in b2["chars"]
                               if ca == cb and _inter(ra, rb) > 0.5 * min(_area(ra), _area(rb)) > 0)
                    if same >= 0.9 * min(len(a["chars"]), len(b2["chars"])):
                        continue                  # the same glyphs on top of each other: fake bold or shadow
                    if clash >= 2:
                        signals.append({"kind": "overlapping_text", "severity": "high", "page": pno,
                                        "bbox": [round(min(a["bbox"][0], b2["bbox"][0]), 1), round(min(a["bbox"][1], b2["bbox"][1]), 1),
                                                 round(max(a["bbox"][2], b2["bbox"][2]), 1), round(max(a["bbox"][3], b2["bbox"][3]), 1)],
                                        "detail": f"„{a['text'][:40]}” și „{b2['text'][:40]}” sunt tipărite unul peste altul ({clash} caractere suprapuse)."})
        # font outlier: an amount in a font family that appears nowhere else in the document
        fam = lambda f: f.split("+")[-1].split("-")[0].split(",")[0].lower()
        families = Counter()
        for (f, _), n in all_fonts.items():
            families[fam(f)] += n
        if sum(all_fonts.values()) >= 8:
            for pno, s in amounts:
                rest = number_fonts - Counter({(s["font"], s["size"]): 1})
                main = rest.most_common(1)[0][0] if rest else None
                if families[fam(s["font"])] == 1 and (main is None or fam(main[0]) != fam(s["font"])):
                    other = f"celelalte sume folosesc {main[0]} {main[1]}" if main and rest[main] >= 2 else "restul documentului folosește alte fonturi"
                    signals.append({"kind": "font_outlier", "severity": "medium", "page": pno, "bbox": [round(v, 1) for v in s["bbox"]],
                                    "detail": f"Suma „{s['text']}” e scrisă cu {s['font']} {s['size']}, font care nu mai apare nicăieri în document; {other}."})
        if eofs > 1 and created and modified and modified > created:
            signals.append({"kind": "incremental_edit", "severity": "info", "page": None, "bbox": None,
                            "detail": f"Fișierul conține {eofs} secțiuni salvate; ultima modificare {modified:%Y-%m-%d %H:%M}, creat {created:%Y-%m-%d %H:%M}."})
        elif created and modified and (modified - created).total_seconds() > 60:
            signals.append({"kind": "dates_differ", "severity": "info", "page": None, "bbox": None,
                            "detail": f"Creat {created:%Y-%m-%d %H:%M}, modificat {modified:%Y-%m-%d %H:%M}."})
        low = producer.lower()
        hit = next((e for e in EDITORS if e in low), None)
        if hit:
            signals.append({"kind": "editor_producer", "severity": "info", "page": None, "bbox": None,
                            "detail": f"Producător: {producer[:120]}."})
        pages = doc.page_count
    worst = max((SEVERITY[s["severity"]] for s in signals), default=0)
    level = {3: "high", 2: "medium", 1: "info", 0: "clean"}[worst]
    for s in signals:
        s["title"] = TITLE[s["kind"]]
    from casegraph.pdf_authenticity import inspect
    authenticity = inspect(path)
    authenticity['checked_at'] = datetime.now(timezone.utc).isoformat(timespec='seconds')
    for sig in authenticity['signature_check']['signatures']:
        if sig['status'] == 'invalid':
            signals.append({'kind': 'invalid_signature', 'severity': 'high', 'page': None, 'bbox': None,
                            'title': 'Semnătură electronică nevalidă sau modificări nepermise',
                            'detail': f"Câmp {sig['field']}: integritate={sig.get('intact')}, modificări={sig.get('modification')}. Verifică originalul și certificatul."})
    for code in authenticity['qr_check']['codes']:
        if code['status'] == 'mismatch':
            signals.append({'kind': 'qr_mismatch', 'severity': 'medium', 'page': code['page'], 'bbox': code['bbox'],
                            'title': 'Conținut QR diferit de textul documentului',
                            'detail': 'Valorile etichetate din codul QR diferă de cele citite pe pagină. Confirmă citirea și verifică documentul la emitent.'})
    worst = max((SEVERITY[s['severity']] for s in signals), default=0)
    level = {3: 'high', 2: 'medium', 1: 'info', 0: 'clean'}[worst]
    return {**authenticity, "file": path.name, "sha256": hashlib.sha256(data).hexdigest(), "pages": pages, "scanned_pages": scanned_pages,
            "producer": producer or None, "created": created.isoformat() if created else None,
            "modified": modified.isoformat() if modified else None, "eof_sections": eofs,
            "level": level, "signals": signals, "version": FORENSICS_VERSION}


# ------------------------------------------------------------------ cache per file fingerprint

SCHEMA = "CREATE TABLE IF NOT EXISTS forensics (sha256 TEXT, version TEXT, report TEXT, PRIMARY KEY (sha256, version));"


def analyse_cached(path: Path) -> dict:
    from casegraph.pdf_authenticity import cache_context
    version = FORENSICS_VERSION + "-" + cache_context()
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    with store.connect() as con:
        con.executescript(SCHEMA)
        row = con.execute("SELECT report FROM forensics WHERE sha256=? AND version=?", (sha, version)).fetchone()
    if row:
        rep = json.loads(row["report"])
        rep["file"] = path.name
        return rep
    rep = analyse_pdf(path)
    with store.connect() as con:
        con.execute("INSERT OR REPLACE INTO forensics VALUES (?,?,?)", (sha, version, json.dumps(rep, ensure_ascii=False)))
    return rep


ORIGINAL_REPORT = "forensics_original.json"     # written before anonymisation, next to docs/


def analyse_case(docs_dir: Path) -> dict:
    pre_path = docs_dir.parent / ORIGINAL_REPORT
    pre = json.loads(pre_path.read_text()) if pre_path.exists() else {}
    docs = []
    for p in sorted(docs_dir.glob("*.pdf")):
        if p.name in pre:                          # judged on the file as received, before anonymisation
            rep = dict(pre[p.name], file=p.name, judged_on="original")
            rep["sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
            docs.append(rep)
        else:
            docs.append(analyse_cached(p))
    worst = max((SEVERITY.get(d["level"], 0) for d in docs), default=0)
    return {"level": {3: "high", 2: "medium", 1: "info", 0: "clean"}[worst], "documents": docs,
            "counts": dict(Counter(s["severity"] for d in docs for s in d["signals"]))}


def _flag_instructions(res, docs_dir: Path) -> None:
    """Documents that give instructions to an AI: reported to the analyst, never followed. They are kept apart
    from the tampering signals (the text says nothing about whether the document was edited)."""
    from casegraph.injection import find
    hits = []
    for p in sorted(docs_dir.glob("*.pdf")):
        try:
            with pymupdf.open(p) as d:
                text = "\n".join(pg.get_text() for pg in d)
        except Exception:
            continue
        passage = find(text)
        if passage:
            hits.append({"file": p.name, "text": passage})
    if not hits:
        return
    res.report["ai_instructions"] = hits
    note = (f"Atenție: {hits[0]['file']} conține text care dă instrucțiuni unui sistem AI („{hits[0]['text'][:90]}…”). "
            "Textul nu a fost urmat: verdictul vine din verificările de conținut, iar rândul respectiv nu ajunge la AI.")
    if isinstance(res.report.get("summary_ro"), str):
        res.report["summary_ro"] = note + "\n" + res.report["summary_ro"]
    res.events.append({"t": res.events[-1]["t"] + 1 if res.events else 0, "agent": "forensics", "kind": "warn",
                       "text": f"Paza AI: {len(hits)} document(e) cu instrucțiuni către AI; textul a fost ignorat.", "data": {}})


def apply_to_result(res, docs_dir: Path):
    """A case with a high integrity signal never leaves as "clear": it goes to an analyst, and the
    report says why. Medium signals are reported without changing the routing."""
    rep = analyse_case(docs_dir)
    _flag_instructions(res, docs_dir)
    from casegraph.integrity import check_result, fingerprints
    res.report['integrity'] = check_result(res)
    res.report['document_fingerprints'] = []
    for d in res.documents:
        path = docs_dir / d.filename
        if path.is_file():
            res.report['document_fingerprints'].append({'doc_id': d.doc_id, **fingerprints(path)})
    needs_review = any(c.get('balance', {}).get('status') == 'review' or c.get('payroll', {}).get('status') == 'review'
                       for c in res.report['integrity']['documents'])
    if needs_review and res.routing == 'clear':
        res.routing = 'human_review'
        if isinstance(res.report.get('summary_ro'), str):
            res.report['summary_ro'] = 'Atenție: soldurile pe rând sau componentele salariale necesită verificare; vezi Criminalistică.\n' + res.report['summary_ro']
    high = [(d["file"], s) for d in rep["documents"] for s in d["signals"] if s["severity"] == "high"]
    medium = [(d["file"], s) for d in rep["documents"] for s in d["signals"] if s["severity"] == "medium"]
    res.report["forensics"] = {"level": rep["level"], "counts": rep["counts"],
                               "high": [f"{f}: {s['title']}. {s['detail']}" for f, s in high][:6],
                               "medium": [f"{f}: {s['title']}. {s['detail']}" for f, s in medium][:6]}
    if high:                                       # the summary must not call such a case "consistent"
        warn = ("Atenție: integritatea unui document necesită verificare (" + high[0][1]["title"].rstrip(".").lower() + " în " + high[0][0] +
                "). Valorile se potrivesc între documente, dar documentul editat nu poate fi folosit ca dovadă până nu e verificat cu originalul.")
        for k in ("summary_ro",):
            if isinstance(res.report.get(k), str):
                body = res.report[k].replace("Toate verificările executate sunt consistente. Decizia finală aparține operatorului.",
                                             "Verificările de conținut sunt consistente. Decizia finală aparține operatorului.")
                res.report[k] = warn + "\n" + body
    if high and res.routing == "clear":
        res.routing = "human_review"
        res.report["forensics"]["routing_changed"] = "clear → human_review"
        res.events.append({"t": res.events[-1]["t"] + 1 if res.events else 0, "agent": "forensics", "kind": "escalate",
                           "text": "Criminalistică: document editat după emitere; dosarul merge la analist.", "data": {}})
    return res
