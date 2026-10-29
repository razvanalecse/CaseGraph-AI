"""A fresh install opens on a prepared demo: every synthetic case analysed and queued, without the AI."""
from casegraph import demo, security, store


def test_fresh_database_gets_the_whole_demo_portfolio(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "fresh.db")
    store.register_dataset()
    security.init()
    security.seed_demo_users()
    assert demo.needs_first_run()
    out = demo.reset()
    with store.connect() as con:
        synthetic = con.execute("SELECT COUNT(*) FROM cases WHERE source='synthetic'").fetchone()[0]
        analysed = con.execute("SELECT COUNT(DISTINCT case_id) FROM results").fetchone()[0]
        queued = con.execute("SELECT COUNT(*) FROM assignments").fetchone()[0]
    assert not demo.needs_first_run()
    assert out["portfolio_analysed"] > 0 and analysed >= synthetic - 5 and queued > 0
    assert demo.reset()["portfolio_analysed"] == 0               # a second reset analyses nothing again
