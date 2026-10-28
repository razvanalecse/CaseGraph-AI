"""Local anonymisation of real case documents before anything else touches them.

Personal identifiers are removed from the PDF content (MuPDF redaction deletes
the underlying text, it does not just cover it) and replaced with pseudonyms
that stay consistent across all documents of the case, so cross-document
checks still work:

  CNP      -> fake CNP with the same birth date and sex, valid checksum
  IBAN     -> same country and bank code, fake account number, valid check digits
  names    -> consistent fake names, matched word by word (case/diacritics-insensitive)
  e-mail, phone, ID card series/number, home address -> placeholders

Company names and CUIs are kept: they identify employers, not people.
The mapping is never written to disk unless `keep_mapping=True`.

    python -m casegraph.anonymize <input_dir> <output_dir> [--names "Ion Popescu" ...]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

from casegraph import romania as ro

CNP_RE = re.compile(r"(?<!\d)([1-8]\d{12})(?!\d)")
IBAN_RE = re.compile(r"\b([A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?)\b")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE_RE = re.compile(r"(?<!\d)(?:\+?40|0)7\d{2}[ .-]?\d{3}[ .-]?\d{3}(?!\d)")
IDCARD_RE = re.compile(r"\bseria\s+[A-Z]{2}\s+nr\.?\s*\d{6}\b", re.I)
CARD_RE = re.compile(r"\b\d{4,6}[*xX•]{4,}\d{2,4}\b|\b(?:\d{4}[ -]){3}\d{4}\b")
UUID_RE = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
AUTH_RE = re.compile(r"(?:cod\s+de\s+autorizare|num[aă]r\s+autorizare|authori[sz]ation\s+code|ref(?:erin[tț]a)?)\s*:?\s*([A-Z0-9]{5,})", re.I)
MASKED_CARD_RE = re.compile(r"\*{4}\s?(\d{4})\b")                # "**** 1234": the last four digits of a card
SIGNATORY_RE = re.compile(r"(?i)^(sef|director|manager|responsabil|ofiter|consilier)\b")
ADDRESS_LABELS = ("domiciliu", "adresa", "adresa de domiciliu", "domiciliat")
NAME_KEYS = ("person_name", "holder_name", "payer_name", "payee_name")
FAKE_FIRST = ["Ana", "Dan", "Ilie", "Rita", "Sorin", "Vera", "Paul", "Irina", "Toma", "Lia"]
FAKE_LAST = ["Anonim", "Exemplu", "Testescu", "Pseudon", "Marcu", "Lazar", "Dobre", "Neagu"]


def _seed(*parts: str) -> random.Random:
    return random.Random(int(hashlib.sha256("|".join(parts).encode()).hexdigest()[:16], 16))


@dataclass
class Report:
    files: list[str] = field(default_factory=list)
    replaced: dict[str, int] = field(default_factory=dict)
    residual: list[str] = field(default_factory=list)     # originals still found after anonymisation


class Anonymizer:
    def __init__(self, case_salt: str, names: list[str] = ()):
        self.salt = case_salt
        self.map: dict[str, str] = {}
        self.name_tokens: dict[str, str] = {}
        for n in names:
            self.add_name(n)

    # ---- pseudonyms
    def add_name(self, full: str):
        toks = [t for t in re.findall(r"[A-Za-zĂÂÎȘȚăâîșțŞŢşţ\-]+", full) if len(t) >= 2]
        for t in toks:
            k = ro.fold(t)
            if k in self.name_tokens or k in {"sc", "srl", "sa"}:
                continue
            r = _seed(self.salt, k)
            pool = FAKE_FIRST if len(self.name_tokens) % 2 else FAKE_LAST
            self.name_tokens[k] = r.choice(pool)

    def fake_cnp(self, cnp: str) -> str:
        if cnp not in self.map:
            birth = ro.cnp_birth_date(cnp)
            r = _seed(self.salt, cnp)
            if birth and ro.cnp_is_valid(cnp):
                first12 = cnp[:7] + f"{r.randint(1, 40):02d}{r.randint(1, 999):03d}"
                self.map[cnp] = first12 + str(ro.cnp_control_digit(first12))
            else:
                self.map[cnp] = "".join(str(r.randint(0, 9)) for _ in range(13))
        return self.map[cnp]

    def fake_iban(self, iban: str) -> str:
        compact = iban.replace(" ", "")
        if compact not in self.map:
            r = _seed(self.salt, compact)
            body = compact[4:8] + "".join(r.choice("0123456789") for _ in range(len(compact) - 8))
            check = 98 - int("".join(str(int(c, 36)) for c in body + compact[:2] + "00")) % 97
            self.map[compact] = f"{compact[:2]}{check:02d}{body}"
        new = self.map[compact]
        return " ".join(new[i:i + 4] for i in range(0, len(new), 4)) if " " in iban else new

    # ---- per document
    def run(self, src: Path, dst: Path, rep: Report):
        doc = pymupdf.open(src)
        for page in doc:
            text = page.get_text()
            repl: list[tuple[pymupdf.Rect, str, str]] = []
            for m in CNP_RE.finditer(text):
                if ro.cnp_birth_date(m.group(1)):
                    repl += [(r, self.fake_cnp(m.group(1)), "cnp") for r in page.search_for(m.group(1))]
            for m in IBAN_RE.finditer(text):
                if ro.iban_is_valid(m.group(1)) or not m.group(1).startswith("RO"):
                    repl += [(r, self.fake_iban(m.group(1)), "iban") for r in page.search_for(m.group(1))]
            for rx, kind, ph in ((EMAIL_RE, "email", "email@anonim.ro"), (PHONE_RE, "phone", "07xx xxx xxx"),
                                 (IDCARD_RE, "id_card", "seria XX nr. 000000"), (CARD_RE, "card", "0000********0000"),
                                 (UUID_RE, "transaction_id", "00000000-0000-0000-0000-000000000000")):
                for m in rx.finditer(text):
                    repl += [(r, ph, kind) for r in page.search_for(m.group(0))]
            for m in MASKED_CARD_RE.finditer(text):
                repl += [(r, "0000", "card") for r in page.search_for(m.group(0)) for r in [_tail(page, r, m.group(1))]]
            for m in AUTH_RE.finditer(text):
                repl += [(r, "XXXXXX", "auth_code") for r in page.search_for(m.group(1))]
            # app handles ("Revtag x", "@x"): the word after the label is a personal identifier
            words = page.get_text("words")
            for i, w in enumerate(words):
                if w[4].lower().strip(":") in ("revtag", "tag", "username") or (w[4].startswith("@") and len(w[4]) > 3):
                    nxt = w if w[4].startswith("@") else next((v for v in words[i + 1:i + 3] if abs(v[1] - w[1]) < 4), None)
                    if nxt is not None:
                        repl.append((pymupdf.Rect(nxt[:4]), "anonim" if not nxt[4].startswith("@") else "@anonim", "handle"))
            repl += self._address_block(page)
            repl += self._address(page)
            for w in page.get_text("words"):
                k = ro.fold(w[4]).strip(",.;:()")
                if k in self.name_tokens:
                    fake = self.name_tokens[k]
                    fake = fake.upper() if w[4].isupper() else fake
                    repl.append((pymupdf.Rect(w[:4]), fake + (w[4][-1] if w[4][-1] in ",.;:" else ""), "name"))
            spans = [sp for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for sp in ln["spans"]]
            writes = []
            for rect, new, kind in repl:
                page.add_redact_annot(rect, fill=(1, 1, 1))
                base, size = _baseline(spans, rect)
                while size > 4 and new and pymupdf.get_text_length(new, "helv", size) > rect.width * 1.05:
                    size -= 0.25                           # fit the pseudonym into the original word's space
                writes.append((pymupdf.Point(rect.x0, base), new, size))
                rep.replaced[kind] = rep.replaced.get(kind, 0) + 1
            page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)
            # write pseudonyms on the original baseline and size, so rows stay intact for the parser
            for pt, new, size in writes:
                if new:
                    page.insert_text(pt, new, fontsize=size, fontname="helv")
        doc.set_metadata({})                     # drop author/producer metadata
        dst.parent.mkdir(parents=True, exist_ok=True)
        doc.save(dst, garbage=4, deflate=True)
        doc.close()
        rep.files.append(dst.name)

    def _address_block(self, page) -> list:
        """Unlabelled address under the holder's name (bank-app statements): the lines
        right below a name line, same left edge, until a gap or a header word."""
        lines = []
        for b in page.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                t = "".join(sp["text"] for sp in ln["spans"]).strip()
                if t:
                    lines.append((pymupdf.Rect(ln["bbox"]), t))
        lines.sort(key=lambda x: (x[0].y0, x[0].x0))
        out = []
        for i, (r, t) in enumerate(lines):
            toks = {ro.fold(w).strip(",.") for w in t.split()}
            holder = re.match(r"(?i)titular\b", ro.fold(t)) and set(self.name_tokens) & toks
            if not holder and (not toks or not toks <= set(self.name_tokens) | {""}):
                continue                                   # not a pure name line nor "Titular cont: <name>"
            last_y = r.y1
            for r2, t2 in lines[i + 1:]:
                if abs(r2.x0 - r.x0) > 6 or r2.y0 - last_y > 18 or r2.y0 > r.y1 + 110:
                    if abs(r2.x0 - r.x0) > 6 and r2.y0 - last_y <= 18:
                        continue                           # another column on the same band
                    break
                if re.match(r"(?i)(iban|bic|extras|tranzac|cont|data)\b", ro.fold(t2)):
                    break
                if re.match(r"(?i)(revtag|tag|username)\b|@", ro.fold(t2)):
                    continue                               # an app handle, redacted on its own, label kept
                if holder and (":" in t2 or not re.search(r"(?i)\b(str|strada|nr|bl|sc|ap|sat|com|jud|sector|bd|calea|sos|cod postal)\b|\b\d{6}\b", ro.fold(t2))):
                    break                                  # under a labelled holder only address-looking lines go
                out.append((r2, "Adresa anonimizata" if not out else "", "address"))
                last_y = r2.y1
        return [(r, t, k) for r, t, k in out]

    def _address(self, page) -> list:
        out = []
        for b in page.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                spans = ln["spans"]
                text = "".join(s["text"] for s in spans)
                label = re.split(r"[:]", ro.fold(text))[0].strip()
                if any(label.startswith(a) for a in ADDRESS_LABELS):
                    # redact everything after the label on this line
                    first = spans[0]
                    x_after = first["bbox"][0] + pymupdf.get_text_length(text.split(":")[0] + ":", "helv", first["size"])
                    r = pymupdf.Rect(ln["bbox"])
                    if ":" not in text and len(spans) > 1:
                        x_after = spans[1]["bbox"][0]
                    out.append((pymupdf.Rect(max(x_after, r.x0), r.y0, r.x1 + 200, r.y1), "Adresa anonimizata", "address"))
        return out


def _tail(page, rect, digits: str):
    """Rect of just the digits at the end of a match, so the "****" mask itself stays."""
    hits = [r for r in page.search_for(digits) if rect.contains(r) or rect.intersects(r)]
    return hits[-1] if hits else rect


def _signatories(path: Path) -> list[str]:
    """Names printed above a signature title ("Sef Serviciu ...", "Director ...") at the foot of a page."""
    out = []
    with pymupdf.open(path) as doc:
        for page in doc:
            lines = sorted(((ln["bbox"], "".join(s["text"] for s in ln["spans"]).strip())
                            for b in page.get_text("dict")["blocks"] for ln in b.get("lines", [])), key=lambda x: x[0][1])
            for i, (bb, t) in enumerate(lines):
                if bb[1] < page.rect.height * 0.75 or not re.fullmatch(r"[A-ZĂÂÎȘȚŞŢ][\w\-ăâîșțşţ]+(?: [A-ZĂÂÎȘȚŞŢ][\w\-ăâîșțşţ]+){1,2}", t):
                    continue
                below = [t2 for bb2, t2 in lines[i + 1:] if abs(bb2[0] - bb[0]) < 8 and 0 < bb2[1] - bb[1] < 45]
                if below and SIGNATORY_RE.match(ro.fold(below[0])):
                    out.append(t)
    return out


def _baseline(spans, rect) -> tuple[float, float]:
    """Baseline y and font size of the original text under `rect`."""
    best, area = None, 0.0
    for sp in spans:
        inter = pymupdf.Rect(sp["bbox"]) & rect
        if not inter.is_empty and inter.get_area() > area:
            best, area = sp, inter.get_area()
    if best:
        return best["origin"][1], best["size"]
    return rect.y1 - rect.height * 0.22, max(rect.height * 0.8, 6)


def collect_names(paths: list[Path]) -> list[str]:
    """Person names the parser can find (applicant, account holder)."""
    from casegraph.extract.pdf_parser import extract_document
    names = []
    for p in paths:
        ex = extract_document("anon", p)
        card = ex.has("card_last4")          # on a card payment the payee is a merchant, not a person
        names += [c.value for c in ex.claims if c.key in NAME_KEYS and not (card and c.key == "payee_name")]
        names += _signatories(p)
    return names


def anonymize_case(src_dir: Path, dst_dir: Path, extra_names: list[str] = (), keep_mapping: bool = False) -> Report:
    paths = sorted(src_dir.glob("*.pdf"))
    salt = hashlib.sha256(b"".join(p.read_bytes()[:4096] for p in paths)).hexdigest()
    anon = Anonymizer(salt, list(extra_names) + collect_names(paths))
    rep = Report()
    originals = set()
    for p in paths:
        txt = "\n".join(pg.get_text() for pg in pymupdf.open(p))
        originals |= {m.group(1) for m in CNP_RE.finditer(txt) if ro.cnp_birth_date(m.group(1))}
        originals |= {m.group(1).replace(" ", "") for m in IBAN_RE.finditer(txt)}
        anon.run(p, dst_dir / p.name, rep)
    # verification pass: nothing original may remain in the output text
    for p in sorted(dst_dir.glob("*.pdf")):
        txt = "\n".join(pg.get_text() for pg in pymupdf.open(p))
        compact = re.sub(r"\s", "", txt)
        words = {ro.fold(w).strip(",.;:()") for w in txt.split()}
        rep.residual += [f"{p.name}: identifier ...{o[-4:]}" for o in originals if o in compact]
        rep.residual += [f"{p.name}: name token '{k}'" for k in anon.name_tokens if k in words]
    if keep_mapping:
        (dst_dir / "mapping.private.json").write_text(json.dumps(anon.map | anon.name_tokens, indent=1))
    return rep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--names", nargs="*", default=[], help="extra person names to remove")
    args = ap.parse_args()
    rep = anonymize_case(Path(args.src), Path(args.dst), args.names)
    print(f"files: {len(rep.files)}; replaced: {rep.replaced}")
    print("residual: NONE" if not rep.residual else "RESIDUAL FOUND:\n  " + "\n  ".join(rep.residual))


if __name__ == "__main__":
    main()
