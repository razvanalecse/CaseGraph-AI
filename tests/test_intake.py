"""Intake preview on generated documents plus hand-made problems."""
from pathlib import Path

from casegraph.intake import preview

CASE = Path("data/synthetic/dev/s01-00-m/docs")


def test_complete_case_is_ready():
    r = preview([(p.name, p.read_bytes()) for p in sorted(CASE.glob("*.pdf"))])
    assert r["missing"] == [] and r["ready"] and all(c["agree"] for c in r["consistency"])
    assert {d["doc_type"] for d in r["documents"]} >= {"payslip", "bank_statement", "salary_certificate"}


def test_missing_duplicate_and_foreign_document():
    files = [(p.name, p.read_bytes()) for p in sorted(CASE.glob("*.pdf")) if "statement" not in p.name]
    files.append(("copie.pdf", files[0][1]))
    other = next(Path("data/synthetic/dev/s02-00-m/docs").glob("*payslip*.pdf"))
    files.append(("alt_fluturas.pdf", other.read_bytes()))
    r = preview(files)
    assert "extrasul de cont" in r["missing"] and not r["ready"]
    assert any("identic" in p for p in r["problems"])
    assert any(not c["agree"] for c in r["consistency"] if c["key"] in ("cnp", "person_name"))
