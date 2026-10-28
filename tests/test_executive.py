"""Executive one-pager: impact follows the assumptions, trust figures come from the model card, PDF is one page."""
import pymupdf

from casegraph import executive

EFF = {"cases": 10, "runs": 20, "tasks": [{"auto": 10, "minutes": 6}, {"auto": 5, "minutes": 12}]}      # 12 min per case
CARD = {"cost": {"usd_per_report_live": 0.03}, "evaluation": {
    "real_reports": {"ai": {"accuracy": 0.9, "reports": 50}, "free": {"accuracy": 0.8, "reports": 170, "proved": {"precision": 0.97}}},
    "forensics": {"detected": 45, "files": 45}, "synthetic": {"status_accuracy": 0.99, "false_positive_rate": 0.002}}}


def test_impact_scales_with_volume_and_pdf_is_one_page():
    x = executive.build(EFF, CARD, {"rules": [], "auto_applied": 0}, monthly=1000, rate=50, fx=5, ai_share=1)
    assert x["impact"]["minutes_per_case"] == 12 and x["impact"]["hours_per_month"] == 200
    assert x["impact"]["value_lei_month"] == 10000 and x["impact"]["ai_cost_lei_month"] == 150
    assert x["trust"]["forgeries"] == "45/45" and x["trust"]["ai_accuracy"] == 0.9
    doc = pymupdf.open(stream=executive.pdf(x), filetype="pdf")
    assert doc.page_count == 1 and "Pasul următor recomandat" in doc[0].get_text()
