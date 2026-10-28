"""Extraction agent tests with a scripted fake model (no network)."""
from casegen.latent import sample_latent
from casegen.render import render_case
from casegen.scenarios import apply_scenario
from casegraph.extract.llm_extractor import extract_case_agentic, run_agent
from casegraph.extract.pdf_parser import Extraction
from casegraph.llm import LLMClient, LLMUnavailable


class FakeClient:
    """Returns scripted outputs in order and records the prompts it saw."""
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.prompts = []

    def json_call(self, system, user, schema, effort="low", agent="other"):
        self.prompts.append(user)
        if not self.outputs:
            raise LLMUnavailable("script exhausted")
        return self.outputs.pop(0)


def payslip(tmp_path):
    lc = sample_latent("t", 4242, "s01", False, "dev", "A")
    apply_scenario(lc)
    render_case(lc, tmp_path)
    path = next(tmp_path.glob("*_payslip.pdf"))
    ex = Extraction("t", path)
    ex.doc_type = "unknown"
    return lc, ex


def line_no(ex, needle):
    return next(i for i, l in enumerate(ex.lines, start=1) if needle in l.text)


def test_grounded_values_accepted_invented_rejected_then_corrected(tmp_path):
    lc, ex = payslip(tmp_path)
    net = lc.breakdown()["net"]
    ln_net = line_no(ex, "Salariu net")
    ln_emp = line_no(ex, "Angajator")
    fake = FakeClient([
        {"doc_type": "payslip", "fields": [
            {"key": "net", "value": f"{net + 1000:.2f}", "line": ln_net},          # invented amount
            {"key": "employer_name", "value": lc.employer_canonical, "line": ln_emp},
        ]},
        {"fields": [{"key": "net", "value": f"{net:.2f}", "line": ln_net}]},          # corrected
    ])
    rep = run_agent(ex, fake)
    claims = {c.key: c for c in ex.claims}
    assert ex.doc_type == "payslip"
    assert claims["net"].value == f"{net:.2f}" and claims["net"].extractor == "llm"
    assert claims["employer_name"].value == lc.employer_canonical
    assert rep.rounds == 2 and len(rep.rejected) == 1
    assert "not found on the line" in fake.prompts[1]


def test_value_from_wrong_line_is_rejected(tmp_path):
    lc, ex = payslip(tmp_path)
    fake = FakeClient([{"doc_type": "payslip", "fields": [
        {"key": "net", "value": f"{lc.breakdown()['net']:.2f}", "line": line_no(ex, "Angajator")}]}, {"fields": []}])
    run_agent(ex, fake)
    assert not any(c.key == "net" for c in ex.claims)


def test_document_text_is_delimited_as_data(tmp_path):
    _, ex = payslip(tmp_path)
    fake = FakeClient([{"doc_type": "payslip", "fields": []}])
    run_agent(ex, fake)
    assert fake.prompts[0].startswith("<document>\n") and "</document>" in fake.prompts[0]


def test_agent_unavailable_degrades_gracefully(tmp_path):
    lc = sample_latent("t", 4242, "s01", False, "dev", "A")
    apply_scenario(lc)
    render_case(lc, tmp_path)
    exs, reports = extract_case_agentic("t", tmp_path, LLMClient(mode="off"), use_parser=False)
    assert len(exs) == 5 and all(r.error for r in reports)


def test_replay_mode_without_recording_is_unavailable(tmp_path):
    c = LLMClient(mode="replay", replay_dir=tmp_path)
    try:
        c.json_call("s", "u", {"type": "object"})
        assert False
    except LLMUnavailable:
        pass


def test_live_call_over_budget_is_refused_before_any_request(tmp_path, monkeypatch):
    import casegraph.llm as llm
    monkeypatch.setenv("CASEGRAPH_BUDGET_USD", "0")
    monkeypatch.setattr(llm, "spent_usd", lambda: 0.0)
    c = LLMClient(mode="live", replay_dir=tmp_path)
    try:
        c.json_call("s", "u", {"type": "object"})
        assert False
    except LLMUnavailable as e:
        assert "budget" in str(e)
    assert c._client is None and c.usage.calls == 0          # the API client was never created
