"""The bank's credit application, filled from the verified case: zero retyping.

Every field carries its value, where it was read (document and page) and a status:
  "verificat"    the cross-document check that covers it passed (or was explained with evidence)
  "de confirmat" read from one document, but the covering check is open: the analyst confirms it
  "calculat"     derived by the system (eligible income, instalments) from verified inputs
  "lipsă"        not found in the documents
The same content is exported as JSON for the core banking system and as a PDF form.
"""
from __future__ import annotations

import io
from datetime import datetime

from casegraph import adjacent, store

DOC_RO = {"id_record": "Fișa de identificare", "employment_contract": "Contractul de muncă", "salary_certificate": "Adeverința de venit",
          "payslip": "Fluturașul", "bank_statement": "Extrasul de cont", "addendum": "Actul adițional", "payment_confirmation": "Dovada de plată"}
# field id, label, (doc types to read from, in order), claim key, covering rule, kind
FIELDS = [
    ("Date personale", [
        ("nume", "Nume și prenume", ("id_record", "employment_contract", "salary_certificate"), "person_name", "R02", "text"),
        ("cnp", "CNP", ("id_record", "employment_contract", "payslip"), "cnp", "R01", "text"),
        ("data_nasterii", "Data nașterii", ("id_record",), "birth_date", "R01", "date"),
        ("act_valabil_pana", "Act de identitate valabil până la", ("id_record",), "id_valid_until", "R10", "date"),
    ]),
    ("Loc de muncă", [
        ("angajator", "Angajator", ("employment_contract", "salary_certificate", "payslip"), "employer_name", "R03", "text"),
        ("cui_angajator", "CUI angajator", ("employment_contract", "salary_certificate", "payslip"), "employer_cui", "R03", "text"),
        ("data_angajarii", "Data angajării", ("employment_contract", "salary_certificate"), "employment_start", "R08", "date"),
        ("salariu_brut_contract", "Salariu brut în contract", ("employment_contract", "addendum"), "gross_salary", "R06", "money"),
    ]),
    ("Venituri", [
        ("venit_declarat", "Venit declarat (adeverință)", ("salary_certificate",), "declared_income", "R05", "money"),
        ("salariu_net", "Salariu net (fluturaș)", ("payslip",), "net", "R05", "money"),
        ("salariu_brut", "Salariu brut (fluturaș)", ("payslip",), "gross", "R06", "money"),
    ]),
    ("Cont și extras", [
        ("iban", "IBAN cont salariu", ("bank_statement", "id_record"), "iban", "R04", "text"),
        ("extras_de_la", "Extras de la", ("bank_statement",), "period_start", "R11", "date"),
        ("extras_pana_la", "Extras până la", ("bank_statement",), "period_end", "R11", "date"),
    ]),
]
OK = ("consistent", "explained")


def _claim(r: dict, types: tuple, key: str):
    for t in types:
        c = next((c for c in r["claims"] if c["doc_type"] == t and c["key"] == key), None)
        if c:
            return c
    return None


def build(case_id: str, amount: float | None = 50000, months: int = 60, rate: float = 9.5) -> dict:
    r = store.latest_result(case_id)
    if not r:
        raise KeyError(case_id)
    rule = {f["rule_id"]: f["status"] for f in r["findings"]}
    sections = []
    for title, fields in FIELDS:
        rows = []
        for fid, label, types, key, rid, kind in fields:
            c = _claim(r, types, key)
            if not c:
                rows.append({"id": fid, "label": label, "value": None, "status": "lipsă", "source": None, "rule": rid})
                continue
            src = c["sources"][0] if c.get("sources") else {}
            status = "verificat" if rule.get(rid) in OK else "de confirmat"
            rows.append({"id": fid, "label": label, "value": c["value"], "currency": c.get("currency"), "kind": kind, "status": status, "rule": rid,
                         "source": f"{DOC_RO.get(c['doc_type'], c['doc_type'])}, p. {src.get('page', 1)}", "doc_id": c.get("doc_id"),
                         "page": src.get("page"), "bbox": src.get("bbox")})
        sections.append({"title": title, "fields": rows})

    adj = adjacent.analyse(case_id, amount, months, rate)
    cash, el = adj["cashflow"], adj["eligibility"]
    bank = (adj.get("banks") or [{}])[0]
    calc = [
        {"id": "banca", "label": "Banca contului de salariu", "value": bank.get("bank"), "status": "calculat" if bank.get("bank") else "lipsă", "source": "codul băncii din IBAN"},
        {"id": "salariu_incasat_mediu", "label": "Salariu încasat, media lunară", "value": cash.get("avg_salary_received"), "kind": "money", "currency": "RON",
         "status": "verificat" if rule.get("R07") in OK else "calculat", "source": f"din {cash.get('transactions', 0)} tranzacții ale extrasului"},
        {"id": "rate_existente", "label": "Rate existente pe lună", "value": cash.get("monthly_obligations"), "kind": "money", "currency": "RON", "status": "calculat",
         "source": "plăți recurente către creditori, din extras"},
        {"id": "venit_eligibil", "label": "Venit eligibil", "value": el.get("eligible_income"), "kind": "money", "currency": "RON", "status": "calculat", "source": el.get("basis")},
        {"id": "rata_maxima", "label": f"Rată nouă maximă (limita BNR {round(el['dsti_limit'] * 100)}%)", "value": el.get("max_new_instalment"), "kind": "money", "currency": "RON",
         "status": "calculat", "source": "venit eligibil × limită − rate existente"},
    ]
    if amount:
        calc += [
            {"id": "suma_solicitata", "label": "Suma solicitată", "value": f"{amount:.2f}", "kind": "money", "currency": "RON", "status": "calculat", "source": f"{months} luni, dobândă {rate}%"},
            {"id": "rata_noua", "label": "Rata lunară estimată", "value": el.get("new_instalment"), "kind": "money", "currency": "RON", "status": "calculat", "source": "anuitate"},
            {"id": "grad_indatorare", "label": "Grad de îndatorare (DSTI)", "value": f"{el['dsti'] * 100:.1f}%" if el.get("dsti") is not None else None,
             "status": "calculat", "source": "în limita BNR" if el.get("within_limit") else "peste limita BNR", "flag": not el.get("within_limit")},
        ]
    sections.append({"title": "Calcul de îndatorare", "fields": calc})
    checks = [
        {"id": "verdict", "label": "Rezultatul verificării", "value": {"clear": "Fără probleme deschise", "request_evidence": "Cere documente", "human_review": "Revizuire umană"}.get(r["routing"], r["routing"]),
         "status": "verificat" if r["routing"] == "clear" else "de confirmat", "source": f"{sum(f['status'] in OK for f in r['findings'])} din {len(r['findings'])} verificări în regulă"},
        {"id": "sanctiuni", "label": "Sancțiuni internaționale (UE)", "value": "fără potriviri" if not adj["sanctions"].get("hits") else f"{len(adj['sanctions']['hits'])} potriviri de verificat",
         "status": "verificat" if not adj["sanctions"].get("hits") else "de confirmat", "source": adj["sanctions"].get("source", "lista consolidată UE")},
        {"id": "anaf", "label": "Angajator la ANAF", "value": adj["anaf"].get("status"), "status": "verificat" if adj["anaf"].get("found") else "de confirmat", "source": "registrul public ANAF"},
        {"id": "integritate", "label": "Integritatea documentelor", "value": {"high": "document editat după emitere", "medium": "semne de editare"}.get(((r.get("report") or {}).get("forensics") or {}).get("level"), "fără semne de editare"),
         "status": "de confirmat" if ((r.get("report") or {}).get("forensics") or {}).get("level") in ("high", "medium") else "verificat", "source": "criminalistică PDF"},
    ]
    sections.append({"title": "Verificări", "fields": checks})
    all_f = [f for s in sections for f in s["fields"]]
    stats = {k: sum(f["status"] == k for f in all_f) for k in ("verificat", "de confirmat", "calculat", "lipsă")}
    return {"case_id": case_id, "generated_at": datetime.now().isoformat(timespec="seconds"), "sections": sections, "stats": stats,
            "fields_total": len(all_f), "params": {"amount": amount, "months": months, "rate": rate}}


def core_banking_json(form: dict) -> dict:
    """Flat key/value payload for the bank's systems, with the status of every field next to it."""
    return {"case_id": form["case_id"], "generated_at": form["generated_at"], "source": "CaseGraph AI",
            "fields": {f["id"]: {"value": f["value"], "status": f["status"], "source": f.get("source")}
                       for s in form["sections"] for f in s["fields"]}}


def pdf(form: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from casegraph.services import _font
    reg, bold = _font(), _font(bold=True)
    ink, muted, line = colors.HexColor("#0f2240"), colors.HexColor("#64748b"), colors.HexColor("#d7dce6")
    base = ParagraphStyle("b", fontName=reg, fontSize=9, leading=12, textColor=colors.HexColor("#1e293b"))
    small = ParagraphStyle("s", parent=base, fontSize=7.4, leading=9.4, textColor=muted)
    h1 = ParagraphStyle("h1", parent=base, fontName=bold, fontSize=17, leading=21, textColor=ink)
    h2 = ParagraphStyle("h2", parent=base, fontName=bold, fontSize=10.5, leading=13, spaceBefore=12, spaceAfter=5, textColor=ink)
    esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;")
    P = lambda t, st=base: Paragraph(esc(t), st)
    COL = {"verificat": "#047857", "de confirmat": "#b45309", "calculat": "#1d44b8", "lipsă": "#94a3b8"}

    def fmt(f):
        v = f.get("value")
        if v is None:
            return "—"
        if f.get("kind") == "money":
            try:
                return f"{float(v):,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".") + f" {f.get('currency') or 'RON'}"
            except ValueError:
                return str(v)
        if f.get("kind") == "date" and len(str(v)) == 10:
            return f"{v[8:10]}.{v[5:7]}.{v[0:4]}"
        return str(v)

    def frame(canvas, doc_):
        w, h = A4
        canvas.saveState()
        canvas.setFont(bold, 8.5); canvas.setFillColor(ink)
        canvas.drawString(16 * mm, h - 12 * mm, "CaseGraph AI")
        canvas.setFont(reg, 7); canvas.setFillColor(muted)
        canvas.drawRightString(w - 16 * mm, h - 12 * mm, f"Fișă de credit precompletată · dosar {form['case_id']}")
        canvas.setStrokeColor(line); canvas.line(16 * mm, h - 15 * mm, w - 16 * mm, h - 15 * mm)
        canvas.drawString(16 * mm, 9 * mm, "Document intern · fiecare valoare are sursa în documentele dosarului")
        canvas.drawRightString(w - 16 * mm, 9 * mm, f"Pagina {doc_.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=20 * mm, bottomMargin=16 * mm,
                            title=f"Fișă de credit {form['case_id']}")
    W = A4[0] - 32 * mm
    st = form["stats"]
    el = [P("Fișă de credit precompletată", h1),
          P(f"Dosar {form['case_id']} · generată {form['generated_at'][:16].replace('T', ' ')} · {st['verificat']} câmpuri verificate, "
            f"{st['calculat']} calculate, {st['de confirmat']} de confirmat, {st['lipsă']} lipsă", small), Spacer(1, 4)]
    for s in form["sections"]:
        el.append(P(s["title"], h2))
        rows = [[P(f["label"]), P(fmt(f), ParagraphStyle("v", parent=base, fontName=bold)),
                 Paragraph(f'<font color="{COL[f["status"]]}"><b>{esc(f["status"])}</b></font>', small), P(f.get("source") or "", small)] for f in s["fields"]]
        t = Table(rows, colWidths=[W * .3, W * .27, W * .13, W * .3])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, -1), .3, line),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        el.append(t)
    el += [Spacer(1, 10), P("Câmpurile „de confirmat” se verifică de analist înainte de trimitere. Sistemul nu aprobă și nu respinge credite.", small)]
    doc.build(el, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()
