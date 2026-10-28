"""Learning from corrections: one correction on a new template teaches the reading of every similar document."""
from pathlib import Path

from casegraph import learning, store
from casegraph.extract.pdf_parser import extract_document


def test_one_correction_teaches_the_template(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "l.db")
    monkeypatch.setattr(store, "UPLOADS", tmp_path / "up")
    monkeypatch.setattr(learning, "ENABLED", True)
    learning._invalidate()
    a, b = learning.seed_demo()
    da, db = (Path(store.get_case(c)["docs_dir"]) for c in (a, b))
    pa, pb = next(da.glob("*.pdf")), next(db.glob("*.pdf"))
    before = {c.key for c in extract_document(b, pb).claims}
    assert "declared_income" not in before                          # the parser does not know the label
    out = learning.correct(a, pa, pa.stem, "declared_income", "7.430 lei", "andrei")
    assert out["learned"] and out["anchor"] == "drepturi banesti nete" and out["value"] == "7430.00"
    after = {c.key: c for c in extract_document(b, pb).claims}       # another applicant, same template
    assert after["declared_income"].value == "6890.00" and after["declared_income"].extractor == "learned"
    ov = learning.overview()
    assert ov["corrections"] == 1 and ov["auto_applied"] >= 1 and len(ov["rules"]) == 1
    assert learning.reset_demo() == 2 and learning.overview()["rules"] == []


def test_value_not_printed_is_kept_only_for_that_file(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "l2.db")
    monkeypatch.setattr(store, "UPLOADS", tmp_path / "up2")
    monkeypatch.setattr(learning, "ENABLED", True)
    learning._invalidate()
    a, _ = learning.seed_demo()
    pa = next(Path(store.get_case(a)["docs_dir"]).glob("*.pdf"))
    out = learning.correct(a, pa, pa.stem, "reference_month", "2026-08", "andrei")
    assert not out["learned"]
    assert {c.key: c.value for c in extract_document(a, pa).claims}["reference_month"] == "2026-08"
