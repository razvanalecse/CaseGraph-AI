"""External AI only sees anonymised or fictitious documents; only an administrator may skip anonymisation."""
from datetime import date
from pathlib import Path

import pytest
from fastapi import HTTPException

from casegraph import api, privacy, store
from casegraph.routes import common

ROOT = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "dev" / "s01-00-m" / "docs"


def _upload(tmp_path, monkeypatch, anonymize, fictitious=False):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "g.db")
    files = [(p.name, p.read_bytes()) for p in sorted(ROOT.glob("*.pdf"))]
    cid, _ = store.create_upload_case(files, date.fromisoformat(__import__('json').loads((ROOT.parent / 'case.json').read_text())['case_date']), anonymize, [], "test", fictitious=fictitious)
    return cid


def test_original_upload_is_blocked_from_external_ai(tmp_path, monkeypatch):
    cid = _upload(tmp_path, monkeypatch, anonymize=False)
    assert privacy.data_status(store.get_case(cid)) == "original"
    with pytest.raises(HTTPException) as e:
        api._client(True, cid)
    assert e.value.status_code == 403 and "neanonimizate" in e.value.detail
    assert api._client(False, cid) is None                                # the free, local analysis is untouched


def test_anonymised_and_fictitious_uploads_may_use_it(tmp_path, monkeypatch):
    a = _upload(tmp_path, monkeypatch, anonymize=True)
    f = _upload(tmp_path, monkeypatch, anonymize=False, fictitious=True)
    assert privacy.data_status(store.get_case(a)) == "anonimizat" and privacy.llm_allowed(store.get_case(a))[0]
    assert privacy.data_status(store.get_case(f)) == "fictiv" and privacy.llm_allowed(store.get_case(f))[0]


def test_only_admin_may_skip_anonymisation(monkeypatch):
    monkeypatch.setattr(common, "AUTH_ON", True)
    req = type("R", (), {"state": type("S", (), {"user": {"role": "operator"}})()})()
    with pytest.raises(HTTPException) as e:
        api._require_anonymization(req, False)
    assert e.value.status_code == 403
    api._require_anonymization(req, True)
    req.state.user = {"role": "admin"}
    api._require_anonymization(req, False)
