"""Demo mortgage case: the documents of an existing case plus the documents of the property being bought.

    python -m casegen.property_case --out data

The pre-sale contract gives a cadastral number that differs from the land register and the cadastral plan, and the
energy certificate names another street number; the land register shows a mortgage of another lender. Names,
addresses, numbers and lenders are fictitious; every page carries the synthetic-document footer.
"""
from __future__ import annotations

import argparse
import json
import shutil
from datetime import date, timedelta
from pathlib import Path

from casegen.refinancing import page, scan_new

BASE = "s01-00-m"
CASE_ID = "p01-00-m"
ADDRESS = "Str. Fagului nr. 14, ap. 7, Cluj-Napoca, jud. Cluj"


def build(out: Path, template: str = "A", scanned: bool = False) -> Path:
    """template B: other layout and labels; scanned: the property documents as image-only scans."""
    _page = page(template)
    src = out / "synthetic" / "dev" / BASE
    meta = json.loads((src / "case.json").read_text())
    dst = out / "synthetic" / "checklist" / CASE_ID
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src / "docs", dst / "docs")
    docs = dst / "docs"
    case_date = date.fromisoformat(meta["case_date"])
    d = lambda days: (case_date + timedelta(days=days)).strftime("%d.%m.%Y")      # dates relative to the case
    _page(docs / "07_antecontract.pdf", "Antecontract de vânzare-cumpărare", [
        ("Promitent vânzător", "Popa Mihai"), ("Promitent cumpărător", "Stoica Ana"), ("Adresa imobilului", ADDRESS),
        ("Număr cadastral", "312904-C1-U9"), ("Carte funciară nr", "312904-C1-U7"), ("Suprafață utilă", "64,30 mp"),
        ("Preț", "420.000,00 lei"), ("Data semnării", d(-13)), ("Valabil până la", d(73))],
        "Părțile se obligă să încheie contractul de vânzare-cumpărare în formă autentică până la data de mai sus.")
    _page(docs / "08_extras_carte_funciara.pdf", "Extras de carte funciară pentru informare", [
        ("Carte funciară nr", "312904-C1-U7"), ("Număr cadastral", "312904-C1-U7"), ("Adresa imobilului", ADDRESS),
        ("Suprafață utilă", "64,30 mp"), ("Proprietar", "Popa Mihai"), ("Sarcini", "Ipotecă în favoarea Banca Delta Test S.A."),
        ("Data emiterii", d(-12))],
        "Extras eliberat pentru informare, fără valoare de act autentic.")
    _page(docs / "09_documentatie_cadastrala.pdf", "Documentație cadastrală - plan de amplasament", [
        ("Număr cadastral", "312904-C1-U7"), ("Suprafață utilă", "64,30 mp"), ("Adresa imobilului", ADDRESS), ("Proprietar", "Popa Mihai")],
        "Plan de amplasament și delimitare a imobilului.")
    _page(docs / "10_certificat_energetic.pdf", "Certificat de performanță energetică", [
        ("Adresa imobilului", "Str. Fagului nr. 16, ap. 7, Cluj-Napoca, jud. Cluj"), ("Număr cadastral", "312904-C1-U7"),
        ("Clasa energetică", "B"), ("Data emiterii", "10.05.2024"), ("Valabil până la", "10.05.2034")],
        "Certificat emis de auditor energetic atestat.")
    if scanned:
        scan_new(docs, ["07_antecontract.pdf", "08_extras_carte_funciara.pdf", "09_documentatie_cadastrala.pdf", "10_certificat_energetic.pdf"])
    (dst / "case.json").write_text(json.dumps({
        "case_id": CASE_ID, "split": "demo", "family": "p01", "twin": False, "template": template, "scanned": scanned,
        "case_date": meta["case_date"],
        "description": "Credit ipotecar pentru achiziție: antecontractul are alt număr cadastral decât cartea funciară, "
                       "certificatul energetic altă adresă, iar imobilul are o ipotecă înscrisă.",
        "documents": sorted(p.name for p in docs.glob("*.pdf"))}, ensure_ascii=False, indent=1))
    return dst


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=Path("data"))
    ap.add_argument("--template", default="A", choices=["A", "B"])
    ap.add_argument("--scanned", action="store_true")
    a = ap.parse_args()
    print(build(a.out, a.template, a.scanned))
