"""Adjacent agents: cash flow, eligibility against BNR limits, EU sanctions screening (no network)."""
from decimal import Decimal

import pytest

from casegraph import adjacent


def _result(net="8000.00", txs=()):
    return {"claims": [{"doc_type": "payslip", "key": "net", "value": net}, {"doc_type": "salary_certificate", "key": "employer_name", "value": "ALFA SOFT SRL"}],
            "transactions": [{"booked_on": d, "amount": a, "counterparty": c, "description": c, "state": "submitted"} for d, a, c in txs]}


def test_cashflow_finds_salary_debts_and_risk():
    r = _result(txs=[("2026-05-10", "7800.00", "ALFA SOFT SRL - SALARIU"), ("2026-06-10", "7800.00", "ALFA SOFT SRL - SALARIU"),
                     ("2026-05-15", "-650.00", "BANCA X - RATA CREDIT"), ("2026-06-15", "-650.00", "BANCA X - RATA CREDIT"),
                     ("2026-06-20", "-300.00", "SUPERBET ONLINE"), ("2026-06-01", "-1500.00", "PROPRIETAR - CHIRIE IUNIE")])
    c = adjacent.cashflow(r)
    assert c["avg_salary_received"] == "7800.00" and c["salary_stability"] == 1.0
    assert c["monthly_obligations"] == "650.00" and c["rent"] == "1500.00"
    assert "jocuri de noroc / pariuri" in c["risk_flags"]


def test_eligibility_uses_prudent_income_and_bnr_limits():
    r = _result(net="8000.00", txs=[("2026-05-10", "7800.00", "ALFA SOFT SRL - SALARIU")])
    c = adjacent.cashflow(r)
    e = adjacent.eligibility(r, c, amount=100000, months=60, rate=9.5, currency="RON")
    assert e["eligible_income"] == "7800.00"                       # the lower of payslip and received
    assert e["dsti_limit"] == 0.4 and e["within_limit"] is True
    fx = adjacent.eligibility(r, c, amount=100000, months=60, rate=9.5, currency="EUR")
    assert fx["dsti_limit"] == 0.2 and fx["within_limit"] is False   # stricter limit for foreign currency
    assert abs(Decimal(e["new_instalment"]) - Decimal("2100.20")) < 1


@pytest.mark.skipif(not adjacent.SANCTIONS_XML.exists(), reason="EU sanctions list not downloaded")
def test_sanctions_screening():
    assert adjacent.screen(["Vladimir Putin"])["hits"][0]["programme"] == "UKR"
    assert adjacent.screen(["Ion Popescu"])["hits"] == []
