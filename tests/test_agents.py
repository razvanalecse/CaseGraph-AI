"""Investigator, critic and reporter agents with a scripted fake model."""
from casegen.latent import sample_latent
from casegen.render import render_case
from casegen.scenarios import apply_scenario
from casegraph.pipeline import Options, run_case
from tests.test_llm_agent import FakeClient


class Fake(FakeClient):
    mode = "live"
    model = "fake"

    def __init__(self, outputs):
        super().__init__(outputs)
        from casegraph.llm import LLMUsage
        self.usage = LLMUsage()

    def json_call(self, system, user, schema, effort="low", agent="other"):
        self.usage.calls += 1
        return super().json_call(system, user, schema, effort, agent)


def case(tmp_path, family, twin=False, seed=77):
    lc = sample_latent(family, seed, family, twin, "dev", "A")
    apply_scenario(lc)
    render_case(lc, tmp_path / "docs")
    return lc


def r07(res):
    return next(f for f in res.findings if f.rule_id == "R07")


def test_without_llm_abbreviated_payer_stays_open(tmp_path):
    lc = case(tmp_path, "s13")
    res = run_case("c", tmp_path / "docs", lc.case_date)
    assert r07(res).status.value == "insufficient_evidence"


def test_investigator_attribution_is_tested_numerically(tmp_path):
    lc = case(tmp_path, "s13")
    base = run_case("c", tmp_path / "docs", lc.case_date)
    cand = next(t for t in base.transactions if "PLATA SAL" in t.description)
    fake = Fake([{"attributions": [{"tx_id": cand.tx_id, "reason": "initials of the employer"}]},
                 {"objections": []}, {"summary_ro": "Rezumat [payslip.net]", "summary_en": "Summary [payslip.net]"}])
    res = run_case("c", tmp_path / "docs", lc.case_date, Options(llm_extraction=False), client=fake)
    f = r07(res)
    assert f.status.value == "explained"
    h = next(h for h in f.hypotheses if h.proposed_by == "llm")
    assert h.kind == "name_variant" and cand.tx_id in h.supporting
    assert res.report["source"] == "llm"


def test_investigator_cannot_explain_wrong_amount(tmp_path):
    lc = case(tmp_path, "s13", twin=True)
    base = run_case("c", tmp_path / "docs", lc.case_date)
    cand = next(t for t in base.transactions if "DECONT" in t.description)
    fake = Fake([{"attributions": [{"tx_id": cand.tx_id, "reason": "initials"}]},
                 {"summary_ro": "x", "summary_en": "y"}])
    res = run_case("c", tmp_path / "docs", lc.case_date, Options(llm_extraction=False), client=fake)
    assert r07(res).status.value == "insufficient_evidence"


def test_invented_tx_id_is_ignored(tmp_path):
    lc = case(tmp_path, "s13")
    fake = Fake([{"attributions": [{"tx_id": "doc:tx999", "reason": "made up"}]}, {"summary_ro": "x", "summary_en": "y"}])
    res = run_case("c", tmp_path / "docs", lc.case_date, Options(llm_extraction=False), client=fake)
    assert r07(res).status.value == "insufficient_evidence"


def test_critic_objection_with_evidence_blocks_explanation(tmp_path):
    lc = case(tmp_path, "s03")
    base = run_case("c", tmp_path / "docs", lc.case_date)
    other = next(c.claim_id for c in base.claims if c.key == "gross")
    fake = Fake([{"objections": [{"check": "omitted_contradiction", "evidence_ids": [other], "message": "check gross"}]},
                 {"summary_ro": "x", "summary_en": "y"}])
    res = run_case("c", tmp_path / "docs", lc.case_date, Options(llm_extraction=False), client=fake)
    f = r07(res)
    assert f.status.value == "insufficient_evidence" and f.objections[0].source == "llm_critic"


def test_critic_objection_without_evidence_is_discarded(tmp_path):
    lc = case(tmp_path, "s03")
    fake = Fake([{"objections": [{"check": "unsupported_leap", "evidence_ids": ["nope"], "message": "feels wrong"}]},
                 {"summary_ro": "x", "summary_en": "y"}])
    res = run_case("c", tmp_path / "docs", lc.case_date, Options(llm_extraction=False), client=fake)
    assert r07(res).status.value == "explained"


def test_report_with_unknown_citation_falls_back_to_template(tmp_path):
    lc = case(tmp_path, "s02")
    fake = Fake([{"summary_ro": "Vezi [payslip.salariu_inventat]", "summary_en": "x"}])
    res = run_case("c", tmp_path / "docs", lc.case_date, Options(llm_extraction=False), client=fake)
    assert res.report["source"] == "template" and "discarded" in res.report["note"]
