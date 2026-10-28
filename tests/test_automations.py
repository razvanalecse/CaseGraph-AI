"""Routine agents: periodic re-check, e-mail filing by case id / CNP / IBAN, daily report."""
from datetime import date
from email.message import EmailMessage
from pathlib import Path

import pytest

from casegraph import automations, security, store, workflow


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "a.db")
    monkeypatch.setattr(automations, "INBOX", tmp_path / "inbox")
    monkeypatch.setenv("CASEGRAPH_AUTH", "0")
    store.register_dataset()
    from casegraph.pipeline import Options, run_case
    from casegraph.extract.pdf_parser import extract_case
    for cid in ("s03-01-t", "s05-00-m"):
        c = store.get_case(cid)
        res = run_case(cid, Path(c["docs_dir"]), date.fromisoformat(c["case_date"]), Options(system="B3"),
                       extractions=extract_case(cid, Path(c["docs_dir"])))
        store.save_result(cid, "B3", res.model_dump_json(), res.routing, 1.0)
        security.assign_on_result(cid, res.routing)


def test_recheck_finds_aged_documents(db):
    r = automations.recheck(today=date(2027, 1, 15))
    kinds = {a["doc"] for it in r["items"] for a in it["actions"] if a["type"] == "request"}
    assert "salary_certificate" in kinds and "bank_statement" in kinds
    assert not workflow.requests("s03-01-t")                      # simulation creates nothing


def test_email_filed_by_iban_and_case_id(db, monkeypatch):
    monkeypatch.setattr("casegraph.api._receive_document", lambda cid, name, data, req, by, reason: {"file": name})
    stmt = Path(store.get_case("s03-01-t")["extra_dir"]) / "07_bank_statement_complete.pdf"
    m = EmailMessage(); m["From"], m["Subject"] = "client@x.ro", "extras"; m.set_content("atașat")
    m.add_attachment(stmt.read_bytes(), maintype="application", subtype="pdf", filename=stmt.name)
    r = automations.process_email(bytes(m))
    assert r["case_id"] == "s03-01-t" and "IBAN" in r["matched_by"] and r["filed"] == [stmt.name]
    q = EmailMessage(); q["From"], q["Subject"] = "client@x.ro", "Întrebare dosar s05-00-m"; q.set_content("Mai e nevoie de ceva?")
    r2 = automations.process_email(bytes(q))
    assert r2["case_id"] == "s05-00-m" and r2["message"]
    spam = EmailMessage(); spam["From"], spam["Subject"] = "promo@shop.ro", "Reduceri"; spam.set_content("50%")
    assert automations.process_email(bytes(spam))["case_id"] is None


def test_daily_report(db):
    rep = automations.daily_report()
    assert rep["headline"]["analyses"] >= 2 and "queue" in rep
    assert automations.report_pdf(rep).startswith(b"%PDF")


def test_a_report_preview_is_not_logged_as_a_run(db):
    """Opening the page that shows today's report must not fill the run history and the audit trail."""
    before = len(automations.runs(100))
    automations.daily_report(send=False)
    automations.daily_report(send=False)
    assert len(automations.runs(100)) == before
    automations.daily_report(send=True)
    assert len(automations.runs(100)) == before + 1
