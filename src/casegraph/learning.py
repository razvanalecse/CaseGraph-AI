"""The agent that learns from the analyst's corrections.

When an analyst corrects a value, two things are kept:
  * the correction itself, for that exact file (by SHA-256): the case uses the analyst's value from now on;
  * when the corrected value is printed in the document, the label it is printed after ("Venit net lunar:",
    "Salariu de încadrare") for that document type: a learned reading rule. Every later document of the same
    type that prints that label is read with it, so the same correction is never needed twice.

Learned values are marked as such (extractor "learned"), cite the line they come from like any other value,
and still go through all the cross-document checks. Rules can be listed and removed.
"""
from __future__ import annotations

import re
import threading
from datetime import datetime

from casegraph import romania as ro, store

SCHEMA = """
CREATE TABLE IF NOT EXISTS learned_rules (id INTEGER PRIMARY KEY AUTOINCREMENT, doc_type TEXT, key TEXT, anchor TEXT, vtype TEXT,
  example TEXT, created_by TEXT, created_at TEXT, hits INTEGER DEFAULT 0, UNIQUE(doc_type, key, anchor));
CREATE TABLE IF NOT EXISTS corrections (id INTEGER PRIMARY KEY AUTOINCREMENT, case_id TEXT, doc_id TEXT, sha256 TEXT, key TEXT,
  old_value TEXT, value TEXT, rule_id INTEGER, created_by TEXT, created_at TEXT);
"""
ENABLED = False                  # switched on by the running app; tests and benchmarks read documents untouched
_lock = threading.Lock()
_cache: dict | None = None
MINUTES_PER_FIELD = 2.0          # an analyst finding and retyping one wrongly read field (same assumption as the efficiency page)


def init() -> None:
    with store.connect() as con:
        con.executescript(SCHEMA)


def _load() -> dict:
    global _cache
    with _lock:
        if _cache is None:
            init()
            with store.connect() as con:
                rules = [dict(r) for r in con.execute("SELECT * FROM learned_rules")]
                overrides = {}
                for r in con.execute("SELECT sha256, key, value FROM corrections ORDER BY id"):
                    overrides[(r["sha256"], r["key"])] = r["value"]
            _cache = {"rules": rules, "overrides": overrides}
        return _cache


def _invalidate() -> None:
    global _cache
    with _lock:
        _cache = None


def _vtype(doc_type: str, key: str) -> str:
    from casegraph.extract.pdf_parser import SPECS
    spec = SPECS.get(doc_type, {}).get(key)
    return spec[0] if spec else "text"


def _parse(vtype: str, raw: str) -> str | None:
    from casegraph.extract.values import parse_date, parse_money, parse_month
    raw = raw.strip(" :;,")
    if not raw:
        return None
    if vtype == "money":
        v = parse_money(raw)
        return f"{v:.2f}" if v is not None else None
    if vtype == "date":
        d = parse_date(raw)
        return d.isoformat() if d else None
    if vtype == "month":
        return parse_month(raw)
    if vtype in ("cnp", "iban"):
        v = re.sub(r"\s", "", raw.upper())
        return v or None
    return raw[:120]


def _same(vtype: str, a: str, b: str) -> bool:
    if vtype == "money":
        try:
            return abs(float(a) - float(b)) < 0.01
        except ValueError:
            return False
    return ro.fold(a.strip().lower()) == ro.fold(b.strip().lower())


def _anchor_for(lines, vtype: str, value: str) -> tuple[str, str] | None:
    """The label printed before the corrected value, on the line where the value appears."""
    from casegraph.extract.pdf_parser import norm_label
    for line in lines:
        text = line.text
        # try every split point: label = text before, value = text after
        # the longest label wins: try split points from the right, so "Drepturi bănești nete:" beats "Drepturi"
        for m in reversed(list(re.finditer(r"[:\-–]\s*|\s{2,}|\s", text))):
            label, rest = text[:m.start()], text[m.end():]
            parsed = _parse(vtype, rest.split("  ")[0]) if rest else None
            if parsed and _same(vtype, parsed, value):
                anchor = norm_label(label)
                if 2 <= len(anchor) <= 60 and re.search(r"[a-z]{3}", anchor):
                    return anchor, text
    return None


def correct(case_id: str, doc_path, doc_id: str, key: str, value: str, user: str) -> dict:
    """Record a correction; learn a reading rule when the value is printed after a label."""
    from casegraph.extract.pdf_parser import extract_document
    import hashlib
    init()
    ex = extract_document(case_id, doc_path)
    vtype = _vtype(ex.doc_type, key)
    norm = _parse(vtype, value) or value.strip()
    old = next((c.value for c in ex.claims if c.key == key), None)
    sha = hashlib.sha256(doc_path.read_bytes()).hexdigest()
    found = _anchor_for(ex.lines, vtype, norm)
    rule_id = None
    now = datetime.now().isoformat(timespec="seconds")
    with store.connect() as con:
        if found:
            con.execute("INSERT OR IGNORE INTO learned_rules (doc_type, key, anchor, vtype, example, created_by, created_at) VALUES (?,?,?,?,?,?,?)",
                        (ex.doc_type, key, found[0], vtype, found[1][:160], user, now))
            rule_id = con.execute("SELECT id FROM learned_rules WHERE doc_type=? AND key=? AND anchor=?", (ex.doc_type, key, found[0])).fetchone()["id"]
        con.execute("INSERT INTO corrections (case_id, doc_id, sha256, key, old_value, value, rule_id, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (case_id, doc_id, sha, key, old, norm, rule_id, user, now))
    _invalidate()
    from casegraph import security
    security.audit(user, "correction_learned" if rule_id else "correction", case_id, {"doc": doc_id, "key": key, "rule": rule_id})
    return {"doc_type": ex.doc_type, "key": key, "old": old, "value": norm, "learned": bool(found),
            "anchor": found[0] if found else None, "rule_id": rule_id}


def apply(ex) -> int:
    """Apply learned rules and corrections to a fresh extraction. Returns how many values it set."""
    from casegraph.extract.pdf_parser import norm_label, split_row
    if not ENABLED:
        return 0
    data = _load()
    if not data["rules"] and not data["overrides"]:
        return 0
    set_n, hits = 0, []
    for rule in (r for r in data["rules"] if r["doc_type"] == ex.doc_type):
        for line in ex.lines:
            pair = split_row(line)
            label, raw = pair if pair else (None, None)
            if not label or norm_label(label) != rule["anchor"]:
                # labels without a separator: the anchor at the start of the line
                t = norm_label(line.text)
                if not t.startswith(rule["anchor"] + " "):
                    continue
                cut = len(rule["anchor"].split())
                raw = " ".join(line.text.split()[cut:])
            v = _parse(rule["vtype"], raw or "")
            if not v:
                continue
            cur = next((c for c in ex.claims if c.key == rule["key"]), None)
            if cur and _same(rule["vtype"], cur.value, v):
                break
            if cur:
                ex.claims.remove(cur)
            ex.add(rule["key"], v, line, extractor="learned")
            hits.append(rule["id"]); set_n += 1
            break
    sha = ex.document.sha256
    for (s, key), value in data["overrides"].items():
        if s != sha:
            continue
        cur = next((c for c in ex.claims if c.key == key), None)
        if cur and cur.value == value:
            continue
        line = next((l for l in ex.lines if value in l.text.replace(" ", "") or value in l.text), ex.lines[0] if ex.lines else None)
        if line is None:
            continue
        if cur:
            ex.claims.remove(cur)
        ex.add(key, value, line, extractor="operator")
        set_n += 1
    if hits:
        with store.connect() as con:
            for rid in hits:
                con.execute("UPDATE learned_rules SET hits = hits + 1 WHERE id=?", (rid,))
    return set_n


def overview() -> dict:
    init()
    with store.connect() as con:
        rules = [dict(r) for r in con.execute("SELECT * FROM learned_rules ORDER BY id DESC")]
        n_corr = con.execute("SELECT COUNT(*) n FROM corrections").fetchone()["n"]
    hits = sum(r["hits"] for r in rules)
    return {"rules": rules, "corrections": n_corr, "auto_applied": hits,
            "minutes_saved": round(hits * MINUTES_PER_FIELD, 1), "minutes_per_field": MINUTES_PER_FIELD}


def forget(rule_id: int, user: str) -> None:
    with store.connect() as con:
        con.execute("DELETE FROM learned_rules WHERE id=?", (rule_id,))
    _invalidate()
    from casegraph import security
    security.audit(user, "learned_rule_removed", None, {"rule": rule_id})


# ------------------------------------------------------------------ demo: an employer's new certificate template

DEMO_PREFIX = "Șablon nou de adeverință"
DEMO_PEOPLE = [("IONESCU MARIA", None, "7430"), ("POPA DAN", None, "6890")]


def _template_pdf(name: str, cnp: str, net: str, issued: str) -> bytes:
    """A fictitious salary certificate on a layout the parser has not seen: the pay is printed as
    "Drepturi bănești brute / nete", labels it does not know, so the declared income is not read."""
    import io
    import pymupdf
    doc = pymupdf.open()
    pg = doc.new_page(width=595, height=842)
    font = "helv"
    put = lambda y, t, s=10.5, x=72: pg.insert_text((x, y), t, fontsize=s, fontname=font)
    put(80, "TEHNOVA SOLUTIONS S.R.L.", 13)
    put(98, "CUI 41856209 · Str. Fabricii nr. 12, Cluj-Napoca", 9)
    put(150, "ADEVERINTA DE VENIT", 16, 210)
    put(200, f"Prin prezenta se adevereste ca {name}, CNP {cnp},")
    put(218, "este salariat(a) al societatii noastre cu contract individual de munca pe durata nedeterminata.")
    put(250, "Data angajarii: 03.02.2020")
    put(270, "Functia: specialist operatiuni")
    put(290, f"Drepturi banesti brute: {round(int(net) / 0.585):,} lei".replace(",", "."))
    put(310, f"Drepturi banesti nete: {int(net):,} lei".replace(",", "."))
    put(330, "Luna de referinta: septembrie 2026")
    put(360, f"Data emiterii: {issued}")
    put(420, "Director economic,                                   Administrator,", 10)
    buf = io.BytesIO(); doc.save(buf); return buf.getvalue()


def seed_demo() -> list[str]:
    """Two applicants with certificates from the same new employer template (fictitious)."""
    import random
    from datetime import date
    from casegraph import romania as ro_
    rng = random.Random(41)
    with store.connect() as con:
        have = [r["case_id"] for r in con.execute("SELECT case_id FROM cases WHERE description LIKE ?", (DEMO_PREFIX + "%",))]
    if len(have) >= 2:
        return have
    ids = []
    for (name, _, net), born, female in zip(DEMO_PEOPLE, (date(1991, 4, 12), date(1987, 11, 3)), (True, False)):
        cnp = ro_.make_cnp(rng, born, female)
        pdf = _template_pdf(name, cnp, net, "06.10.2026")
        cid, _ = store.create_upload_case([("adeverinta_tehnova.pdf", pdf)], date(2026, 10, 8), False, [],
                                          f"{DEMO_PREFIX} (TEHNOVA): {name.title()}", fictitious=True)
        ids.append(cid)
    return ids


def reset_demo() -> int:
    """Forget what was learned on the demo cases, so the demo can be shown again."""
    init()
    with store.connect() as con:
        ids = [r["case_id"] for r in con.execute("SELECT case_id FROM cases WHERE description LIKE ?", (DEMO_PREFIX + "%",))]
        if not ids:
            return 0
        q = ",".join("?" * len(ids))
        rules = {r["rule_id"] for r in con.execute(f"SELECT rule_id FROM corrections WHERE case_id IN ({q}) AND rule_id IS NOT NULL", ids)}
        con.execute(f"DELETE FROM corrections WHERE case_id IN ({q})", ids)
        for rid in rules:
            con.execute("DELETE FROM learned_rules WHERE id=?", (rid,))
        con.execute(f"DELETE FROM results WHERE case_id IN ({q})", ids)
    _invalidate()
    return len(ids)
