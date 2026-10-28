"""Official register lookup for UK charities (Charity Commission public extract), the counterpart of
checking a company's CUI against ONRC/ANAF for Romanian documents.

The register validates a charity number (it must exist) and gives the registered name. Only numbers and
names are used: the register's financial figures cover the latest year, not the report being read.

    data/external/charity_register/publicextract.charity.txt  (download: see README)
"""
from __future__ import annotations

import csv
import re
import sys
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from casegraph.config import ROOT

REGISTER = ROOT / "data" / "external" / "charity_register" / "publicextract.charity.txt"
OTHER_NAMES = REGISTER.with_name("publicextract.charity_other_names.txt")
STOP = {"the", "of", "and", "for", "in", "a", "an", "&", "ltd", "limited", "cio", "trust", "charity", "charitable"}


def key(name: str) -> str:
    n = re.sub(r"[^a-z0-9 ]", " ", name.lower().replace("&", " and ").replace("’", "'").replace("'", ""))
    return " ".join(w for w in n.split() if w not in ("the", "ltd", "limited", "cio", "incorporated"))


def tokens(name: str) -> set[str]:
    return {w for w in key(name).split() if w not in STOP and len(w) > 1}


@lru_cache(maxsize=1)
def load() -> dict[str, dict]:
    """registered charity number -> {name, status, removed}, main charities only (no linked subsidiaries)."""
    out: dict[str, dict] = {}
    if not REGISTER.exists():
        return out
    csv.field_size_limit(sys.maxsize)
    with REGISTER.open(encoding="utf-8-sig", errors="replace", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if row.get("linked_charity_number") not in ("0", "", None):
                continue
            num = (row.get("registered_charity_number") or "").strip()
            if num:
                out[num] = {"name": (row.get("charity_name") or "").strip(), "status": row.get("charity_registration_status"),
                            "removed": row.get("date_of_removal"), "aliases": []}
    if OTHER_NAMES.exists():                         # previous and working names: reports print the name of their year
        with OTHER_NAMES.open(encoding="utf-8-sig", errors="replace", newline="") as f:
            for row in csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
                num = (row.get("registered_charity_number") or "").strip()
                if num in out and row.get("charity_name"):
                    out[num]["aliases"].append(row["charity_name"].strip())
    return out


@lru_cache(maxsize=1)
def name_index() -> dict[str, set]:
    idx: dict[str, set] = {}
    for num, e in load().items():
        for n in [e["name"], *e["aliases"]]:
            idx.setdefault(key(n), set()).add(num)
    return idx


def clean(name: str) -> str:
    """Drop a trailing acronym in brackets when it spells the initials ("Davis Estate Community Centre (DECC)"),
    keep real qualifiers ("New Life Church (Redcar)")."""
    name = re.sub(r"^(?:contact|name(?:\s+of\s+(?:the\s+)?charity)?|charity(?:\s+name)?|organisation)\s*[:\-]\s*", "",
                  name.strip(), flags=re.I)
    m = re.match(r"^(.*?)\s*\(([A-Za-z]{2,8})\)\s*$", name.strip())
    if not m:
        return name.strip()
    initials = "".join(w[0] for w in re.findall(r"[A-Za-z]+", m.group(1)) if w.lower() not in ("of", "and", "the", "for"))
    return m.group(1) if m.group(2).lower() in (initials.lower(), initials.lower()[:len(m.group(2))]) else name.strip()


def similarity(a: str, b: str) -> float:
    ta, tb = tokens(a), tokens(b)
    if not ta or not tb:
        return 0.0
    jac = len(ta & tb) / len(ta | tb)
    return max(jac, SequenceMatcher(None, key(a), key(b)).ratio() * 0.9)


def title(name: str) -> str:
    small = {"of", "and", "the", "for", "in", "on", "at", "to"}
    words = name.lower().split()
    return " ".join(w if (i and w in small) else w[:1].upper() + w[1:] for i, w in enumerate(words))


def digit_variants(num: str):
    """Numbers one OCR slip away: one digit replaced, or two adjacent digits swapped."""
    for i, ch in enumerate(num):
        for d in "0123456789":
            if d != ch:
                yield num[:i] + d + num[i + 1:]
    for i in range(len(num) - 1):
        yield num[:i] + num[i + 1] + num[i] + num[i + 2:]


def resolve(number: str | None, names: list[str], text: str) -> dict:
    """Best register entry for a document, from a candidate number, candidate names and the full text.
    Returns {"number", "name", "how"} or {} when the register cannot confirm anything."""
    reg = load()
    if not reg:
        return {}
    low = key(text[:200000])
    names = [n for n in names if n]

    def name_score(entry_name: str) -> float:
        entry_name = clean(entry_name)
        s = max((similarity(entry_name, n) for n in names), default=0.0)
        k = key(entry_name)
        if len(k) >= 8 and k in low:
            s = max(s, 0.95)                        # the registered name is printed in the report
        return s

    def best_name(num: str) -> tuple[str, float]:
        e = reg[num]
        options = [e["name"], *e["aliases"]]
        scored = [(n, name_score(n)) for n in options]
        top = max(scored, key=lambda x: x[1])
        if top[1] <= name_score(e["name"]) + 0.05:   # no alias is clearly better supported: keep the current name
            top = (e["name"], name_score(e["name"]))
        return title(clean(top[0])), top[1]

    # other registered charities whose number and name are both printed: the report mentions several bodies
    printed_nums = {m for m in re.findall(r"(?<!\d)(\d{6,7})(?!\d)", text)} & reg.keys()
    others = [c for c in printed_nums if c != number and len(key(reg[c]["name"])) >= 8 and key(reg[c]["name"]) in low]

    if number and number in reg:
        nm, sc = best_name(number)
        if sc >= 0.5 or not names:
            return {"number": number, "name": nm, "how": "număr confirmat în registru", "score": sc, "ambiguous": bool(others)}
    # a misread number: a one-digit variant that exists and whose name matches the document
    if number:
        best = max(((v, name_score(reg[v]["name"])) for v in digit_variants(number) if v in reg), key=lambda x: x[1], default=None)
        if best and best[1] >= 0.8:
            return {"number": best[0], "name": best_name(best[0])[0], "how": "număr corectat (o cifră citită greșit)", "score": best[1]}
    # numbers printed anywhere in the report that exist in the register with a matching name
    cands = {m for m in re.findall(r"(?<!\d)(\d{6,7})(?!\d)", text)} & reg.keys()
    scored = sorted(((c, name_score(reg[c]["name"])) for c in cands), key=lambda x: -x[1])
    if scored and scored[0][1] >= 0.8 and (len(scored) == 1 or scored[0][1] - scored[1][1] >= 0.2):
        c = scored[0][0]
        return {"number": c, "name": best_name(c)[0], "how": "număr găsit în text și confirmat prin nume", "score": scored[0][1]}
    # no usable number: the exact name, unique in the register
    for n in names:
        hits = name_index().get(key(n), set())
        if len(hits) == 1:
            c = next(iter(hits))
            return {"number": c, "name": best_name(c)[0], "how": "găsit în registru după numele exact", "score": 1.0}
    # still nothing: a registered name printed in the report, on the first pages (title, running headers)
    found = printed_register_names(text[:20000]) if not number else []
    if found:
        (c, n_key, count), *rest = found
        title_page = key(text[:3000])
        if count >= 2 and (not rest or rest[0][2] < count) and n_key in title_page:
            return {"number": c, "name": best_name(c)[0], "how": "nume din registru tipărit în raport", "score": 0.9}
    return {}


def printed_register_names(text: str) -> list[tuple[str, str, int]]:
    """Registered names (3+ words) printed in the text: [(number, name key, times printed)], most printed and
    longest first. Exact word n-grams looked up in the register's name index."""
    idx = name_index()
    words = key(text).split()
    seen: dict[str, int] = {}
    for i in range(len(words)):
        for n in range(3, 11):
            if i + n > len(words):
                break
            k_ = " ".join(words[i:i + n])
            if k_ in idx:
                seen[k_] = seen.get(k_, 0) + 1
    out = [(next(iter(idx[k_])), k_, c) for k_, c in seen.items() if len(idx[k_]) == 1 and len(k_) >= 12]
    # a shorter name inside a longer printed one is the same mention
    out = [o for o in out if not any(o[1] != p[1] and o[1] in p[1] for p in out)]
    return sorted(out, key=lambda o: (-o[2], -len(o[1])))
