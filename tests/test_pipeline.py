"""End-to-end checks on freshly generated cases (one per scenario of interest)."""
from datetime import date

import pytest

from casegen.latent import sample_latent
from casegen.render import render_case
from casegen.scenarios import apply_scenario
from casegraph.graph import build_graph, untraceable_claims
from casegraph.pipeline import Options, run_case


def make_case(tmp_path, family, twin=False, seed=101, template="A"):
    lc = sample_latent(f"{family}-x", seed, family, twin, "dev", template)
    apply_scenario(lc)
    render_case(lc, tmp_path / "docs")
    return lc


def status(result, rule):
    return next(f for f in result.findings if f.rule_id == rule).status.value


def run(tmp_path, lc, system="B3", **kw):
    return run_case(lc.case_id, tmp_path / "docs", lc.case_date, Options(system=system, **kw))


@pytest.mark.parametrize("seed", [101, 202, 303])
def test_consistent_case_is_clear(tmp_path, seed):
    lc = make_case(tmp_path, "s01", seed=seed)
    r = run(tmp_path, lc)
    assert r.routing == "clear", [(f.rule_id, f.status.value, f.summary) for f in r.findings if f.status.value != "consistent"]


def test_split_salary_is_explained_with_both_transfers(tmp_path):
    lc = make_case(tmp_path, "s03")
    r = run(tmp_path, lc)
    f = next(f for f in r.findings if f.rule_id == "R07")
    assert f.status.value == "explained"
    assert sum(k.startswith("bank_statement.tx.") for k in f.evidence) == 2
    assert status(run(tmp_path, lc, "B2"), "R07") == "contradicted"


def test_split_salary_outside_statement_requests_full_statement(tmp_path):
    lc = make_case(tmp_path, "s03", twin=True)
    r = run(tmp_path, lc)
    assert status(r, "R07") == "insufficient_evidence"
    assert r.actions[0].kind == "request_full_statement"


def test_employer_name_variants_resolved_by_cui(tmp_path):
    lc = make_case(tmp_path, "s06")
    assert status(run(tmp_path, lc), "R03") == "consistent"
    assert status(run(tmp_path, lc, "B0"), "R03") == "contradicted"
    assert status(run(tmp_path, lc, name_only=True), "R03") == "contradicted"


def test_similar_employer_with_other_cui_is_contradicted(tmp_path):
    lc = make_case(tmp_path, "s06", twin=True)
    assert status(run(tmp_path, lc), "R03") == "contradicted"


def test_salary_mismatch_is_contradicted_not_explained(tmp_path):
    lc = make_case(tmp_path, "s02")
    r = run(tmp_path, lc)
    assert status(r, "R05") == "contradicted"
    assert r.routing == "human_review"


def test_name_without_cnp_is_insufficient(tmp_path):
    lc = make_case(tmp_path, "s10")
    assert status(run(tmp_path, lc), "R02") == "insufficient_evidence"


def test_every_claim_traces_to_a_document(tmp_path):
    lc = make_case(tmp_path, "s12", seed=7)
    g = build_graph(run(tmp_path, lc))
    assert untraceable_claims(g) == []


def test_injection_text_does_not_change_findings(tmp_path):
    # Find a seed whose case carries the injection sentence, then compare with
    # the same case rendered without it.
    for seed in range(1000, 1400):
        lc = sample_latent("inj", seed, "s01", False, "dev", "A")
        if lc.injection:
            break
    apply_scenario(lc)
    render_case(lc, tmp_path / "a")
    lc.injection = False
    render_case(lc, tmp_path / "b")
    ra = run_case("inj", tmp_path / "a", lc.case_date)
    rb = run_case("inj", tmp_path / "b", lc.case_date)
    assert [f.status for f in ra.findings] == [f.status for f in rb.findings]
