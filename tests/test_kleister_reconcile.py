"""Deterministic layer around the extraction agent: snapping amounts to the document, OCR date quirks,
register lookups (skipped when the public register file is absent)."""
from decimal import Decimal

import pytest

from casegraph.bench.kleister import parse_en_date, printed_amounts, snap_amount
from casegraph.bench import register


def test_snap_amount_uses_printed_value():
    printed = printed_amounts(["Total income 66,131.70\nTotal expenditure 76,000\nNet 9,868"])
    assert snap_amount("66131.00", printed) == "66131.70"          # same pounds, pence as printed
    assert snap_amount("76007.00", printed) == "76000.00"          # one OCR digit away from a printed amount
    assert snap_amount("12345.00", printed) == "12345.00"          # nothing close: unchanged


def test_ocr_dates():
    assert parse_en_date('Year Ended 31" August 2017').isoformat() == "2017-08-31"
    assert parse_en_date("lst March 2014").isoformat() == "2014-03-01"


def test_digit_variants_cover_one_slip():
    v = set(register.digit_variants("1098586"))
    assert "1098566" in v and "1095886" in v and "1099996" not in v   # substitution, adjacent swap; not two slips


@pytest.mark.skipif(not register.REGISTER.exists(), reason="charity register not downloaded")
def test_register_confirms_and_corrects():
    r = register.resolve("1101160", ["The Childrens Welfare and Research Foundation"], "")
    assert r["number"] == "1101160" and "Welfare" in r["name"]
    wrong = register.resolve("1101169", ["The Childrens Welfare and Research Foundation"], "")
    assert wrong.get("number") == "1101160"                          # one digit misread, fixed by the name


def test_ranker_picks_highest_scoring_candidate_and_crosses_features():
    from decimal import Decimal
    from casegraph.bench import kleister_rank as R
    cands = [{"value": Decimal("1000"), "f": {"bias": 1.0, "total_label": 1.0, "cur_hdr": 1.0}},
             {"value": Decimal("900"), "f": {"bias": 1.0, "total_label": 1.0}}]
    w = {"total_label&cur_hdr": 2.0}
    v, p = R.pick(cands, w)
    assert v == Decimal("1000") and p > 0.5
    assert R.pick([], w) == (None, -1.0)
