"""Forged copies of generated documents, to measure the forensics detector.

Modes, from naive to careful:
  overlay      new amount typed on top of the old one, nothing hidden
  cover        white box over the amount, new amount typed on the box, saved incrementally
  redact_font  old amount removed (redaction), new amount typed in another font, full re-save,
               dates kept equal: only the font gives it away
  editor_only  no content change, just re-saved by a PDF editor (should stay "info")

    python -m casegen.tamper --src data/synthetic/val --out data/forensics --seed 7
"""
from __future__ import annotations

import argparse
import json
import random
import re
import shutil
from pathlib import Path

import pymupdf

AMOUNT = re.compile(r"^\d{1,3}(?:[.,\s]\d{3})*[.,]\d{2}$|^\d+[.,]\d{2}$")
CURRENCY = re.compile(r"\s*(?:RON|LEI|lei|EUR|USD|GBP|£|€)\.?$|^(?:RON|EUR|USD|GBP|£|€)\s*")
MODES = ("overlay", "cover", "redact_font", "editor_only")


def _target(page, rng):
    spans = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            for s in ln["spans"]:
                if AMOUNT.match(CURRENCY.sub("", s["text"].strip()).strip()):
                    spans.append(s)
    return rng.choice(spans) if spans else None


def _bigger(text: str) -> str:
    digits = re.sub(r"\D", "", text)
    v = int(digits) * 5 // 4
    s = f"{v // 100:,}".replace(",", ".") + "," + f"{v % 100:02d}"
    return s if "," in text[-3:] else s.replace(".", "#").replace(",", ".").replace("#", ",")


def forge(src: Path, dst: Path, mode: str, rng: random.Random) -> dict | None:
    doc = pymupdf.open(src)
    page = doc[0]
    s = _target(page, rng)
    if s is None:
        return None
    r = pymupdf.Rect(s["bbox"])
    old = s["text"].strip()
    num = CURRENCY.sub("", old).strip()
    new = old.replace(num, _bigger(num))
    meta = dict(doc.metadata)
    if mode == "overlay":
        page.insert_text((r.x0 + 0.6, r.y1 - 2.2), new, fontname="helv", fontsize=s["size"])
        doc.save(dst, garbage=0)
    elif mode == "cover":
        shutil.copyfile(src, dst)
        doc.close()
        doc = pymupdf.open(dst)
        page = doc[0]
        page.draw_rect(r + (-1, -1, 1, 1), color=None, fill=(1, 1, 1))
        page.insert_text((r.x0, r.y1 - 2), new, fontname="helv", fontsize=s["size"])
        doc.set_metadata(meta | {"modDate": "D:20260401120000+00'00'"})
        doc.saveIncr()
    elif mode == "redact_font":
        page.add_redact_annot(r, fill=False)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
        page.insert_text((r.x0, r.y1 - 2), new, fontname="tiro", fontsize=s["size"] + 0.5)
        doc.set_metadata(meta)
        doc.save(dst, garbage=3, deflate=True)
    elif mode == "editor_only":
        doc.set_metadata(meta | {"producer": "iLovePDF", "modDate": "D:20260401120000+00'00'"})
        doc.save(dst)
    doc.close()
    return {"file": dst.name, "source": str(src), "mode": mode, "original": s["text"].strip(), "forged": new,
            "bbox": [round(v, 1) for v in s["bbox"]]}


def build(src_root: Path, out: Path, seed: int, types=("payslip", "salary_certificate", "bank_statement", "employment_contract", "addendum")) -> list[dict]:
    rng = random.Random(seed)
    shutil.rmtree(out, ignore_errors=True)
    (out / "forged").mkdir(parents=True)
    (out / "clean").mkdir()
    labels = []
    files = sorted(p for p in src_root.rglob("docs/*.pdf") if any(t in p.name for t in types))
    for i, src in enumerate(files):
        tag = f"{src.parent.parent.name}_{src.stem}"
        shutil.copyfile(src, out / "clean" / f"{tag}.pdf")
        mode = MODES[i % len(MODES)]
        lab = forge(src, out / "forged" / f"{tag}__{mode}.pdf", mode, rng)
        if lab:
            labels.append(lab)
    (out / "labels.json").write_text(json.dumps(labels, indent=1, ensure_ascii=False))
    return labels


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=Path("data/heldout/test"))
    ap.add_argument("--out", type=Path, default=Path("data/forensics"))
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    labels = build(a.src, a.out, a.seed)
    print(len(labels), "forged files;", {m: sum(l["mode"] == m for l in labels) for m in MODES})


if __name__ == "__main__":
    main()
