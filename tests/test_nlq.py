"""Portfolio questions in Romanian: filters are recognised, shown back, and unknown questions are not guessed."""
from casegraph import nlq

ROWS = [
    {"case_id": "a", "routing": "clear", "open": 0, "forensics": None, "overdue": False, "assignee": "andrei", "linked": [], "client": None,
     "applicant": "Ana Pop", "employer": "NOVA AGRO SRL", "net": 4200.0, "declared": 4200.0, "gross": 7000.0, "rules": {}, "doc_types": {"payslip", "bank_statement"}, "description": ""},
    {"case_id": "b", "routing": "request_evidence", "open": 2, "forensics": None, "overdue": True, "assignee": None, "linked": [], "client": "c",
     "applicant": "Ion Ene", "employer": "ALFA SOFT SRL", "net": 9100.0, "declared": 9100.0, "gross": 15000.0,
     "rules": {"R11": "insufficient_evidence"}, "doc_types": {"payslip"}, "description": ""},
    {"case_id": "c", "routing": "human_review", "open": 1, "forensics": "high", "overdue": False, "assignee": "ioana", "linked": ["account"], "client": None,
     "applicant": "Eva Dan", "employer": "ALFA SOFT SRL", "net": 6000.0, "declared": 7500.0, "gross": 10000.0, "rules": {"R05": "contradicted"}, "doc_types": {"payslip"}, "description": ""},
]


def ids(q):
    return [c["case_id"] for c in nlq.answer(q, ROWS)["cases"]]


def test_numbers_and_ranges():
    assert ids("dosarele cu salariul sub 5.000 lei") == ["a"]
    assert ids("salariul între 5.000 și 9.500 lei") == ["b", "c"]
    assert ids("venitul declarat peste 7000") == ["b", "c"]


def test_conditions_combine():
    assert ids("câte dosare cer documente și au extrasul incomplet?") == ["b"]
    assert ids("dosarele cu document editat") == ["c"]
    assert ids("dosare de la firma alfa soft peste termen") == ["b"]
    assert ids("dosarele lui andrei") == ["a"]
    assert ids("lipsește extrasul") == ["b", "c"]


def test_intents_and_transparency():
    a = nlq.answer("media salariului la dosarele fără probleme", ROWS)
    assert a["intent"] == "avg" and a["value"] == 4200.0 and a["understood"] == ["fără probleme deschise"]
    top = nlq.answer("top angajatori", ROWS)
    assert top["groups"][0] == {"label": "ALFA SOFT SRL", "count": 2}


def test_gibberish_is_not_answered():
    a = nlq.answer("câte dosare blabla zorg?", ROWS)
    assert a.get("not_understood") and a["cases"] == [] and "blabla" in a["unknown"]
