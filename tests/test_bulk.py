"""Mixed pile intake: a shuffled ZIP of several applicants' documents is sorted back per applicant."""
from pathlib import Path
from casegraph import bulk


def test_demo_pile_sorts_back_into_applicants():
    files = bulk.unpack([("pile.zip", bulk.demo_pile(n_cases=4))])
    assert len(files) == 20
    groups, loose = bulk.group(bulk.read_pile(files))
    assert len(groups) == 4 and not loose
    assert all(len(g["documents"]) == 5 and not g["missing"] and not g["conflict"] and g["linked_by"] == "CNP" for g in groups)
    assert all(g["case_date"] <= __import__("datetime").date.today().isoformat() for g in groups)


def test_unpack_ignores_non_pdf_and_hidden_files():
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("notes.txt", "x"); z.writestr("__MACOSX/._a.pdf", "%PDF-x"); z.writestr(".hidden.pdf", "%PDF-x")
        z.writestr("ok.pdf", next(Path("data/synthetic/dev/s01-00-m/docs").glob("*.pdf")).read_bytes())
        z.writestr("broken.pdf", "%PDF-1.4 minimal")
    rejected = []
    assert [n for n, _ in bulk.unpack([("a.zip", buf.getvalue())], rejected)] == ["ok.pdf"]
    assert [r["file"] for r in rejected] == ["broken.pdf"]
