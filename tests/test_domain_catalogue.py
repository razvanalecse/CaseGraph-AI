"""DOMAIN.md, catalogue of legitimate exceptions: every example case and its pair must still get the route and the
explanation the table states. If a change moves a row, update DOMAIN.md together with the code."""
import json
from datetime import date
from pathlib import Path

import pytest

from casegraph.pipeline import run_case

DEV = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "dev"

# case, expected routing, (rule, explanation that must be supported) or None
CATALOGUE = [
    ("s03-00-m", "clear", ("R07", "multiple_payments")), ("s03-01-t", "request_evidence", None),
    ("s05-00-m", "clear", ("R07", "period_shift")), ("s05-01-t", "request_evidence", None),
    ("s04-00-m", "clear", ("R05", "gross_net")), ("s04-01-t", "human_review", None),
    ("s02-01-t", "request_evidence", ("R05", "salary_change_documented")), ("s02-00-m", "human_review", None),
    ("s17-00-m", "clear", ("R05", "bonus_or_reimbursement")), ("s17-01-t", "human_review", None),
    ("s11-01-t", "clear", ("R05", "fx_conversion")), ("s11-00-m", "request_evidence", None),
    ("s07-01-t", "clear", ("R08", "date_semantics")), ("s07-00-m", "human_review", None),
    ("s06-00-m", "clear", None), ("s06-01-t", "human_review", None),
    ("s10-01-t", "clear", None), ("s10-00-m", "request_evidence", None),
    ("s14-01-t", "clear", None), ("s14-00-m", "human_review", None),
    ("s20-01-t", "clear", None), ("s20-00-m", "request_evidence", None),
    ("s16-00-m", "clear", None), ("s16-01-t", "human_review", None),
    ("s08-01-t", "clear", None), ("s08-00-m", "request_evidence", None),
    ("s21-00-m", "clear", None),
    ("s13-00-m", "request_evidence", None),           # the stated limit: initials only, rules alone
]


@pytest.mark.parametrize("case_id,routing,explained", CATALOGUE)
def test_catalogue_row_holds(case_id, routing, explained):
    d = DEV / case_id
    meta = json.loads((d / "case.json").read_text())
    r = run_case(case_id, d / "docs", date.fromisoformat(meta["case_date"]))
    assert r.routing == routing
    if explained:
        rule, kind = explained
        f = next(f for f in r.findings if f.rule_id == rule)
        assert f.status.value == "explained" and kind in [h.kind for h in f.hypotheses if h.status == "supported"]
