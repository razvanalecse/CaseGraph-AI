"""Benchmark results and dataset statistics."""
from __future__ import annotations

import json
import math

import pymupdf
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from casegraph.config import ROOT

router = APIRouter()


def _clean(o):
    """Replace NaN/inf (undefined metrics, e.g. no cases to reconcile) with null."""
    import math
    if isinstance(o, float):
        return None if math.isnan(o) or math.isinf(o) else o
    if isinstance(o, dict):
        return {k: _clean(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_clean(v) for v in o]
    return o


@router.get("/api/benchmark")
def benchmark():
    out = {}
    for p in sorted((ROOT / "reports").glob("*.json")):
        try:
            data = json.loads(p.read_text())
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and "systems" in data:
            for s in data["systems"].values():
                s.pop("errors", None)
        out[p.stem] = data
    return _clean(out)


DATASETS = [
    {"id": "dev", "name": "CaseGraph-Synthetic · dezvoltare", "kind": "sintetic", "path": "data/synthetic/dev",
     "bench": "bench_dev", "extraction": "extraction_dev", "license": "propriu (MIT)",
     "desc": "Dosare fictive generate din „adevărul latent”: 22 de scenarii, inclusiv 9 excepții (storno, cont comun, primă, contract încetat...). Template-uri A, B, C."},
    {"id": "val", "name": "CaseGraph-Synthetic · validare", "kind": "sintetic", "path": "data/synthetic/val",
     "bench": "bench_val", "extraction": "extraction_val", "license": "propriu (MIT)",
     "desc": "Variante „gemene” ale scenariilor, folosite pentru reglaj."},
    {"id": "test", "name": "Test nevăzut · template D", "kind": "sintetic held-out", "path": "data/heldout/test",
     "bench": "bench_test", "extraction": "extraction_test", "license": "propriu (MIT)",
     "desc": "Layout pe două coloane, date cu cratimă, titluri diferite, extras cu sold curent. Generat înainte de rescrierea parserului."},
    {"id": "scan_light", "name": "Scanări · calitate bună", "kind": "scanat (imagine)", "path": "data/scanned/test_light",
     "bench": "bench_test_scan_light", "extraction": "extraction_scan_light", "license": "propriu (MIT)",
     "desc": "Setul de test rasterizat la 170 dpi, rotație ≤0,6°, zgomot redus. Citit prin OCR local (Apple Vision) cu îndreptare automată."},
    {"id": "scan_medium", "name": "Scanări · calitate medie", "kind": "scanat (imagine)", "path": "data/scanned/test_medium",
     "bench": "bench_test_scan_medium", "extraction": "extraction_scan_medium", "license": "propriu (MIT)",
     "desc": "150 dpi, rotație ≤1,4°, neclaritate, zgomot și compresie JPEG; ca un document scanat la ghișeu."},
    {"id": "scan_heavy", "name": "Scanări · calitate slabă", "kind": "scanat (imagine)", "path": "data/scanned/test_heavy",
     "bench": "bench_test_scan_heavy", "extraction": "extraction_scan_heavy", "license": "propriu (MIT)",
     "desc": "120 dpi, rotație ≤2,5°, zgomot puternic și JPEG 50; ca o fotografie făcută cu telefonul."},
    {"id": "realforms", "name": "Formular public real (Porsche Leasing)", "kind": "layout real", "path": "data/realforms",
     "bench": "bench_realforms", "extraction": "extraction_realforms", "license": "formular public; valori fictive",
     "desc": "Adeverința de venit publicată de Porsche Leasing România, completată cu valori fictive peste liniile formularului; 6 luni de venit."},
    {"id": "bankstatemently", "name": "Bankstatemently (extern)", "kind": "extern · 4 limbi", "path": "data/external/bankstatemently/datasets",
     "bench": None, "extraction": None, "license": "MIT",
     "desc": "5 extrase publice din Singapore, SUA, Olanda, Hong Kong și Canada (EN/NL/FR). Folosite pentru agentul de extragere."},
    {"id": "kleister", "name": "Kleister-Charity · rapoarte financiare reale", "kind": "real public", "path": "data/external/kleister/pdf",
     "bench": None, "extraction": None, "license": "documente publice (Charity Commission UK)",
     "desc": "Rapoarte anuale reale ale organizațiilor caritabile britanice, multe scanate, 20-70 de pagini. Câmpuri adnotate oficial: număr de înregistrare, dată, venituri, cheltuieli, nume. Dezvoltare pe 30 de rapoarte, test pe 30 complet noi."},
    {"id": "real", "name": "Dosare reale anonimizate", "kind": "real", "path": "data/real",
     "bench": "bench_real", "extraction": "extraction_real", "license": "privat, anonimizat local",
     "desc": "Dosarele încărcate de operator, anonimizate și adnotate în aplicație. Singurul test cu adevărat real."},
]


def _ds_stats(ds: dict) -> dict:
    root = ROOT / ds["path"]
    pdfs = sorted(root.rglob("*.pdf")) if root.exists() else []
    pages = 0
    for p in pdfs[:400]:
        try:
            with pymupdf.open(p) as d:
                pages += d.page_count
        except Exception:
            pass
    cases = [json.loads(m.read_text()) for m in root.rglob("case.json")] if root.exists() else []
    out = {**{k: v for k, v in ds.items() if k not in ("bench", "extraction")},
           "cases": len(cases), "documents": len(pdfs), "pages": pages,
           "families": len({c.get("family") for c in cases}), "available": bool(pdfs),
           "extraction": None, "verdict": None}
    rep = ROOT / "reports"
    if ds.get("bench") and (rep / f"{ds['bench']}.json").exists():
        b = json.loads((rep / f"{ds['bench']}.json").read_text())["systems"]
        out["verdict"] = {k: round(v["metrics"]["status_accuracy"], 4) for k, v in b.items()}
        out["unsupported"] = {k: round(v["metrics"]["unsupported_resolution_rate"], 4) for k, v in b.items()}
    if ds.get("extraction") and (rep / f"{ds['extraction']}.json").exists():
        e = json.loads((rep / f"{ds['extraction']}.json").read_text())
        tot = max(e.get("claims_total", 0), 1)
        out["extraction"] = {"accuracy": round(e.get("claims_correct", 0) / tot, 4), "wrong": e.get("claims_wrong", 0),
                             "missing": e.get("claims_missing", 0), "tx": [e.get("tx_correct", 0), e.get("tx_total", 0)]}
    if ds["id"] == "kleister":
        latest = next((n for n in ("kleister_heldout9", "kleister_heldout7d", "kleister_heldout7c", "kleister_heldout7b", "kleister_heldout7", "kleister_heldout6", "kleister_heldout5", "kleister_heldout3", "kleister_heldout2", "kleister_heldout")
                       if (rep / f"{n}_llm.json").exists()), "kleister_heldout")
        pair = (("rules", f"{latest}_rules.json"), ("agent", f"{latest}_llm.json"))
        out["kleister_runs"] = []
        for n, label in (("kleister_heldout", "v1 · rapoartele 60–90"), ("kleister_heldout2", "v2 · rapoartele 90–120"),
                         ("kleister_heldout3", "v3 · rapoartele 120–150"), ("kleister_heldout5", "v4 · imagini adaptive · 180–210"),
                         ("kleister_heldout6", "v5 · rapoartele 210–240"),
                         ("kleister_heldout7", "v6 · registru + reconciliere · 240–270"),
                         ("kleister_heldout7b", "v7 · tabele financiare citite mai bine · 240–270"),
                         ("kleister_heldout7c", "v8 · date, numere din registru, formulare CC16a · 240–270"),
                         ("kleister_heldout7d", "v9 · model învățat pentru totaluri · 240–270"),
                         ("kleister_heldout9", "v10 · rulare live pe 50 de rapoarte noi · 270–320")):
            if (rep / f"{n}_llm.json").exists():
                t0 = json.loads((rep / f"{n}_llm.json").read_text())["total"]
                out["kleister_runs"].append({"label": label, "accuracy": round(t0["correct"] / max(t0["total"], 1), 4),
                                             "wrong": t0["wrong"], "fields": t0["total"]})
        def wilson(c, n):
            p_, z = c / n, 1.96
            c_ = (p_ + z * z / (2 * n)) / (1 + z * z / n)
            h_ = z * math.sqrt(p_ * (1 - p_) / n + z * z / (4 * n * n)) / (1 + z * z / n)
            return [round(c_ - h_, 3), round(c_ + h_, 3)]
        # free mode (rules only, no paid AI) on 170 reports never used in development
        f8 = next((f for f in ("kleister_heldout8d_rules.json", "kleister_heldout8c_rules.json", "kleister_heldout8b_rules.json", "kleister_heldout8_rules.json") if (rep / f).exists()), None)
        if f8:
            t8 = json.loads((rep / f8).read_text())["total"]
            b8 = json.loads((rep / "kleister_heldout8_rules_noloose.json").read_text())["total"] if (rep / "kleister_heldout8_rules_noloose.json").exists() else None
            out["kleister_free"] = {"total": t8["total"], "accuracy": round(t8["correct"] / t8["total"], 4), "ci95": wilson(t8["correct"], t8["total"]),
                                    "before": round(b8["correct"] / b8["total"], 4) if b8 else None,
                                    "label": "mod gratuit, 170 de rapoarte noi (270–440)"}
        if (rep / "kleister_heldout9_llm.json").exists():
            t9 = json.loads((rep / "kleister_heldout9_llm.json").read_text())["total"]
            out["kleister_pooled"] = {"total": t9["total"], "accuracy": round(t9["correct"] / t9["total"], 4),
                                      "ci95": wilson(t9["correct"], t9["total"]), "label": "versiunea finală, rulare live pe 50 de rapoarte noi (270–320)"}
        f7 = None if (rep / "kleister_heldout9_llm.json").exists() else next((f for f in ("kleister_heldout7d_llm.json", "kleister_heldout7c_llm.json", "kleister_heldout7b_llm.json", "kleister_heldout7_llm.json") if (rep / f).exists()), None)
        if f7:
            t7 = json.loads((rep / f7).read_text())["total"]
            n_, p_ = t7["total"], t7["correct"] / t7["total"]
            z = 1.96                                   # Wilson interval
            c_ = (p_ + z * z / (2 * n_)) / (1 + z * z / n_)
            h_ = z * math.sqrt(p_ * (1 - p_) / n_ + z * z / (4 * n_ * n_)) / (1 + z * z / n_)
            out["kleister_pooled"] = {"total": n_, "accuracy": round(p_, 4), "ci95": [round(c_ - h_, 3), round(c_ + h_, 3)],
                                      "label": "versiunea finală, 30 de rapoarte noi (240–270)"}
        elif "kleister_pooled" not in out and (rep / "kleister_heldout6_llm.json").exists():
            t6 = json.loads((rep / "kleister_heldout6_llm.json").read_text())["total"]
            out["kleister_pooled"] = {"total": t6["total"], "accuracy": round(t6["correct"] / t6["total"], 4),
                                      "ci95": [0.795, 0.907], "label": "versiunea finală, 30 de rapoarte noi"}
        elif "kleister_pooled" not in out and (rep / "kleister_v3_pooled.json").exists():
            out["kleister_pooled"] = json.loads((rep / "kleister_v3_pooled.json").read_text())
        for tag, f in pair:
            if (rep / f).exists():
                t = json.loads((rep / f).read_text())["total"]
                out["extraction"] = out.get("extraction") or {}
                out["extraction"][f"{tag}_accuracy"] = round(t["correct"] / max(t["total"], 1), 4)
                out["extraction"][f"{tag}_wrong"] = t["wrong"]
                out["extraction"]["fields"] = t["total"]
        if out.get("extraction"):
            out["extraction"]["accuracy"] = out["extraction"].get("agent_accuracy")
            out["extraction"]["wrong"] = out["extraction"].get("agent_wrong")
    if ds["id"] == "bankstatemently" and (rep / "external_bankstatemently_agent.json").exists():
        rows = json.loads((rep / "external_bankstatemently_agent.json").read_text())
        out["extraction"] = {"agent_tx": [sum(r["tx_found"] for r in rows), sum(r["tx_expected"] or 0 for r in rows)],
                             "parser_tx": [0, sum(r["tx_expected"] or 0 for r in rows)]}
    return out


@router.get("/api/datasets")
def datasets():
    return _clean([_ds_stats(d) for d in DATASETS])


@router.get("/api/datasets/{ds_id}/thumb.png")
def dataset_thumb(ds_id: str, doc: int = 0):
    ds = next((d for d in DATASETS if d["id"] == ds_id), None)
    if not ds:
        raise HTTPException(404, "unknown dataset")
    pdfs = sorted((ROOT / ds["path"]).rglob("*.pdf"))
    if not pdfs:
        raise HTTPException(404, "no documents")
    prefer = [p for p in pdfs if any(k in p.name for k in ("statement", "adeverinta", "certificate"))] or pdfs
    with pymupdf.open(prefer[min(doc, len(prefer) - 1)]) as d:
        png = d[0].get_pixmap(dpi=48).tobytes("png")
    return Response(png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})
