"""Entity resolution: identifiers first, names second.

A name match alone never establishes identity for the applicant (R02 needs a
CNP or IBAN link). For employers a strong name match is accepted where no CUI
is printed (bank counterparties), but a CUI conflict always wins over names.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from casegraph import romania as ro
from casegraph.config import load_config
from casegraph.models import Claim, Entity, EntityLink, Transaction

LEGAL_FORMS = {"sc", "srl", "sa", "snc", "pfa", "ii", "scs"}


def name_tokens(name: str, org: bool = False) -> list[str]:
    s = ro.fold(name)
    s = re.sub(r"\bs\.?\s?c\.?\b", " sc ", s)
    s = re.sub(r"\bs\.?\s?r\.?\s?l\.?", " srl ", s)
    s = re.sub(r"\bs\.?\s?a\.?(?=\s|$)", " sa ", s)
    toks = re.findall(r"[a-z0-9]+", s)
    if org:
        toks = [t for t in toks if t not in LEGAL_FORMS]
    return toks


def name_similarity(a: str, b: str, org: bool = False) -> float:
    ta, tb = name_tokens(a, org), name_tokens(b, org)
    if not ta or not tb:
        return 0.0
    if sorted(ta) == sorted(tb):
        return 1.0
    return SequenceMatcher(None, " ".join(sorted(ta)), " ".join(sorted(tb))).ratio()


def name_level(sim: float) -> str:
    cfg = load_config()["entity_resolution"]
    if sim >= cfg["strong_name_similarity"]:
        return "strong"
    if sim >= cfg["weak_name_similarity"]:
        return "weak"
    return "none"


@dataclass
class Resolution:
    entities: list[Entity] = field(default_factory=list)
    links: list[EntityLink] = field(default_factory=list)
    person_level: dict[str, str] = field(default_factory=dict)     # doc_id -> level
    employer_level: dict[str, str] = field(default_factory=dict)   # doc_id -> level
    employer_names: list[str] = field(default_factory=list)


PERSON_DOCS = ("employment_contract", "salary_certificate", "payslip", "addendum")
EMPLOYER_DOCS = ("salary_certificate", "payslip", "addendum")


def resolve(claims: list[Claim], name_only: bool = False) -> Resolution:
    """`name_only=True` is ablation A2: ignore identifiers, match on raw names."""
    by_doc: dict[str, dict[str, Claim]] = {}
    for c in claims:
        by_doc.setdefault(c.doc_id, {})[c.key] = c
    doc_type = {c.doc_id: c.doc_type for c in claims}
    res = Resolution()

    # --- applicant
    anchor = next((d for d, t in doc_type.items() if t == "id_record"), None)
    a = by_doc.get(anchor, {})
    person = Entity(entity_id="person:applicant", kind="person",
                    identifiers={k: a[k].value for k in ("cnp", "iban") if k in a},
                    names=[a["person_name"].value] if "person_name" in a else [])
    for doc_id, cl in by_doc.items():
        t = doc_type[doc_id]
        if t not in PERSON_DOCS and t != "bank_statement":
            continue
        nm = cl.get("person_name") or cl.get("holder_name")
        level, reason = "none", "no person mention"
        if nm and person.names:
            sim = name_similarity(nm.value, person.names[0])
            level, reason = name_level(sim), f"name similarity {sim:.2f}"
            if name_only:
                level = "strong" if ro.fold(nm.value) == ro.fold(person.names[0]) else "conflict"
                reason = "raw name equality" if level == "strong" else "raw names differ"
        if not name_only:
            ident = "cnp" if t != "bank_statement" else "iban"
            if ident in cl and ident in person.identifiers:
                if cl[ident].value == person.identifiers[ident]:
                    level, reason = "identifier", f"{ident.upper()} matches KYC record"
                else:
                    level, reason = "conflict", f"{ident.upper()} differs from KYC record"
        res.person_level[doc_id] = level
        res.links.append(EntityLink(a=person.entity_id, b=doc_id, level=level, reason=reason))
        if nm:
            person.claim_ids.append(nm.claim_id)
            if nm.value not in person.names:
                person.names.append(nm.value)
    res.entities.append(person)

    # --- employer (anchored on the employment contract)
    contract = next((d for d, t in doc_type.items() if t == "employment_contract"), None)
    k = by_doc.get(contract, {})
    employer = Entity(entity_id="org:employer", kind="organization",
                      identifiers={"cui": ro.normalize_cui(k["employer_cui"].value)} if "employer_cui" in k else {},
                      names=[k["employer_name"].value] if "employer_name" in k else [])
    for doc_id, cl in by_doc.items():
        if doc_type[doc_id] not in EMPLOYER_DOCS:
            continue
        nm, cui = cl.get("employer_name"), cl.get("employer_cui")
        level, reason = "none", "no employer mention"
        if nm and employer.names:
            sim = name_similarity(nm.value, employer.names[0], org=True)
            level, reason = name_level(sim), f"name similarity {sim:.2f} (legal form ignored)"
            if name_only:
                level = "strong" if nm.value == employer.names[0] else "conflict"
                reason = "raw name equality" if level == "strong" else "raw names differ"
        if not name_only and cui and "cui" in employer.identifiers:
            if ro.normalize_cui(cui.value) == employer.identifiers["cui"]:
                level, reason = "identifier", "CUI matches contract"
            else:
                level, reason = "conflict", "CUI differs from contract"
        res.employer_level[doc_id] = level
        res.links.append(EntityLink(a=employer.entity_id, b=doc_id, level=level, reason=reason))
        if nm and nm.value not in employer.names and level in ("identifier", "strong"):
            employer.names.append(nm.value)
    res.entities.append(employer)
    res.employer_names = employer.names
    return res


def is_employer_tx(tx: Transaction, employer_names: list[str], name_only: bool = False) -> bool:
    """A credit is attributed to the employer if the employer's core name tokens
    all appear in the transaction text."""
    if tx.amount <= 0:
        return False
    if name_only:
        return any(n in tx.counterparty for n in employer_names)
    text = set(name_tokens(tx.counterparty))
    for n in employer_names:
        core = name_tokens(n, org=True)
        if core and all(t in text for t in core):
            return True
    return False
