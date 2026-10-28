"""Cross-case network: links only on valid identifiers, one member per case, no false links."""
import hashlib
import json

from casegraph.case_network import build_network
from casegraph.romania import make_cui, make_iban
import random


def _row(cid, claims=(), docs=()):
    raw = {"routing": "clear",
           "claims": [{"claim_id": f"{cid}:{k}:{i}", "doc_id": "d1", "key": k, "value": v, "state": "submitted",
                       "sources": [{"doc_id": "d1", "page": 1, "bbox": [0, 0, 1, 1], "text": v}]} for i, (k, v) in enumerate(claims)],
           "documents": [{"doc_id": "d1", "filename": "a.pdf", "sha256": hashlib.sha256(cid.encode() + b"-base").hexdigest(), "state": "submitted"}] +
                        [{"doc_id": f"d{i + 2}", "filename": n, "sha256": h, "state": "submitted"} for i, (n, h) in enumerate(docs)]}
    return {"case_id": cid, "description": "", "run_id": cid + "-r", "created_at": "2026-10-26T00:00:00", "result_json": json.dumps(raw)}


def test_links_on_valid_identifiers_only():
    rng = random.Random(1)
    iban, cui = make_iban(rng), make_cui(rng)
    bad_iban = iban[:-1] + str((int(iban[-1]) + 1) % 10)
    sha = hashlib.sha256(b"payslip").hexdigest()
    rows = [_row("A", [("iban", iban), ("iban", iban), ("employer_cui", cui)], [("p.pdf", sha)]),
            _row("B", [("iban", iban.lower())], [("p.pdf", sha)]),
            _row("C", [("iban", bad_iban), ("employer_cui", cui)]),
            _row("D", [("iban", bad_iban)])]
    n = build_network(rows, 4)
    kinds = {g["kind"]: [m["case_id"] for m in g["members"]] for g in n["groups"]}
    assert kinds["account"] == ["A", "B"]            # repeated inside A counts once; invalid IBAN never links C and D
    assert kinds["employer"] == ["A", "C"]
    assert ["A", "B"] in [[m["case_id"] for m in g["members"]] for g in n["groups"] if g["kind"] == "document"]
    assert n["stats"]["linked_cases"] == 3


def test_no_links_for_unique_cases():
    rng = random.Random(2)
    rows = [_row(c, [("iban", make_iban(rng))], [(f"{c}.pdf", hashlib.sha256(c.encode()).hexdigest())]) for c in "XYZ"]
    assert build_network(rows, 3)["groups"] == []


def test_same_cnp_across_cases_and_mixed_identity():
    from casegraph.romania import make_cnp
    from datetime import date
    rng = random.Random(3)
    a, b = make_cnp(rng, date(1990, 1, 1), False), make_cnp(rng, date(1985, 5, 5), True)
    rows = [_row("P1", [("cnp", a), ("person_name", "Ion Pop")]),
            _row("P2", [("cnp", b), ("person_name", "Ana Dan"), ("cnp", a)])]       # P2 also holds P1's document
    g = next(x for x in build_network(rows, 2)["groups"] if x["kind"] == "person")
    assert [m["case_id"] for m in g["members"]] == ["P1", "P2"] and g["mixed_cases"] == ["P2"]


def test_link_review_holds_until_members_change(tmp_path, monkeypatch):
    from casegraph import case_network as cn, store
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "n.db")
    rng = random.Random(4)
    iban = make_iban(rng)
    rows = [_row("A", [("iban", iban)]), _row("B", [("iban", iban)])]
    monkeypatch.setattr(cn, "network", lambda: build_network(rows, 2))
    gid = build_network(rows, 2)["groups"][0]["id"]
    cn.review(gid, "explained", "soți", "ana")
    assert build_network(rows, 2)["groups"][0]["review"]["status"] == "explained"
    rows.append(_row("C", [("iban", iban)]))
    assert build_network(rows, 3)["groups"][0]["review"] is None                     # a new case reopens the link
