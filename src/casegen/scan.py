"""Make scanned-looking, image-only copies of generated cases.

Each page is rasterised, slightly rotated, blurred, noised, contrast-reduced and
JPEG-compressed, then wrapped in a PDF with no text layer. Ground truth is
copied unchanged: the values on the page are the same, only the medium changes.

    python -m casegen.scan data/heldout/test data/scanned/test --level medium
"""
from __future__ import annotations

import argparse
import io
import json
import random
import shutil
from pathlib import Path

import pymupdf
from PIL import Image, ImageEnhance, ImageFilter

LEVELS = {
    "light": {"dpi": 170, "rot": 0.6, "blur": 0.4, "noise": 6, "contrast": 0.95, "jpeg": 80},
    "medium": {"dpi": 150, "rot": 1.4, "blur": 0.7, "noise": 12, "contrast": 0.85, "jpeg": 65},
    "heavy": {"dpi": 120, "rot": 2.5, "blur": 1.0, "noise": 20, "contrast": 0.75, "jpeg": 50},
}


def degrade(img: Image.Image, rng: random.Random, p: dict) -> Image.Image:
    img = img.convert("L")
    img = img.rotate(rng.uniform(-p["rot"], p["rot"]), resample=Image.BICUBIC, expand=False, fillcolor=255)
    img = img.filter(ImageFilter.GaussianBlur(rng.uniform(p["blur"] * 0.6, p["blur"])))
    px = img.load()
    w, h = img.size
    for _ in range(int(w * h * 0.02)):
        x, y = rng.randrange(w), rng.randrange(h)
        px[x, y] = max(0, min(255, px[x, y] + rng.randint(-p["noise"] * 4, p["noise"] * 4)))
    img = ImageEnhance.Contrast(img).enhance(p["contrast"])
    img = ImageEnhance.Brightness(img).enhance(rng.uniform(0.95, 1.05))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=p["jpeg"])
    return Image.open(io.BytesIO(buf.getvalue()))


def scan_pdf(src: Path, dst: Path, rng: random.Random, level: str):
    p = LEVELS[level]
    out = pymupdf.open()
    with pymupdf.open(src) as doc:
        for page in doc:
            pix = page.get_pixmap(dpi=p["dpi"])
            img = degrade(Image.open(io.BytesIO(pix.tobytes("png"))), rng, p)
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=p["jpeg"])
            new = out.new_page(width=page.rect.width, height=page.rect.height)
            new.insert_image(new.rect, stream=buf.getvalue())
    dst.parent.mkdir(parents=True, exist_ok=True)
    out.save(dst, garbage=4, deflate=True)


def scan_split(src_root: Path, dst_root: Path, level: str = "medium", seed: int = 7):
    rng = random.Random(seed)
    n = 0
    for mf in sorted(src_root.rglob("case.json")):
        case = mf.parent
        out = dst_root / case.name
        if out.exists():
            shutil.rmtree(out)
        shutil.copytree(case / "truth", out / "truth")
        m = json.loads(mf.read_text())
        m["split"] = f"{m['split']}_scan_{level}"
        (out / "case.json").write_text(json.dumps(m, ensure_ascii=False, indent=1))
        for pdf in sorted((case / "docs").glob("*.pdf")):
            scan_pdf(pdf, out / "docs" / pdf.name, rng, level)
        n += 1
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--level", default="medium", choices=list(LEVELS))
    args = ap.parse_args()
    print(f"scanned {scan_split(Path(args.src), Path(args.dst), args.level)} cases")


if __name__ == "__main__":
    main()
