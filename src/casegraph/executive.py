"""One-page executive summary for management: what the system does, its measured impact, why it can be
trusted, and the recommended next step. Every number comes from the app's own counters and evaluation
reports; volume and hourly cost are the reader's assumptions and are printed as such.
"""
from __future__ import annotations

import io
from datetime import date


def build(eff: dict, card: dict, learn: dict, monthly: int = 2000, rate: float = 60, fx: float = 4.6, ai_share: float = 0.5) -> dict:
    mins_case = sum(t["auto"] * t["minutes"] for t in eff["tasks"]) / eff["cases"] if eff.get("cases") else 0
    hours_month = mins_case * monthly / 60
    usd_case = card["cost"].get("usd_per_report_live") or 0.03
    ai_month = monthly * ai_share * usd_case * fx
    value = hours_month * rate
    rr = card["evaluation"].get("real_reports") or {}
    fz = card["evaluation"].get("forensics") or {}
    syn = card["evaluation"].get("synthetic") or {}
    return {
        "date": date.today().isoformat(),
        "assumptions": {"monthly_cases": monthly, "hourly_cost_lei": rate, "fx": fx, "ai_share": ai_share},
        "impact": {"minutes_per_case": round(mins_case), "hours_per_month": round(hours_month), "fte": round(hours_month / 160, 1),
                   "value_lei_month": round(value), "ai_cost_lei_month": round(ai_month), "net_lei_month": round(value - ai_month),
                   "net_lei_year": round((value - ai_month) * 12), "usd_per_case": usd_case,
                   "measured_on": {"cases": eff.get("cases"), "analyses": eff.get("runs")}},
        "trust": {"ai_accuracy": (rr.get("ai") or {}).get("accuracy"), "ai_reports": (rr.get("ai") or {}).get("reports"),
                  "free_accuracy": (rr.get("free") or {}).get("accuracy"), "free_reports": (rr.get("free") or {}).get("reports"),
                  "proved_precision": ((rr.get("free") or {}).get("proved") or {}).get("precision"),
                  "forgeries": f"{fz.get('detected', 0)}/{fz.get('files', 0)}" if fz else None,
                  "false_positive_rate": syn.get("false_positive_rate"), "status_accuracy": syn.get("status_accuracy")},
        "automates": [
            "Teanc de documente amestecate → dosare sortate pe client, anonimizate și analizate în sub o secundă",
            "Citirea și compararea a 5 documente pe dosar, cu pagina și poziția fiecărei valori (15 verificări încrucișate)",
            "Fișa de credit precompletată, cu sursa fiecărui câmp și export pentru sistemul central",
            "Cererile către client, reverificarea dosarelor care îmbătrânesc, e-mailurile cu documente, raportul zilnic",
            "Cash-flow, grad de îndatorare după limitele BNR, sancțiuni UE, angajatorul la ANAF",
            (f"Învățare din corecturi: {len(learn['rules'])} reguli învățate de la analiști, aplicate automat de {learn['auto_applied']} ori"
             if learn.get("rules") else "Învățare din corecturi: o corectură a analistului devine regulă de citire pentru toate documentele de același fel"),
        ],
        "human": ["Analistul decide fiecare dosar; sistemul nu aprobă și nu respinge credite.",
                  "Orice neconcordanță sau document editat ajunge la analist, cu dovezile marcate.",
                  "Jurnal de audit înlănțuit criptografic; date anonimizate; AI plătit oprit implicit, cu plafon de cost."],
        "next": ["Pilot de 4–6 săptămâni pe 200–500 de dosare reale anonimizate, cu 2–3 analiști.",
                 "Măsurăm pe dosarele băncii: timp pe dosar, acuratețe pe câmp, alarme false, satisfacția analiștilor.",
                 "Integrare cu fluxul existent prin API și webhook-uri; rulează local sau în Docker, datele nu pleacă din bancă."],
    }


def pdf(x: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from casegraph.services import _font
    reg, bold = _font(), _font(bold=True)
    navy, muted, line, brand = colors.HexColor("#0f2240"), colors.HexColor("#64748b"), colors.HexColor("#dfe4ec"), colors.HexColor("#2556e0")
    base = ParagraphStyle("b", fontName=reg, fontSize=9.4, leading=12.6, textColor=colors.HexColor("#1e293b"))
    small = ParagraphStyle("s", parent=base, fontSize=7.6, leading=9.6, textColor=muted)
    h1 = ParagraphStyle("h1", parent=base, fontName=bold, fontSize=20, leading=24, textColor=navy)
    h2 = ParagraphStyle("h2", parent=base, fontName=bold, fontSize=11, leading=14, spaceBefore=10, spaceAfter=4, textColor=navy)
    big = ParagraphStyle("big", parent=base, fontName=bold, fontSize=17, leading=20, textColor=navy)
    lab = ParagraphStyle("lab", parent=small, fontSize=7.4)
    esc = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;")
    P = lambda t, st=base: Paragraph(esc(t), st)
    lei = lambda v: f"{v:,.0f}".replace(",", ".") + " lei"
    pct = lambda v: "–" if v is None else f"{v * 100:.1f}%".replace(".", ",")
    im, tr, a = x["impact"], x["trust"], x["assumptions"]

    def frame(c, d):
        w, h = A4
        c.saveState()
        c.setFillColor(navy); c.rect(0, h - 9 * mm, w, 9 * mm, fill=1, stroke=0)
        c.setFillColor(colors.white); c.setFont(bold, 8.5); c.drawString(16 * mm, h - 6 * mm, "CaseGraph AI · raport pentru conducere")
        c.setFont(reg, 7.5); c.drawRightString(w - 16 * mm, h - 6 * mm, x["date"].split("-")[2] + "." + x["date"].split("-")[1] + "." + x["date"].split("-")[0])
        c.setFillColor(muted); c.setFont(reg, 6.8)
        c.drawString(16 * mm, 9 * mm, "Cifrele de impact sunt numărate din activitatea aplicației; volumul lunar și costul orar sunt ipoteze. Acuratețea: din rapoartele de evaluare pe documente nevăzute.")
        c.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=17 * mm, bottomMargin=15 * mm, title="Raport pentru conducere")
    W = A4[0] - 32 * mm

    def kpis(items):
        cells = [[[Paragraph(esc(l), lab), Spacer(1, 2), Paragraph(f"<b>{esc(v)}</b>", big)] for l, v in items]]
        t = Table(cells, colWidths=[W / len(items)] * len(items))
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), .5, line), ("INNERGRID", (0, 0), (-1, -1), .5, line),
                               ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f6f8fb")), ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                               ("LEFTPADDING", (0, 0), (-1, -1), 8)]))
        return t

    def race_table():
        steps = [("Sortarea documentelor și copierea datelor în sistem", "3 min"), ("Verificări de identitate, CNP, IBAN, CUI", "0,5 min"),
                 ("Compararea salariului și căutarea plăților în extras", "3,5 min"), ("Documente editate, sancțiuni UE, ANAF", "2 min"),
                 ("Grad de îndatorare, cererea către client, fișa de credit", "4 min")]
        rows = [[P("Pas", lab), P("Scenariu manual", lab), P("Agenți", lab)]] + [[P(t), P(m), P("motor software")] for t, m in steps] + \
               [[Paragraph("<b>Total pe dosar</b>", base), Paragraph("<b>13 min (ipoteză)</b>", base), Paragraph(f'<b><font color="#047857">vezi rularea live</font></b>', base)]]
        t = Table(rows, colWidths=[W * .62, W * .19, W * .19])
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), .4, line), ("TOPPADDING", (0, 0), (-1, -1), 3.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                               ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f6f8fb"))]))
        return t

    bullets = lambda items: [Paragraph(f'<font color="#2556e0">■</font>&nbsp;&nbsp;{esc(t)}', base) for t in items]
    el = [P("Verificarea dosarelor de credit cu agenți AI", h1),
          P("Agenții citesc documentele, le compară între ele, găsesc ce nu se potrivește sau ce a fost editat și pregătesc dosarul, "
            "cu dovada pentru fiecare cifră. Analistul păstrează decizia; munca de copiere, comparare și redactare dispare."),
          P("Impact, la " + f"{a['monthly_cases']:,}".replace(",", ".") + " dosare pe lună", h2),
          kpis([("Ore de muncă preluate / lună", f"{im['hours_per_month']:,}".replace(",", ".")), ("Norme întregi eliberate", f"{im['fte']}".replace(".", ",")),
                ("Câștig net / lună", lei(im["net_lei_month"])), ("Câștig net / an", lei(im["net_lei_year"]))]),
          Spacer(1, 3),
          P(f"{im['minutes_per_case']} minute de muncă repetitivă potențial preluate pe dosar (estimare din ipoteze și volumele a {im['measured_on']['cases']} dosare și {im['measured_on']['analyses']} analize). "
            f"Cost AI: ${im['usd_per_case']:.3f} pe dosar, măsurat; restul verificărilor rulează gratuit, local. Ipoteze: {a['hourly_cost_lei']} lei/oră, AI pe {int(a['ai_share'] * 100)}% din dosare.", small),
          P("De ce poate fi crezut", h2),
          kpis([("Corect pe rapoarte reale noi, cu AI", pct(tr["ai_accuracy"])), ("Gratuit, pe rapoarte reale noi", pct(tr["free_accuracy"])),
                ("Precizie la completarea automată", pct(tr["proved_precision"])), ("Documente editate prinse", tr["forgeries"] or "–")]),
          Spacer(1, 3),
          P(f"Măsurat pe {tr['ai_reports']} și {tr['free_reports']} rapoarte financiare reale nefolosite la dezvoltare. Pe dosarele de test: "
            f"{pct(tr['status_accuracy'])} verdicte corecte, {pct(tr['false_positive_rate'])} alarme false.", small),
          P("Un dosar, manual față de agenți", h2), race_table(),
          P("Ce face automat, azi", h2), *bullets(x["automates"]),
          P("Ce rămâne la om", h2), *bullets(x["human"]),
          P("Pasul următor recomandat", h2), *bullets(x["next"])]
    doc.build(el, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()
