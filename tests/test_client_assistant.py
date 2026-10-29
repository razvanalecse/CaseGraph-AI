"""Portal assistant: answers from case state, guides per document, hands over to an analyst, never leaks."""
from casegraph import client_assistant as ca, security, store, workflow


def test_assistant_answers(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "c.db")
    store.register_dataset()
    security.create_user("cli", "parola1", "client", "Ana Pop")
    security.create_user("op", "parola1", "operator", "Op")
    workflow.link_client("s03-01-t", "cli", "op")
    workflow.create_request("s03-01-t", "request_full_statement", "Vă rugăm extrasul complet pentru martie–aprilie.", ["R07"], "op")

    g = ca.greeting("s03-01-t", "Ana Pop")
    assert "un document" in g["text"] and g["actions"][0]["type"] == "upload"
    r = ca.answer("s03-01-t", "cli", "Ana Pop", "Ce documente trebuie să încarc?")
    assert "extrasul complet" in r["text"] and r["actions"]
    r = ca.answer("s03-01-t", "cli", "Ana Pop", "cum obtin extrasul de cont?")
    assert "internet banking" in r["text"] and r["actions"][0]["label"].startswith("Încarcă extrasul")
    r = ca.answer("s03-01-t", "cli", "Ana Pop", "în ce stadiu e dosarul?")
    assert "Etapa" in r["text"] and "R07" not in r["text"]                     # no internal rule codes
    r = ca.answer("s03-01-t", "cli", "Ana Pop", "vreau sa vorbesc cu un analist")
    assert "analist" in r["text"] and workflow.notifications("op")["unread"] >= 1
    assert len(ca.history("s03-01-t")) == 8                                     # both sides recorded


def test_direct_messages(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "m.db")
    store.register_dataset()
    security.create_user("cli", "parola1", "client", "Ana Pop")
    security.create_user("op", "parola1", "operator", "Ion Op")
    workflow.link_client("s03-01-t", "cli", "op")
    ca.send_direct("s03-01-t", "cli", "Ana Pop", "Extrasul îl am doar pe hârtie, e ok?", from_staff=False)
    assert workflow.notifications("op")["unread"] == 1
    ca.send_direct("s03-01-t", "op", "Ion Op", "Da, scanați-l cu telefonul ca PDF.", from_staff=True)
    assert workflow.notifications("cli")["unread"] == 1
    t = ca.thread("s03-01-t")
    assert [m["role"] for m in t] == ["client_direct", "operator"] and t[1]["author"] == "Ion Op"


def test_assistant_understands_everyday_questions(tmp_path, monkeypatch):
    """A photo question is about the format (not a request to be called), a "why so long" gets the time and the
    current stage, and a question about the instalment points to the calculator on the page."""
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "c.db")
    store.register_dataset()
    security.create_user("cli", "parola1", "client", "Ana Pop")
    security.create_user("op", "parola1", "operator", "Op")
    workflow.link_client("s03-01-t", "cli", "op")
    photo = ca.answer("s03-01-t", "cli", "Ana Pop", "pot trimite poza cu telefonul?")
    assert "PDF" in photo["text"] and workflow.notifications("op")["unread"] == 0      # no analyst was paged
    slow = ca.answer("s03-01-t", "cli", "Ana Pop", "de ce dureaza atat?")
    assert "zi lucrătoare" in slow["text"] and "etapa" in slow["text"]
    rate = ca.answer("s03-01-t", "cli", "Ana Pop", "ce rata o sa am?")
    assert "Calculează-ți rata" in rate["text"] and "orientativ" in rate["text"]
    call = ca.answer("s03-01-t", "cli", "Ana Pop", "sunati-ma va rog")
    assert "analist" in call["text"] and workflow.notifications("op")["unread"] >= 1
