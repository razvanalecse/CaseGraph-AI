"""Learned choice of the income and spending totals among table candidates (free: a linear model, no LLM).

The rules propose every amount in every total-income / total-expenditure row of the likely statement pages;
each candidate is described by layout features (year header, fund-total column, prior-year column, page rank,
explicit label, net result printed, ...). A logistic model, trained on the Kleister train split and the dev
items used for rule development, scores them; the best candidate per field is taken.

    python -m casegraph.bench.kleister_rank train            # writes reports/kleister_ranker.json
"""
from __future__ import annotations

import json
import math
import re
import sys
from decimal import Decimal
from pathlib import Path

import pymupdf

from casegraph.bench import kleister as k
from casegraph.config import ROOT

WEIGHTS = ROOT / "reports" / "kleister_ranker.json"
KINDS = {"income_annually_in_british_pounds": k.LOOSE_INC, "spending_annually_in_british_pounds": k.LOOSE_SPEND}
BROAD = {"income_annually_in_british_pounds": re.compile(r"\b(income|incoming|receipts|revenue|turnover|sales)\b", re.I),
         "spending_annually_in_british_pounds": re.compile(r"\b(expenditure|expended|payments|expenses|costs|outgoing)\b", re.I)}
OTHER = {"income_annually_in_british_pounds": "spending_annually_in_british_pounds",
         "spending_annually_in_british_pounds": "income_annually_in_british_pounds"}


def _onehot(name: str, v: int, top: int) -> dict:
    return {f"{name}={min(v, top)}": 1.0}


def candidates(path: Path, pages: list[str], report_date: str | None) -> dict[str, list[dict]]:
    """field -> [{"value": Decimal, "f": {feature: value}}]"""
    year = report_date[:4] if report_date else None
    out = {f: [] for f in KINDS}
    strict = k.extract_financials(path, pages, report_date)
    printed = k.printed_amounts(pages)
    with pymupdf.open(path) as doc:
        for rank, i in enumerate(k.financial_pages(pages, k=10)):
            if i >= doc.page_count:
                continue
            page = doc[i]
            ptxt = page.get_text() if len(page.get_text("words")) >= 40 else pages[i]
            scale = k._page_scale(ptxt)
            rows = k._rows(page)
            labs = k._effective_labels(rows)
            title = ptxt[:600].lower()
            sofa = bool(re.search(r"statement of financial activities|income and expenditure|receipts and payments|"
                                  r"profit and loss", title))
            per_page = {f: [] for f in KINDS}
            for j, lab in enumerate(labs):
                if not rows[j][1]:
                    continue
                for field, rx in KINDS.items():
                    strict_lab = bool(rx.search(lab))
                    if not strict_lab and not BROAD[field].search(lab):
                        continue
                    ns = k._drop_note_refs(rows[j][1])
                    hdr = k._year_header(rows, j, year)
                    cur = k._current_column(ns, *hdr)
                    lay = k._current_column(ns, None)
                    own = re.sub(r"^[\W\d]+", "", rows[j][0]).strip()
                    vals = [n[1] for n in ns]
                    for c, (x, v) in enumerate(ns):
                        av = abs(v) * scale
                        if av < 100:
                            continue
                        f = {"bias": 1.0, "total_label": float(strict_lab), "starts_total": float(lab.lower().startswith("total")),
                             "hdr": float(hdr[0] is not None), "cur": float(cur is not None and cur[0] == x),
                             "lay": float(lay is not None and lay[0] == x),
                             "cur_hdr": float(cur is not None and cur[0] == x and hdr[0] is not None),
                             "is_sum": float(c >= 2 and abs(sum(vals[:c]) - vals[c]) <= 1),
                             "explicit": float(bool(rx.search(own))), "neg": float(v < 0), "scale": float(scale > 1),
                             "sofa": float(sofa), "receipts": float(bool(re.search(r"receipts|payments", lab, re.I))),
                             "subtotal": float(bool(re.search(r"sub", lab, re.I))),
                             "printed_log": math.log1p(printed.get(abs(v), 0) + printed.get(av, 0)),
                             "strict": float(bool(strict.get(field)) and Decimal(strict[field]) == av),
                             "strict_conf": float(bool(strict.get(field)) and Decimal(strict[field]) == av and bool(strict.get("_confirmed")))}
                        f |= _onehot("from_right", len(ns) - 1 - c, 3) | _onehot("ncols", len(ns), 5) | _onehot("rank", rank, 4)
                        f |= _onehot("col", c, 3)
                        per_page[field].append({"value": av, "x": x, "f": f, "page": i})
            # pairing features within the page: same column counterpart, plausible ratio, printed net
            for field in KINDS:
                for cand in per_page[field]:
                    mates = [m for m in per_page[OTHER[field]] if abs(m["x"] - cand["x"]) <= 25]
                    ratio = any(Decimal("0.2") <= cand["value"] / m["value"] <= 5 for m in mates if m["value"])
                    net = any((d := abs(cand["value"] - m["value"])) > 0 and (d in printed or (d % 1000 == 0 and d / 1000 in printed))
                              for m in mates)
                    cand["f"] |= {"mate": float(bool(mates)), "ratio_ok": float(ratio), "net_printed": float(net)}
                out[field] += per_page[field]
    # document-level features: size rank among the field's candidates, prior-year column membership
    for field, cs in out.items():
        prior = {c["value"] for c in cs if c["f"].get("from_right=0") and c["f"].get("ncols=2", 0) + c["f"].get("ncols=4", 0)}
        by_size = sorted({c["value"] for c in cs}, reverse=True)
        counts: dict[Decimal, int] = {}
        for c in cs:
            counts[c["value"]] = counts.get(c["value"], 0) + 1
        for c in cs:
            c["f"] |= _onehot("size_rank", by_size.index(c["value"]), 3)
            c["f"]["repeats_log"] = math.log1p(counts[c["value"]] - 1)
            c["f"]["last_col_of_2or4"] = float(c["value"] in prior)
    return out


def score(f: dict, w: dict) -> float:
    return sum(w.get(n, 0.0) * v for n, v in f.items())


def pick(cands: list[dict], w: dict) -> tuple[Decimal | None, float]:
    """Best candidate value and its probability; candidates with the same value pool their evidence (max)."""
    best, bp = None, -1.0
    for c in cands:
        p = 1 / (1 + math.exp(-max(min(score(expand(c["f"]), w), 30), -30)))
        if p > bp:
            best, bp = c["value"], p
    return best, bp


def load_weights() -> dict | None:
    try:
        return json.loads(WEIGHTS.read_text())
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ training

def _dataset(specs: list[tuple[str, int, int]]):
    docs = []
    for split, start, n in specs:
        for name, truth in k.items(start, n, split):
            try:
                path = k.fetch(name)
                pages = k.read_text(path)
            except Exception:
                continue
            rd = k.extract_rules(pages).get("report_date")
            cs = candidates(path, pages, rd)
            docs.append({"doc": name, "truth": truth, "cands": cs})
    return docs


CROSS = ["total_label", "cur_hdr", "cur", "lay", "is_sum", "explicit", "sofa", "strict_conf", "ratio_ok", "net_printed"]


def expand(f: dict) -> dict:
    """Pairwise products of the main indicators, so the linear model can express "total row AND year column"."""
    g = dict(f)
    for i, a in enumerate(CROSS):
        for b in CROSS[i + 1:]:
            if f.get(a) and f.get(b):
                g[f"{a}&{b}"] = f[a] * f[b]
    return g


def train(docs, epochs: int = 400, lr: float = 0.5, l2: float = 1e-3) -> dict:
    """Listwise (softmax over each document's candidates for a field) logistic training."""
    import numpy as np
    groups = []
    for d in docs:
        for field, cs in d["cands"].items():
            t = d["truth"].get(field)
            if t is None or not cs:
                continue
            ys = [abs(c["value"] - Decimal(t)) < 1 for c in cs]
            if any(ys):
                groups.append(([expand(c["f"]) for c in cs], ys))
    names = sorted({n for fs, _ in groups for f in fs for n in f})
    ix = {n: i for i, n in enumerate(names)}
    mats = []
    for fs, ys in groups:
        X = np.zeros((len(fs), len(names)))
        for r, f in enumerate(fs):
            for n, v in f.items():
                X[r, ix[n]] = v
        y = np.array(ys, dtype=float)
        mats.append((X, y / y.sum()))
    w = np.zeros(len(names))
    for _ in range(epochs):
        g = np.zeros_like(w)
        for X, y in mats:
            z = X @ w
            p = np.exp(z - z.max()); p /= p.sum()
            g += X.T @ (p - y)
        w -= lr * (g / len(mats) + l2 * w)
    return dict(zip(names, map(float, w)))


def evaluate(docs, w) -> dict:
    res = {f: [0, 0] for f in KINDS}                  # correct, total
    for d in docs:
        for field, cs in d["cands"].items():
            t = d["truth"].get(field)
            if t is None:
                continue
            res[field][1] += 1
            v, _ = pick(cs, w)
            res[field][0] += int(v is not None and abs(v - Decimal(t)) < 1)
    return res


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "train"
    import os
    tr_specs = [("train", 0, int(os.environ.get("RANK_TRAIN_N", "600")))]
    dev_specs = [("dev-0", 0, 240)]
    import pickle
    cache = ROOT / "data" / "external" / "kleister" / f"rank_cache_{tr_specs[0][2]}.pkl"
    if cache.exists() and cmd != "rebuild":
        data = pickle.loads(cache.read_bytes())
    else:
        data = {"train": _dataset(tr_specs), "dev": _dataset(dev_specs)}
        cache.write_bytes(pickle.dumps(data))
    if cmd in ("train", "rebuild", "cv"):
        w_tr = train(data["train"])
        print("trained on train, evaluated on dev:", evaluate(data["dev"], w_tr))
        w_dev = train(data["dev"])
        print("trained on dev, evaluated on train:", evaluate(data["train"], w_dev))
        w = train(data["train"] + data["dev"])
        print("all, in-sample:", evaluate(data["train"] + data["dev"], w))
        if cmd != "cv":
            WEIGHTS.write_text(json.dumps(w, indent=1))
            print("weights ->", WEIGHTS)


if __name__ == "__main__":
    main()
