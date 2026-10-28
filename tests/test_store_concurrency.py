"""Several writers at once (analysts, background jobs) must not fail with "database is locked", and the database
runs in WAL mode so readers are not blocked by a writer."""
import threading
from datetime import date

from casegraph import store


def test_concurrent_writers_all_succeed(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "c.db")
    errors = []

    def writer(n):
        try:
            for i in range(25):
                with store.connect() as con:
                    con.execute("INSERT INTO reviews VALUES (?,?,?,?,?,?,?)",
                                (f"r{n}-{i}", "c", "f", "accept", "", f"op{n}", date(2026, 10, 28).isoformat()))
        except Exception as e:                                   # pragma: no cover - the failure being tested
            errors.append(repr(e))

    threads = [threading.Thread(target=writer, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    with store.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 200
        assert con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_a_failed_unit_of_work_is_rolled_back(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "c.db")
    try:
        with store.connect() as con:
            con.execute("INSERT INTO reviews VALUES ('x','c','f','accept','','op','2026-10-28')")
            raise RuntimeError("boom")
    except RuntimeError:
        pass
    with store.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 0
