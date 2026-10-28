"""Forensics on hand-built PDFs (independent of the case generator)."""
from pathlib import Path

import pymupdf

from casegraph.forensics import analyse_pdf


def _doc(path: Path, amounts=("1.250,00", "980,50", "3.400,00", "75,20")) -> Path:
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 72), "Fluturas de salariu - luna martie", fontname="helv", fontsize=12)
    for i, a in enumerate(amounts):
        p.insert_text((72, 110 + 20 * i), f"Linia {i + 1}", fontname="helv", fontsize=10)
        p.insert_text((300, 110 + 20 * i), a, fontname="helv", fontsize=10)
    d.set_metadata({"producer": "Payroll 4.2", "creationDate": "D:20260301100000+00'00'", "modDate": "D:20260301100000+00'00'"})
    d.save(path)
    return path


def test_clean_document_has_no_signals(tmp_path):
    assert analyse_pdf(_doc(tmp_path / "a.pdf"))["level"] == "clean"


def test_white_box_recovers_hidden_amount(tmp_path):
    f = _doc(tmp_path / "b.pdf")
    d = pymupdf.open(f)
    r = d[0].search_for("3.400,00")[0]
    d[0].draw_rect(r + (-1, -1, 1, 1), color=None, fill=(1, 1, 1))
    d[0].insert_text((r.x0, r.y1 - 2), "4.900,00", fontname="tiro", fontsize=10)
    d.saveIncr()
    rep = analyse_pdf(f)
    cov = [s for s in rep["signals"] if s["kind"] == "covered_text"]
    assert rep["level"] == "high" and "3.400,00" in cov[0]["hidden"] and "4.900,00" in cov[0]["shown"]


def test_overprint_and_font_outlier(tmp_path):
    f = _doc(tmp_path / "c.pdf")
    d = pymupdf.open(f)
    r = d[0].search_for("980,50")[0]
    d[0].insert_text((r.x0, r.y1 - 2.2), "1.980,50", fontname="helv", fontsize=10)
    d.save(tmp_path / "c2.pdf")
    assert any(s["kind"] == "overlapping_text" for s in analyse_pdf(tmp_path / "c2.pdf")["signals"])

    d = pymupdf.open(f)
    r = d[0].search_for("75,20")[0]
    d[0].add_redact_annot(r, fill=False)
    d[0].apply_redactions()
    d[0].insert_text((r.x0, r.y1 - 2), "175,20", fontname="cour", fontsize=10)
    d.save(tmp_path / "c3.pdf")
    rep = analyse_pdf(tmp_path / "c3.pdf")
    assert rep["level"] == "medium" and rep["signals"][0]["kind"] == "font_outlier"


def test_watermark_and_form_blanks_are_not_forgery(tmp_path):
    f = _doc(tmp_path / "d.pdf")
    d = pymupdf.open(f)
    p = d[0]
    p.insert_text((80, 200), "COPIE CONFORMA CU ORIGINALUL", fontsize=30, rotate=0, fill_opacity=0.3, color=(0.8, 0.8, 0.8))
    p.insert_text((72, 260), "Data: ........................", fontname="helv", fontsize=10)
    p.insert_text((110, 260), "12.03.2026", fontname="helv", fontsize=10)
    d.save(tmp_path / "d2.pdf")
    assert analyse_pdf(tmp_path / "d2.pdf")["level"] in ("clean", "info")


def test_anonymised_upload_is_judged_on_the_original(tmp_path, monkeypatch):
    from datetime import date
    from casegraph import forensics, store
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "f.db")
    files = [(p.name, p.read_bytes()) for p in sorted(Path("data/synthetic/dev/s01-00-m/docs").glob("*.pdf"))]
    cid, summary = store.create_upload_case(files, date(2026, 4, 1), anonymize=True)
    docs = Path(store.get_case(cid)["docs_dir"])
    raw = [forensics.analyse_pdf(p)["level"] for p in docs.glob("*.pdf")]
    case = forensics.analyse_case(docs)
    assert sum(summary["replaced"].values()) > 0
    assert case["level"] in ("clean", "info") and all(d.get("judged_on") == "original" for d in case["documents"])
    assert raw  # the anonymised files themselves may carry editing traces; they are not what is judged
