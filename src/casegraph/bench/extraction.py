"""Score extraction against truth claims and transactions.

    python -m casegraph.bench.extraction data/synthetic/dev data/heldout/test
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

from casegraph.extract.pdf_parser import extract_case
from casegraph.romania import fold


def score_case(case_dir: Path, exs=None) -> dict:
    exs = exs if exs is not None else extract_case(case_dir.name, case_dir / "docs")
    got = {(e.document.filename, c.key): c.value for e in exs for c in e.claims}
    truth = json.loads((case_dir / "truth/claims.json").read_text())
    res = Counter()
    misses = []
    for t in truth:
        v = got.get((t["doc_file"], t["key"]))
        res["claims_total"] += 1
        if v is None:
            res["claims_missing"] += 1
            misses.append(f"{t['doc_file']}:{t['key']} missing")
        elif v == t["value"] or (_num(v) is not None and _num(v) == _num(t["value"])):
            res["claims_correct"] += 1
        elif t["key"] in ("person_name", "holder_name", "employer_name") and fold(v) == fold(t["value"]):
            res["claims_correct"] += 1        # same name; only diacritics read differently (matching is diacritic-insensitive)
            res["claims_diacritics_only"] += 1
        else:
            res["claims_wrong"] += 1
            misses.append(f"{t['doc_file']}:{t['key']} got {v!r} want {t['value']!r}")
    got_tx = Counter((tx.booked_on.isoformat(), tx.amount) for e in exs for tx in e.transactions)
    for t in json.loads((case_dir / "truth/transactions.json").read_text()):
        res["tx_total"] += 1
        key = (t["booked_on"], Decimal(t["amount"]))
        if got_tx[key] > 0:
            got_tx[key] -= 1
            res["tx_correct"] += 1
        else:
            misses.append(f"tx {key} missing")
    res["tx_extra"] = sum(got_tx.values())
    types_ok = all(e.doc_type == e.path.stem.split("_", 1)[1] for e in exs)
    res["docs_total"] += len(exs)
    res["docs_classified"] += sum(e.doc_type == e.path.stem.split("_", 1)[1] for e in exs)
    return {"counts": res, "misses": misses, "types_ok": types_ok}


def _num(s):
    try:
        return Decimal(s)
    except Exception:
        return None


def score_split(root: Path) -> tuple[Counter, list[str]]:
    total, misses = Counter(), []
    for case_dir in sorted(p.parent for p in root.rglob("case.json")):
        r = score_case(case_dir)
        total.update(r["counts"])
        misses += [f"{case_dir.name}: {m}" for m in r["misses"]]
    return total, misses


def main():
    args = sys.argv[1:]
    out = None
    if "--out" in args:
        i = args.index("--out")
        out = args[i + 1]
        args = args[:i] + args[i + 2:]
    results = {}
    for root in args:
        c, misses = score_split(Path(root))
        print(f"\n== {root}")
        print(f"documents classified: {c['docs_classified']}/{c['docs_total']}")
        print(f"claims correct: {c['claims_correct']}/{c['claims_total']} "
              f"({100 * c['claims_correct'] / max(c['claims_total'], 1):.1f}%), "
              f"missing {c['claims_missing']}, wrong {c['claims_wrong']}"
              f" (of the correct: {c['claims_diacritics_only']} names differ only in diacritics)")
        print(f"transactions found: {c['tx_correct']}/{c['tx_total']}, extra {c['tx_extra']}")
        results[root] = {k: v for k, v in c.items()}
        for m in [x for x in misses if "missing" not in x][:25]:
            print("  -", m)

    if out:
        import json as _json
        Path(out).write_text(_json.dumps(results if len(results) > 1 else next(iter(results.values())), indent=1))


if __name__ == "__main__":
    main()
