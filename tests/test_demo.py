"""Demo reset: due dates around now, part of the queue assigned, client case back to the start."""
from datetime import datetime

from casegraph import demo, security, store, workflow


def test_demo_reset_spreads_due_dates_and_keeps_client_link(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "d.db")
    security.init(); workflow.init(); security.seed_demo_users()
    with store.connect() as con:
        con.executescript(security.SCHEMA)
        for i in range(40):
            con.execute("INSERT OR REPLACE INTO assignments VALUES (?,?,?,?,?)", (f"x{i:02d}", None, "2000-01-01T00:00", "normală", "2000-01-01"))
    workflow.notify("operator", demo.CLIENT_CASE, "info", "veche")
    r = demo.reset()
    assert r["cases"] >= 40 and 0 < r["overdue"] < r["cases"] / 3 and r["assigned"] > 0
    now = datetime.now().isoformat(timespec="minutes")
    with store.connect() as con:
        rows = [dict(x) for x in con.execute("SELECT due_at FROM assignments")]
    assert sum(x["due_at"] < now for x in rows) == r["overdue"] and any(x["due_at"] > now for x in rows)
    assert workflow.client_of(demo.CLIENT_CASE) == "client"
