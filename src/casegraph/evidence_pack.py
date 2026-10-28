"""The evidence dossier: a PDF in which every number of the report links to the piece of the original document
it was read from.

Page 1 lists the key values and the checks; every value and every cited piece of evidence carries a link
(E1, E2, ...) to an exhibit: the region of the original page cropped around the value, with the value
highlighted, its page and position, the text the parser read, and the document's SHA-256. A file that changed
after the analysis is refused: the exhibits would no longer show what the analysis read.
"""
from __future__ import annotations

import hashlib
import io
from datetime import datetime
from pathlib import Path

from casegraph.models import CaseResult, Claim, SourceSpan, Transaction
from casegraph.services import DOC_TYPE_RO, ROUTE_COLOR, STATUS_COLOR, _font

KEY_FIELDS = ["person_name", "cnp", "employer_name", "employer_cui", "employment_start", "declared_income", "gross", "net",
              "pay_month", "iban", "opening_balance", "closing_balance"]
FIELD_RO = {"person_name": "Nume și prenume", "cnp": "CNP", "employer_name": "Angajator", "employer_cui": "CUI angajator",
            "employment_start": "Data angajării", "employment_end": "Data încetării", "declared_income": "Venit declarat",
            "gross": "Salariu brut", "net": "Salariu net", "pay_month": "Luna de plată", "iban": "IBAN",
            "opening_balance": "Sold inițial", "closing_balance": "Sold final", "period_start": "Început perioadă", "period_end": "Sfârșit perioadă", "issue_date": "Data emiterii",
            "id_valid_until": "Act valabil până la", "reference_month": "Luna de referință", "birth_date": "Data nașterii",
            "holder_name": "Titular cont", "fx_rate": "Curs valutar", "bonus": "Primă", "signing_date": "Data semnării"}
STATUS_RO = {"consistent": "în regulă", "explained": "explicat", "contradicted": "contrazis", "insufficient_evidence": "dovezi insuficiente"}
ROUTE_RO = {"clear": "Fără probleme deschise", "request_evidence": "Cere documente", "human_review": "Revizuire umană"}


class DocumentChanged(Exception):
    pass


def _crop(path: Path, span: SourceSpan, pad: float = 26) -> tuple[bytes, float, float]:
    import pymupdf
    with pymupdf.open(path) as doc:
        pg = doc[span.page - 1]
        x0, y0, x1, y1 = span.bbox
        clip = pymupdf.Rect(max(0, x0 - pad * 3), max(0, y0 - pad), min(pg.rect.width, x1 + pad * 3), min(pg.rect.height, y1 + pad))
        shape = pg.new_shape()
        shape.draw_rect(pymupdf.Rect(x0, y0, x1, y1) + (-2, -1.5, 2, 1.5))
        shape.finish(color=(0.36, 0.42, 1), fill=(0.36, 0.42, 1), fill_opacity=0.16, width=1.2)
        shape.commit()
        pix = pg.get_pixmap(dpi=150, clip=clip)
        return pix.tobytes("png"), clip.width, clip.height


def _exhibits(r: CaseResult) -> tuple[list[dict], dict[str, str], dict[str, list[str]]]:
    """Every claim worth showing (key fields + everything a finding cites), in document order, numbered E1..En."""
    by_key = {(c.doc_type, c.key): c for c in r.claims}
    tx_by_key = {t.evidence_key: t for t in r.transactions}
    wanted: list[Claim | Transaction] = [c for c in r.claims if c.key in KEY_FIELDS]
    cited: dict[str, list[object]] = {}
    for f in r.findings:
        items = [c for c in r.claims if c.claim_id in f.rule_result.claim_ids]
        for ev in f.evidence:
            parts = ev.split(".")
            if ev in tx_by_key:
                items.append(tx_by_key[ev])
            elif (parts[0], ".".join(parts[1:])) in by_key:
                items.append(by_key[(parts[0], ".".join(parts[1:]))])
        cited[f.finding_id] = items
        wanted += items
    order = {d.doc_id: i for i, d in enumerate(r.documents)}
    seen, uniq = set(), []
    for x in wanted:
        key = x.claim_id if isinstance(x, Claim) else x.tx_id
        span = x.sources[0] if isinstance(x, Claim) else x.source
        if key in seen or span is None:
            continue
        seen.add(key)
        uniq.append((x, span))
    uniq.sort(key=lambda p: (order.get(p[1].doc_id, 99), p[1].page, p[1].bbox[1], p[1].bbox[0]))
    exhibits, ref = [], {}
    for i, (x, span) in enumerate(uniq, start=1):
        eid = f"E{i}"
        if isinstance(x, Claim):
            ref[x.claim_id] = eid
            label = FIELD_RO.get(x.key, x.key.replace("_", " "))
            value = x.value + (f" {x.currency}" if x.currency else "")
            extractor = x.extractor
        else:
            ref[x.tx_id] = eid
            label = f"Tranzacție {x.booked_on.isoformat()}"
            value = f"{x.amount} {x.currency} · {x.counterparty}"
            extractor = "parser"
        exhibits.append({"id": eid, "label": label, "value": value, "span": span, "extractor": extractor})
    finding_refs = {fid: sorted({ref[(x.claim_id if isinstance(x, Claim) else x.tx_id)] for x in items
                                 if (x.claim_id if isinstance(x, Claim) else x.tx_id) in ref}, key=lambda e: int(e[1:]))
                    for fid, items in cited.items()}
    return exhibits, ref, finding_refs


def evidence_pdf(r: CaseResult, case: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import CondPageBreak, Image, KeepTogether, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    docs_dir = Path(case["docs_dir"])
    files = {}
    for d in r.documents:
        p = docs_dir / f"{d.doc_id}.pdf"
        if not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != d.sha256:
            raise DocumentChanged(f"{d.filename} lipsește sau s-a modificat după analiză. Reanalizează dosarul.")
        files[d.doc_id] = (p, d)

    exhibits, ref, finding_refs = _exhibits(r)
    reg, bold = _font(), _font(bold=True)
    if reg == "AR":                                           # so that <b> picks the bold diacritics font
        from reportlab.pdfbase.pdfmetrics import registerFontFamily
        registerFontFamily("AR", normal="AR", bold="ARB", italic="AR", boldItalic="ARB")
    ink, muted, line, link = colors.HexColor("#111833"), colors.HexColor("#64748b"), colors.HexColor("#d7dce6"), "#2556e0"
    base = ParagraphStyle("b", fontName=reg, fontSize=8.6, leading=11.4, textColor=colors.HexColor("#1e293b"))
    h1 = ParagraphStyle("h1", parent=base, fontName=bold, fontSize=17, leading=21, textColor=ink)
    h2 = ParagraphStyle("h2", parent=base, fontName=bold, fontSize=10.5, leading=13, spaceBefore=10, spaceAfter=5, textColor=ink)
    small = ParagraphStyle("s", parent=base, fontSize=7.3, leading=9.2, textColor=muted)
    esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    P = lambda t, st=base: Paragraph(t, st)
    L = lambda eid: f'<a href="#{eid}" color="{link}"><u>{eid}</u></a>'
    W = A4[0] - 32 * mm
    generated = datetime.now()

    def frame(canvas, doc_):
        canvas.saveState()
        w, h = A4
        canvas.setFont(bold, 8.5)
        canvas.setFillColor(ink)
        canvas.drawString(16 * mm, h - 12 * mm, "CaseGraph AI · Dosar cu dovezi")
        canvas.setFont(reg, 7)
        canvas.setFillColor(muted)
        canvas.drawRightString(w - 16 * mm, h - 12 * mm, f"dosar {r.case_id} · generat {generated:%d.%m.%Y %H:%M}")
        canvas.setStrokeColor(line)
        canvas.line(16 * mm, h - 14.5 * mm, w - 16 * mm, h - 14.5 * mm)
        canvas.drawString(16 * mm, 9 * mm, "Fiecare trimitere E1, E2, ... duce la decupajul din documentul original. Document intern · confidențial.")
        canvas.drawRightString(w - 16 * mm, 9 * mm, f"Pagina {doc_.page}")
        canvas.restoreState()

    def table(rows, widths):
        t = Table(rows, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("FONTNAME", (0, 0), (-1, -1), reg), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("LINEBELOW", (0, 0), (-1, -1), 0.3, line), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef1f7")),
                               ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5)]))
        return t

    hd = lambda t: P(f"<b>{t}</b>", small)
    story = [P(f'<a name="top"/>Dosar cu dovezi · {esc(r.case_id)}', h1),
             P(f'Traseu propus: <font color="{ROUTE_COLOR[r.routing]}"><b>{ROUTE_RO[r.routing]}</b></font>. '
               f'{len(r.documents)} documente, {len(exhibits)} dovezi decupate. Propunerea e pentru analist; decizia de credit rămâne la om.', base),
             Spacer(1, 4)]

    key_rows = [[hd("Valoare"), hd("Citit"), hd("Document, pagina"), hd("Dovada")]]
    for c in sorted((c for c in r.claims if c.key in KEY_FIELDS and c.claim_id in ref), key=lambda c: (KEY_FIELDS.index(c.key), c.doc_id)):
        key_rows.append([P(esc(FIELD_RO.get(c.key, c.key))), P(f"<b>{esc(c.value)}</b>" + (f" {c.currency}" if c.currency else "")),
                         P(f"{esc(DOC_TYPE_RO.get(c.doc_type, c.doc_type))}, p. {c.sources[0].page}"), P(L(ref[c.claim_id]))])
    story += [P("Valorile cheie", h2), table(key_rows, [W * .22, W * .33, W * .33, W * .12])]

    f_rows = [[hd("Regula"), hd("Stare"), hd("Constatare"), hd("Dovezi")]]
    for f in r.findings:
        refs = finding_refs.get(f.finding_id, [])
        f_rows.append([P(f"<b>{f.rule_id}</b>"), P(f'<font color="{STATUS_COLOR[f.status.value]}"><b>{STATUS_RO[f.status.value]}</b></font>'),
                       P(esc(f.summary)), P(", ".join(L(e) for e in refs) or "—")])
    story += [P("Verificările", h2), table(f_rows, [W * .09, W * .17, W * .52, W * .22])]

    from casegraph.forensics import analyse_case
    signals = [{"id": f"F{i}", "file": d["file"], **x} for i, (d, x) in enumerate(
        ((d, x) for d in analyse_case(docs_dir)["documents"] for x in d["signals"]
         if x["severity"] in ("high", "medium") and x.get("page") and x.get("bbox")), start=1)]
    if signals:
        s_rows = [[hd("Semn"), hd("Document, pagina"), hd("Ce arată"), hd("Dovada")]]
        for x in signals:
            s_rows.append([P(f'<font color="{STATUS_COLOR["contradicted" if x["severity"] == "high" else "insufficient_evidence"]}"><b>{esc(x["title"])}</b></font>'),
                           P(f"{esc(x['file'])}, p. {x['page']}"), P(esc(x["detail"][:220])), P(L(x["id"]))])
        story += [P("Semne de editare", h2), table(s_rows, [W * .2, W * .2, W * .48, W * .12]),
                  P("Indicii pentru analist, nu un verdict de fraudă.", small)]

    d_rows = [[hd("Document"), hd("Fișier"), hd("Pagini"), hd("SHA-256")]]
    for d in r.documents:
        d_rows.append([P(esc(DOC_TYPE_RO.get(d.doc_type, d.doc_type))), P(esc(d.filename)), P(str(d.pages)), P(f"<font size=6.5>{d.sha256}</font>")])
    story += [P("Documentele analizate", h2), table(d_rows, [W * .22, W * .28, W * .08, W * .42]),
              P("Amprentele au fost verificate la generare: fișierele sunt exact cele analizate.", small), PageBreak(),
              P("Dovezile", h2)]

    for e in exhibits:
        span = e["span"]
        path, d = files[span.doc_id]
        png, cw, ch = _crop(path, span)
        width = min(W, cw * 1.25)
        img = Image(io.BytesIO(png), width=width, height=width * ch / cw)
        head = P(f'<a name="{e["id"]}"/><b>{e["id"]} · {esc(e["label"])}</b>: <b>{esc(e["value"])}</b>', base)
        meta = P(f"{esc(DOC_TYPE_RO.get(d.doc_type, d.doc_type))} · {esc(d.filename)} · pagina {span.page} · "
                 f"poziția ({span.bbox[0]:.0f}, {span.bbox[1]:.0f}) – ({span.bbox[2]:.0f}, {span.bbox[3]:.0f}) pt · "
                 f"citit de {'agentul AI, verificat pe rând' if e['extractor'] == 'llm' else e['extractor']} · "
                 f'text: „{esc(span.text[:120])}” · <a href="#top" color="{link}">înapoi</a>', small)
        story += [CondPageBreak(img.drawHeight + 30), KeepTogether([head, Spacer(1, 2), img, Spacer(1, 2), meta]), Spacer(1, 9)]

    by_file = {p.name: p for p, _ in files.values()}
    for x in signals:
        span = SourceSpan(doc_id=Path(x["file"]).stem, page=x["page"], bbox=tuple(x["bbox"]), text=x.get("hidden") or "")
        png, cw, ch = _crop(by_file[x["file"]], span, pad=34)
        width = min(W, cw * 1.25)
        img = Image(io.BytesIO(png), width=width, height=width * ch / cw)
        head = P(f'<a name="{x["id"]}"/><b>{x["id"]} · {esc(x["title"])}</b>', base)
        meta = P(f"{esc(x['file'])} · pagina {x['page']} · {esc(x['detail'][:260])} · "
                 f'<a href="#top" color="{link}">înapoi</a>', small)
        story += [CondPageBreak(img.drawHeight + 30), KeepTogether([head, Spacer(1, 2), img, Spacer(1, 2), meta]), Spacer(1, 9)]

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=20 * mm, bottomMargin=16 * mm,
                      title=f"Dosar cu dovezi {r.case_id}", author="CaseGraph AI").build(story, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()
