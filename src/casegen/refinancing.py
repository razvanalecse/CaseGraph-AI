"""Demo refinancing case: the documents of an existing case plus three fictitious loans to refinance.

    python -m casegen.refinancing --out data

Loan 1 is complete (contract and a recent balance certificate), loan 2 has a balance certificate older than
30 days, and for loan 3 the contract and the certificate give different repayment IBANs. Lenders, contract
numbers and IBANs are fictitious (bank code XTST); every page carries the synthetic-document footer.
"""
from __future__ import annotations

import argparse
import json
import random
import shutil
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from casegraph import romania as ro
from casegen.render import FOOTER, _font

BASE = "s01-00-m"
CASE_ID = "r01-00-m"
LOANS = [
    {"lender": "Banca Alfa Test S.A.", "number": "CR-2021/04512", "date": date(2021, 3, 15), "principal": Decimal("60000"),
     "purpose": "nevoi personale", "balance": Decimal("31240.55"), "letter_age": 8},
    {"lender": "Banca Beta Test S.A.", "number": "CC-778201", "date": date(2023, 9, 1), "principal": Decimal("12000"),
     "purpose": "card de credit", "balance": Decimal("8730.10"), "letter_age": 59},
    {"lender": "IFN Gama Credit Test S.A.", "number": "IMP-2024/0889", "date": date(2024, 2, 12), "principal": Decimal("15000"),
     "purpose": "nevoi personale", "balance": Decimal("11402.00"), "letter_age": 6, "letter_iban_differs": True},
]


def _page(path: Path, title: str, lines: list[tuple[str, str]], note: str) -> None:
    font = _font("A")
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFont(font + "-Bold", 15)
    c.drawString(60, h - 80, title)
    c.setFont(font, 11)
    y = h - 120
    for label, value in lines:
        c.drawString(60, y, f"{label}: {value}")
        y -= 20
    c.setFont(font, 9.5)
    c.drawString(60, y - 14, note)
    c.setFont(font, 7)
    c.drawString(60, 30, FOOTER)
    c.save()


def build(out: Path) -> Path:
    src = out / "synthetic" / "dev" / BASE
    meta = json.loads((src / "case.json").read_text())
    dst = out / "synthetic" / "checklist" / CASE_ID
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src / "docs", dst / "docs")
    holder = {"name": "Stoica Ana", "cnp": "2900528284736"}
    rng = random.Random(20261028)
    files = []
    case_date = date.fromisoformat(meta["case_date"])
    for i, ln in enumerate(LOANS, start=1):
        ln = ln | {"letter": case_date - timedelta(days=ln["letter_age"])}       # balance letters dated relative to the case
        iban = ro.make_iban(rng)
        common = [("Împrumutat", holder["name"]), ("CNP", holder["cnp"]), ("Creditor", ln["lender"]),
                  ("Contract nr", ln["number"]), ("Data acordării", ro.fmt_date(ln["date"], "dot"))]
        _page(dst / "docs" / f"{5 + 2 * i:02d}_contract_credit_{i}.pdf", "Contract de credit",
              common + [("Suma creditului", f"{ro.fmt_money(ln['principal'], 'ro')} lei"), ("Destinație", ln["purpose"]),
                        ("Cont de rambursare", ro.format_iban(iban))],
              "Extras din contract: datele de identificare ale creditului.")
        letter_iban = ro.make_iban(rng) if ln.get("letter_iban_differs") else iban
        _page(dst / "docs" / f"{6 + 2 * i:02d}_adresa_refinantare_{i}.pdf", "Adresă de refinanțare",
              common + [("Data soldului", ro.fmt_date(ln["letter"], "dot")), ("Sold total de plată", f"{ro.fmt_money(ln['balance'], 'ro')} lei"),
                        ("Cont de rambursare", ro.format_iban(letter_iban)), ("Data emiterii", ro.fmt_date(ln["letter"], "dot"))],
              "Prezenta adresă se eliberează pentru refinanțarea creditului.")
        files += [f"{5 + 2 * i:02d}_contract_credit_{i}.pdf", f"{6 + 2 * i:02d}_adresa_refinantare_{i}.pdf"]
    (dst / "case.json").write_text(json.dumps({
        "case_id": CASE_ID, "split": "demo", "family": "r01", "twin": False, "template": "A", "case_date": meta["case_date"],
        "description": "Refinanțare a trei credite: unul complet, unul cu sold vechi de peste 30 de zile, unul cu IBAN diferit între contract și adresă.",
        "documents": sorted(p.name for p in (dst / "docs").glob("*.pdf"))}, ensure_ascii=False, indent=1))
    return dst


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data"))
    print(build(ap.parse_args().out))
