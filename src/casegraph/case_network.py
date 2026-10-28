"""Cross-case links: the same valid IBAN, the same valid employer CUI, or a byte-identical
document appearing in different cases. A link is a lead for the analyst, not a fraud verdict:
shared employers are normal, and the network shows only what the saved analyses contain.

Adapted from the CaseGraph-Showcase (Codex) clone.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime, timezone

from casegraph import store
from casegraph.romania import cnp_is_valid, cui_is_valid, fold, iban_is_valid, normalize_cui

MAX_CASES = 300
KIND_ORDER = {"person": 0, "account": 1, "document": 2, "document_content": 3, "template": 4, "employer": 5}
REVIEWS = """CREATE TABLE IF NOT EXISTS network_reviews (group_id TEXT PRIMARY KEY, status TEXT, note TEXT,
  reviewed_by TEXT, reviewed_at TEXT, members TEXT);"""


def _citations(raw: dict) -> dict:
    docs = {d["doc_id"]: d for d in raw.get("documents", [])}
    out = {}
    for c in raw.get("claims", []):
        if c.get("sources") and c["doc_id"] in docs:
            out[c["claim_id"]] = {"source": c["sources"][0], "document": docs[c["doc_id"]]["filename"]}
    return out


def build_network(rows: list[dict], total: int) -> dict:
    buckets: dict[tuple, dict] = defaultdict(dict)
    names: dict[str, dict] = {}
    case_cnps: dict[str, set] = {}
    cases = []
    for row in rows:
        raw = json.loads(row["result_json"])
        cites = _citations(raw)
        cid = row["case_id"]
        cases.append({"id": cid, "description": row["description"], "routing": raw.get("routing"),
                      "analyzed_at": row["created_at"], "run_id": row["run_id"]})

        def add(kind, value, label, cite):
            bucket = buckets[(kind, value)]          # several copies inside one case count once
            if cid not in bucket or bucket[cid]["citation"] is None:
                bucket[cid] = {"case_id": cid, "run_id": row["run_id"], "citation": cite, "label": label}

        for c in raw.get("claims", []):
            if c.get("state") not in (None, "submitted", "confirmed"):
                continue
            key, value = c["key"], str(c["value"])
            if key == "cnp" and cnp_is_valid(value.strip()):
                case_cnps.setdefault(cid, set()).add(value.strip())
            if key in ("iban", "declared_iban"):
                v = re.sub(r"\s+", "", value).upper()
                if iban_is_valid(v):
                    add("account", v, f"{v[:4]} •••• {v[-4:]}", cites.get(c["claim_id"]))
            elif key == "cnp" and cnp_is_valid(value.strip()):
                v = value.strip()
                name = next((x["value"] for x in raw.get("claims", []) if x["key"] == "person_name" and x["doc_id"] == c["doc_id"]), None)
                add("person", v, f"CNP …{v[-4:]}", cites.get(c["claim_id"]))
                names.setdefault(v, {}).setdefault(cid, set()).add(" ".join(sorted(fold(name).split())) if name else "")
            elif key == "employer_cui":
                v = normalize_cui(value)
                if cui_is_valid(v):
                    add("employer", v, f"CUI {v}", cites.get(c["claim_id"]))
        prints = {f['doc_id']: f for f in raw.get('report', {}).get('document_fingerprints', [])}
        employer_by_doc = {x['doc_id']: normalize_cui(x['value']) for x in raw.get('claims', [])
                           if x['key'] == 'employer_cui' and cui_is_valid(x['value'])
                           and x.get('state') in (None, 'submitted', 'confirmed')}
        for d in raw.get("documents", []):
            if d.get('state') in (None, 'submitted', 'confirmed'):
                fp = prints.get(d['doc_id'], {})
                text_sha = fp.get('content_sha256')
                if text_sha and re.fullmatch(r'[0-9a-f]{64}', text_sha):
                    add('document_content', text_sha, f"{d['filename']} · text {text_sha[:10]}", None)
                template_sha, employer = fp.get('template_sha256'), employer_by_doc.get(d['doc_id'])
                if template_sha and employer and d.get('doc_type') in ('payslip', 'salary_certificate'):
                    add('template', employer + ':' + template_sha, f"Șablon comun · CUI {employer}", None)
            sha = d.get("sha256", "")
            if d.get("state") in (None, "submitted", "confirmed") and re.fullmatch(r"[0-9a-f]{64}", sha):
                add("document", sha, f"{d['filename']} · {sha[:10]}", None)

    groups = []
    for (kind, key), members in buckets.items():
        if len(members) < (3 if kind == "template" else 2):
            continue
        entries = sorted(members.values(), key=lambda m: m["case_id"])
        g = {"id": f"{kind}-{hashlib.sha256(key.encode()).hexdigest()[:16]}", "kind": kind,
             "label": entries[0]["label"], "count": len(entries), "members": entries}
        if kind in ('document', 'document_content'):
            g['different_applicants'] = len({cnp for cid2 in members for cnp in case_cnps.get(cid2, ())}) > 1
        if kind == "person":                           # same CNP, different names across cases: identity reuse
            per_case = {n for case_names in names.get(key, {}).values() for n in case_names if n}
            g["names_differ"] = len(per_case) > 1
            # cases holding documents of two different people (two valid CNPs)
            g["mixed_cases"] = [m["case_id"] for m in entries if len(case_cnps.get(m["case_id"], ())) > 1]
        groups.append(g)
    groups.sort(key=lambda g: (KIND_ORDER[g["kind"]], -g["count"], g["id"]))
    reviews = _reviews()
    for g in groups:
        r = reviews.get(g["id"])
        # a review holds only while the members are the same; a new case in the link reopens it
        g["review"] = r if r and r["members"] == ",".join(m["case_id"] for m in g["members"]) else None
    # how strongly two cases are tied: number of distinct link kinds between them
    pair: dict[tuple, set] = defaultdict(set)
    for g in groups:
        ids = [m["case_id"] for m in g["members"]]
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                pair[(a, b)].add(g["kind"])
    strength = {cid: 0 for cid in (m["case_id"] for g in groups for m in g["members"])}
    for (a, b), kinds in pair.items():
        strength[a] = max(strength[a], len(kinds))
        strength[b] = max(strength[b], len(kinds))
    for c in cases:
        c["link_strength"] = strength.get(c["id"], 0)
    linked = {m["case_id"] for g in groups for m in g["members"]}
    return {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "cases": cases, "groups": groups,
            "stats": {"analyzed": len(cases), "available": total, "linked_cases": len(linked),
                      "shared_accounts": sum(g["kind"] == "account" for g in groups),
                      "shared_employers": sum(g["kind"] == "employer" for g in groups),
                      "shared_documents": sum(g["kind"] == "document" for g in groups),
                      "shared_content": sum(g["kind"] == "document_content" for g in groups),
                      "shared_templates": sum(g["kind"] == "template" for g in groups),
                      "shared_persons": sum(g["kind"] == "person" for g in groups),
                      "unreviewed": sum(g["review"] is None for g in groups)},
            "limited": total > len(cases), "limit": MAX_CASES}


def network() -> dict:
    """Latest saved analysis per case, read in one transaction so versions do not mix."""
    with store.connect() as con:
        total = con.execute("SELECT COUNT(DISTINCT case_id) FROM results").fetchone()[0]
        rows = [dict(r) for r in con.execute("""
            SELECT c.case_id, c.description, r.run_id, r.created_at, r.result_json
            FROM cases c JOIN results r ON r.run_id=(SELECT rr.run_id FROM results rr
              WHERE rr.case_id=c.case_id ORDER BY rr.created_at DESC, rr.rowid DESC LIMIT 1)
            ORDER BY r.created_at DESC, c.case_id LIMIT ?""", (MAX_CASES,))]
    return build_network(rows, total)


def _reviews() -> dict:
    with store.connect() as con:
        con.executescript(REVIEWS)
        return {r["group_id"]: dict(r) for r in con.execute("SELECT * FROM network_reviews")}


def review(group_id: str, status: str, note: str, by: str) -> dict:
    if status not in ("explained", "escalated", "open"):
        raise ValueError("status invalid")
    g = next((x for x in network()["groups"] if x["id"] == group_id), None)
    if not g:
        raise KeyError(group_id)
    with store.connect() as con:
        con.executescript(REVIEWS)
        if status == "open":
            con.execute("DELETE FROM network_reviews WHERE group_id=?", (group_id,))
        else:
            con.execute("INSERT OR REPLACE INTO network_reviews VALUES (?,?,?,?,?,?)",
                        (group_id, status, note.strip()[:500], by, datetime.now(timezone.utc).isoformat(timespec="seconds"),
                         ",".join(m["case_id"] for m in g["members"])))
    return {"group_id": group_id, "status": status}
