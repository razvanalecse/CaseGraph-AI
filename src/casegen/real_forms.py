"""Fill real, publicly published blank forms with fictional case data.

The layout comes from a real institution's form (here: the income certificate
template Porsche Leasing Romania publishes for employers); every value is
fictional and every page carries a SYNTHETIC watermark. This tests layouts we
did not design, but it is still not real data.

    python -m casegen.real_forms --out data/realforms
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import timedelta
from pathlib import Path

import pymupdf

from casegraph import romania as ro
from casegraph.config import ROOT
from casegen.latent import add_months, sample_latent
from casegen.render import render_case
from casegen.scenarios import apply_scenario

PORSCHE = ROOT / "data" / "external" / "ro_templates" / "porsche" / "adeverinta_venit.pdf"
FONT = "/System/Library/Fonts/Supplemental/Arial.ttf"
MARK = "DOCUMENT SINTETIC - DATE FICTIVE - formular public completat pentru testare"


def _blanks(doc):
    """Underscore runs in reading order: (page, rect), from exact character boxes."""
    out = []
    for pno, page in enumerate(doc):
        runs = []
        for b in page.get_text("rawdict")["blocks"]:
            for ln in b.get("lines", []):
                for sp in ln["spans"]:
                    cur = None
                    for ch in sp["chars"]:
                        if ch["c"] == "_":
                            r = pymupdf.Rect(ch["bbox"])
                            cur = r if cur is None else cur | r
                        else:
                            if cur is not None:
                                runs.append(cur)
                            cur = None
                    if cur is not None:
                        runs.append(cur)
        runs = [r for r in runs if r.width > 6]          # a single "_" is not a blank
        runs.sort(key=lambda r: (round(r.y1 / 4), r.x0))
        out += [(pno, r) for r in runs]
    return out


def fill_porsche(lc, out_path: Path) -> list[dict]:
    """Returns the truth claims (key, value, printed) for the filled certificate."""
    m6 = [add_months(lc.pay_month, -i) for i in range(5, -1, -1)]          # oldest -> payslip month
    b = lc.breakdown()
    issue = lc.shown["certificate_issue"]
    emp = lc.shown["employer_name"]["salary_certificate"]
    name = lc.shown["person_name"]["salary_certificate"]
    dt = lambda d: d.strftime("%d.%m.%Y")
    amt = lambda x: ro.fmt_money(x, "ro")
    values = [
        str(lc.rng.randint(100, 999)), dt(issue), emp, "București", "Str. Fabricii", str(lc.rng.randint(1, 80)), "Sector 6",
        "40", str(lc.rng.randint(1000, 9999)), "2015", lc.cui, "021 000 0000", "-", "Ion Director", "Director general",
        name, lc.id_series, lc.id_number, lc.cnp, "-", lc.contract_no, dt(lc.signing_date), lc.position,
    ]
    for m in m6:
        values += [f"{m.month:02d}.{m.year}", amt(b["net"]), amt(b["gross"]), "0,00"]
    values += ["X", "450,00", "", "10", "Director general", "Contabil șef", "Ion Director", "Maria Contabil", "", ""]

    doc = pymupdf.open(PORSCHE)
    blanks = _blanks(doc)
    assert len(blanks) == len(values), (len(blanks), len(values))
    for pno, page in enumerate(doc):
        mine = [(r, v) for (p, r), v in zip(blanks, values) if p == pno]
        # values are typed on the lines, as an employer filling the form would; the lines stay
        for r, v in mine:
            if v:
                page.insert_text((r.x0 + 2, r.y1 - 3.0), v, fontsize=8.5, fontname="arial", fontfile=FONT)
        page.insert_text((40, 22), MARK, fontsize=7, fontname="arial", fontfile=FONT, color=(0.4, 0.4, 0.4))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out_path, garbage=4, deflate=True)
    last = m6[-1]
    f = out_path.name
    return [
        {"doc_file": f, "doc_type": "salary_certificate", "key": "employer_name", "value": emp, "printed": emp},
        {"doc_file": f, "doc_type": "salary_certificate", "key": "employer_cui", "value": lc.cui, "printed": lc.cui},
        {"doc_file": f, "doc_type": "salary_certificate", "key": "person_name", "value": name, "printed": name},
        {"doc_file": f, "doc_type": "salary_certificate", "key": "cnp", "value": lc.cnp, "printed": lc.cnp},
        {"doc_file": f, "doc_type": "salary_certificate", "key": "issue_date", "value": issue.isoformat(), "printed": dt(issue)},
        {"doc_file": f, "doc_type": "salary_certificate", "key": "reference_month", "value": f"{last.year}-{last.month:02d}",
         "printed": f"{last.month:02d}.{last.year}"},
        {"doc_file": f, "doc_type": "salary_certificate", "key": "declared_income", "value": f"{b['net']:.2f}",
         "printed": amt(b["net"]), "currency": "RON", "basis": "net"},
    ]


def build(out: Path, n: int = 4, seed: int = 9100):
    """Consistent cases whose income certificate is the real Porsche form.
    The form has no employment start date, so R08 is legitimately unanswerable."""
    from casegraph.models import FindingStatus as S, RULE_IDS
    made = []
    for i in range(n):
        lc = sample_latent(f"pf-{i:02d}", seed + i, "s01", False, "real_form", "A")
        apply_scenario(lc)
        lc.documents = [d for d in lc.documents if d != "salary_certificate"]
        case = out / lc.case_id
        render_case(lc, case / "docs")
        cert = case / "docs" / "03_adeverinta_porsche.pdf"
        claims = fill_porsche(lc, cert)
        truth = {r: {"rule_id": r, "status": "consistent", "acceptable_hypotheses": [], "required_evidence": []} for r in RULE_IDS}
        truth["R08"] = {"rule_id": "R08", "status": S.INSUFFICIENT.value, "acceptable_hypotheses": ["missing_document"],
                        "required_evidence": ["employment_contract.employment_start"],
                        "note": "the form does not state the employment start date"}
        (case / "truth").mkdir(parents=True, exist_ok=True)
        (case / "truth" / "claims.json").write_text(json.dumps(claims, ensure_ascii=False, indent=1))
        (case / "truth" / "findings.json").write_text(json.dumps(list(truth.values()), indent=1))
        (case / "truth" / "transactions.json").write_text("[]")
        (case / "case.json").write_text(json.dumps({
            "case_id": lc.case_id, "seed": seed + i, "family": "real_form", "twin": False, "split": "realform",
            "template": "porsche", "case_date": lc.case_date.isoformat(),
            "documents": sorted(p.name for p in (case / "docs").glob("*.pdf")),
            "description": "Formular public real (Porsche Leasing) completat cu date fictive"}, indent=1))
        made.append(case)
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "data" / "realforms"))
    ap.add_argument("-n", type=int, default=4)
    args = ap.parse_args()
    for c in build(Path(args.out), args.n):
        print(c)


if __name__ == "__main__":
    main()
