import os

# API tests exercise the endpoints directly; authentication has its own tests.
os.environ.setdefault("CASEGRAPH_AUTH", "0")
os.environ.setdefault("CASEGRAPH_LEARNING", "0")   # learned reading rules stay out of unrelated tests


import pytest


@pytest.fixture(autouse=True)
def _isolated_uploads(tmp_path_factory, monkeypatch):
    """Tests never write to or delete the real data/uploads (forked working copies of cases)."""
    from casegraph import store
    monkeypatch.setattr(store, "UPLOADS", tmp_path_factory.mktemp("uploads"))
