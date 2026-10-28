"""Edge cases and exceptions: each scenario family must get the right verdict."""

import pytest

from casegen.latent import sample_latent
from casegen.render import render_case
from casegen.scenarios import apply_scenario
from casegraph import romania as ro
from casegraph.extract.pdf_parser import deskew_angle, validate
from casegraph.pipeline import run_case


def verdicts(tmp_path, family, twin=False, seed=303):
    lc = sample_latent(family, seed, family, twin, "dev", "A")
    apply_scenario(lc)
    render_case(lc, tmp_path / "docs")
    r = run_case(family, tmp_path / "docs", lc.case_date)
    return {f.rule_id: f.status.value for f in r.findings}, lc, r


@pytest.mark.parametrize("family,twin,rule,expected", [
    ("s14", False, "R06", "contradicted"),     # payslip arithmetic error
    ("s14", True, "R06", "consistent"),        # 1 RON rounding is tolerated
    ("s11", False, "R06", "consistent"),       # EUR salary, no rate printed: still far above the RON minimum
    ("s11", True, "R06", "consistent"),        # EUR salary, rate printed on the payslip
    ("s15", False, "R07", "insufficient_evidence"),  # salary never reaches the account
    ("s16", False, "R04", "consistent"),       # joint account, declared IBAN
    ("s16", True, "R04", "contradicted"),      # joint account, other IBAN
    ("s17", False, "R05", "explained"),        # bonus month explains the difference
    ("s17", True, "R05", "contradicted"),
    ("s18", False, "R09", "contradicted"),     # contract ended before the certificate
    ("s18", True, "R09", "consistent"),
    ("s19", False, "R10", "contradicted"),     # identity document expired
    ("s19", True, "R10", "consistent"),
    ("s20", False, "R07", "insufficient_evidence"),  # salary reversed (storno)
    ("s20", True, "R07", "consistent"),        # reversed and paid again
    ("s22", False, "R02", "contradicted"),     # payslip of another person
])
def test_exception_families(tmp_path, family, twin, rule, expected):
    st, _, _ = verdicts(tmp_path, family, twin)
    assert st[rule] == expected


def test_minimum_wage_threshold_is_compared_in_ron():
    from types import SimpleNamespace as C
    from decimal import Decimal
    from casegraph.rules import _gross_ron
    eur = lambda v: C(currency="EUR", money=lambda: Decimal(v))
    assert _gross_ron(C(currency="RON", money=lambda: Decimal("5000")), None) == Decimal("5000")
    assert _gross_ron(eur("2840"), C(money=lambda: Decimal("5.1243"))) == Decimal("2840") * Decimal("5.1243")
    assert _gross_ron(eur("2840"), None) == Decimal("2840") * Decimal("4.9")      # prudent floor rate
    assert _gross_ron(C(currency="CHF", money=lambda: Decimal("3000")), None) is None   # unknown: stays cautious


def test_duplicate_document_is_ignored(tmp_path):
    st, _, r = verdicts(tmp_path, "s21")
    assert all(v == "consistent" for v in st.values())
    assert any(e["kind"] == "duplicate" for e in r.events)


def test_checksums_reject_misread_identifiers():
    rng = __import__("random").Random(5)
    cnp = ro.make_cnp(rng, __import__("datetime").date(1985, 3, 4), False)
    iban = ro.make_iban(rng)
    assert validate("cnp", cnp) is None and validate("iban", iban) is None
    assert validate("cnp", cnp[:-1] + str((int(cnp[-1]) + 3) % 10))
    assert validate("iban", iban[:-2] + ("00" if iban[-2:] != "00" else "11"))


def test_deskew_recovers_rotation():
    from PIL import Image, ImageDraw
    img = Image.new("L", (900, 900), 255)
    d = ImageDraw.Draw(img)
    for y in range(100, 800, 40):
        d.rectangle([80, y, 820, y + 12], fill=0)
    rotated = img.rotate(-2.0, fillcolor=255)
    assert abs(deskew_angle(rotated) - 2.0) < 0.35
