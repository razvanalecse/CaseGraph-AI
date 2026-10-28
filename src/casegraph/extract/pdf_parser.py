"""Deterministic, layout-tolerant PDF extraction with page-level provenance.

Development history (kept honest): v1 matched exact label strings from
templates A and B and reached 55.6% on unseen template C. v2 (this file) was
developed on A, B and C after template D was generated and frozen as the new
held-out set. v2 uses:
  * row reconstruction by baseline, so two-column layouts become one row;
  * label recognition by Romanian payroll/banking keywords, not exact strings;
  * prose patterns for narrative certificates;
  * statement columns located from the header row, extra columns ignored.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import pymupdf

from casegraph import romania as ro
from casegraph.extract.values import (DATE_LONG, MONEY_RE, parse_currency, parse_date, parse_money,
                                      parse_month)
from casegraph.models import Claim, Document, SourceSpan, Transaction

MAX_PAGES = 30
MAX_BYTES = 15 * 1024 * 1024
COLUMN_GAP = 40      # points between spans that separates a label cell from a value cell


@dataclass
class Line:
    page: int
    bbox: tuple[float, float, float, float]
    text: str
    cells: list[str]


UNICODE_SPACES = dict.fromkeys(map(ord, "\u00a0\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"), " ")
INVISIBLE = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\ufeff"), None)


def clean_text(s: str) -> str:
    """No-break and other Unicode spaces become plain spaces; soft hyphens and
    zero-width characters are dropped (common in PDFs exported from Word)."""
    return s.translate(UNICODE_SPACES).translate(INVISIBLE)


def norm_label(s: str) -> str:
    s = ro.fold(clean_text(s))
    s = re.sub(r"[^a-z0-9 ]", "", s)
    return re.sub(r"\s+", " ", s).strip()


# ------------------------------------------------------------------ reading

OCR_DPI = 200
OCR_CACHE = Path(__file__).resolve().parents[3] / "data" / ".ocr_cache"
MIN_TEXT_CHARS = 25          # a page with less selectable text than this is treated as a scan


def deskew_angle(img) -> float:
    """Skew angle in degrees by projection profile: rotate a small binarised copy and
    keep the angle where text rows are sharpest (max variance of row sums)."""
    import numpy as np
    from PIL import Image
    small = img.convert("L")
    small.thumbnail((900, 900))
    arr0 = 255 - np.asarray(small, dtype=np.float32)
    best, best_score = 0.0, -1.0
    for coarse in (np.arange(-4, 4.01, 0.5), None):
        rng = coarse if coarse is not None else np.arange(best - 0.5, best + 0.51, 0.1)
        for a in rng:
            rot = Image.fromarray(arr0.astype(np.uint8)).rotate(float(a), resample=Image.BILINEAR, fillcolor=0)
            rows = np.asarray(rot, dtype=np.float32).sum(axis=1)
            score = float(np.square(np.diff(rows)).sum())
            if score > best_score:
                best, best_score = float(a), score
    return best


def _ocr_page(page) -> list[tuple[int, tuple, str]]:
    """Local OCR after deskewing: Apple Vision on macOS, Tesseract elsewhere (Docker/Linux).
    Returns spans in PDF coordinates."""
    import io

    from PIL import Image
    png = page.get_pixmap(dpi=OCR_DPI).tobytes("png")
    key = hashlib.sha256(png).hexdigest()[:32]
    cache = OCR_CACHE / f"{key}.json"
    if cache.exists():
        return [(y, tuple(b), t) for y, b, t in json.loads(cache.read_text())]
    img = Image.open(io.BytesIO(png)).convert("L")
    angle = deskew_angle(img)
    if abs(angle) >= 0.1:
        img = img.rotate(angle, resample=Image.BICUBIC, fillcolor=255)
    W, H = page.rect.width, page.rect.height
    try:
        from ocrmac import ocrmac
    except ImportError:
        spans = _ocr_tesseract(img, W / img.width, H / img.height)
        OCR_CACHE.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(spans, ensure_ascii=False))
        return spans
    spans = []
    for text, conf, (x, y, w, h) in ocrmac.OCR(img, language_preference=["ro-RO", "en-US", "fr-FR"],
                                               recognition_level="accurate").recognize():
        if not text.strip() or conf < 0.3:
            continue
        bbox = (x * W, (1 - y - h) * H, (x + w) * W, (1 - y) * H)
        spans.append((round(bbox[3] - 0.2 * (bbox[3] - bbox[1])), bbox, text))
    OCR_CACHE.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(spans, ensure_ascii=False))
    return spans


def _ocr_tesseract(img, sx: float, sy: float) -> list[tuple[int, tuple, str]]:
    """Tesseract CLI (TSV output), words grouped back into lines; needs `tesseract` + ron/eng data."""
    import shutil
    import subprocess
    import tempfile
    if not shutil.which("tesseract"):
        raise RuntimeError("OCR unavailable: install tesseract-ocr (with tesseract-ocr-ron) or run on macOS")
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        img.save(f.name)
        tsv = subprocess.run(["tesseract", f.name, "stdout", "-l", os.environ.get("CASEGRAPH_TESS_LANG", "ron+eng"),
                              "--psm", "6", "tsv"], capture_output=True, text=True, check=True).stdout
    lines: dict[tuple, list] = {}
    for row in tsv.split("\n")[1:]:
        c = row.split("\t")
        if len(c) < 12 or not c[11].strip() or float(c[10]) < 30:
            continue
        x, y, w, h = map(int, c[6:10])
        lines.setdefault((c[2], c[3], c[4]), []).append((x, y, x + w, y + h, c[11]))
    spans = []
    for ws in lines.values():
        ws.sort()
        # Split a Tesseract line where the horizontal gap is wide, so table columns stay separate cells.
        h = sorted(w[3] - w[1] for w in ws)[len(ws) // 2]
        phrase = [ws[0]]
        for w in ws[1:] + [None]:
            if w is not None and w[0] - phrase[-1][2] <= 1.2 * h:
                phrase.append(w)
                continue
            bbox = (phrase[0][0] * sx, min(p[1] for p in phrase) * sy, phrase[-1][2] * sx, max(p[3] for p in phrase) * sy)
            spans.append((round(bbox[3] - 0.2 * (bbox[3] - bbox[1])), bbox, " ".join(p[4] for p in phrase)))
            phrase = [w]
    return spans


def _words_from_spans(spans) -> list[tuple]:
    """Split OCR line items into word boxes (proportional character width)."""
    words = []
    for _, (x0, y0, x1, y1), text in spans:
        cw = (x1 - x0) / max(len(text), 1)
        for m in re.finditer(r"\S+", text):
            words.append((x0 + m.start() * cw, y0, x0 + m.end() * cw, y1, m.group(0)))
    return words


def read_lines(path: Path) -> tuple[list[Line], int, dict[int, list], list[int]]:
    """Lines (rows rebuilt by baseline), page count, words per page, and the pages
    that were read with OCR because they had no usable text layer."""
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"{path.name}: file too large")
    lines, words, ocr_pages = [], {}, []
    with pymupdf.open(path) as doc:
        if doc.page_count > MAX_PAGES:
            raise ValueError(f"{path.name}: too many pages")
        for pno, page in enumerate(doc, start=1):
            spans = []
            for block in page.get_text("dict")["blocks"]:
                for ln in block.get("lines", []):
                    for sp in ln["spans"]:
                        t = clean_text(sp["text"])
                        if t.strip():
                            spans.append((round(sp["origin"][1]), sp["bbox"], t))
            if sum(len(t) for _, _, t in spans) < MIN_TEXT_CHARS:
                spans = _ocr_page(page)
                words[pno] = _words_from_spans(spans)
                ocr_pages.append(pno)
                tol = 4
            else:
                words[pno] = [(*w[:4], clean_text(w[4])) for w in page.get_text("words") if clean_text(w[4]).strip()]
                tol = 2
            rows: dict[int, list] = {}
            for y, bbox, text in spans:
                key = next((k for k in rows if abs(k - y) <= tol), y)
                rows.setdefault(key, []).append((bbox, text))
            for y in sorted(rows):
                parts = sorted(rows[y], key=lambda p: p[0][0])
                cells, cur, last_x1 = [], "", None
                for bbox, text in parts:
                    if last_x1 is not None and bbox[0] - last_x1 > COLUMN_GAP:
                        cells.append(cur.strip())
                        cur = ""
                    cur += ("" if not cur or cur.endswith(" ") else " ") + text.strip()
                    last_x1 = bbox[2]
                cells.append(cur.strip())
                x0 = min(p[0][0] for p in parts); y0 = min(p[0][1] for p in parts)
                x1 = max(p[0][2] for p in parts); y1 = max(p[0][3] for p in parts)
                lines.append(Line(pno, (round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)),
                                  " ".join(cells), cells))
        return lines, doc.page_count, words, ocr_pages


TITLES = [  # order matters: an addendum mentions the employment contract; a balance certificate is an "adeverinta";
            # a land register extract is an "extras" that is not a bank statement
    ("land_register_extract", ["extras de carte funciara", "extras carte funciara", "extras cf"]),
    ("energy_certificate", ["certificat de performanta energetica", "certificat energetic"]),
    ("cadastral_plan", ["plan de amplasament", "documentatie cadastrala", "plan cadastral"]),
    ("purchase_precontract", ["antecontract", "promisiune de vanzare", "promisiune bilaterala"]),
    ("refinancing_letter", ["adresa de refinantare", "adeverinta de sold", "adeverinta privind soldul", "situatia soldului",
                            "confirmare sold", "scrisoare de sold"]),
    ("addendum", ["act aditional"]),
    ("loan_contract", ["contract de credit", "contract de imprumut", "contract de facilitate"]),
    ("employment_contract", ["contract individual de munca"]),
    ("salary_certificate", ["adeverinta"]),
    ("payslip", ["fluturas", "stat de plata", "stat de salarii"]),
    ("bank_statement", ["extras de cont", "extras cont"]),
    ("payment_confirmation", ["confirmare transfer", "confirmare plata", "confirmare de plata", "dovada platii",
                              "dovada de plata", "ordin de plata", "confirmare tranzactie", "detalii tranzactie"]),
    ("id_record", ["identificare client", "fisa client", "date de identificare", "kyc"]),
]


def classify(lines: list[Line]) -> str:
    head = " ".join(norm_label(l.text) for l in lines[:4])
    for doc_type, kws in TITLES:
        if any(kw in head for kw in kws):
            return doc_type
    # "Extras RON", "Extras EUR", "Statement": bank apps title the statement by currency
    if any(re.match(r"(extras|statement)\b", norm_label(l.text)) for l in lines[:4]):
        return "bank_statement"
    return "unknown"


# ------------------------------------------------------------------ label vocabulary
# key -> (value type, list of keyword groups). A label matches a group when
# every keyword of the group starts a word in the label. Keys are tried in the
# order given, so specific keys come before generic ones.

def K(*groups: str) -> list[list[str]]:
    return [g.split() for g in groups]


PERSON = ("text", K("nume", "titular", "salariat", "client", "detinator"))
CNP = ("cnp", K("cnp", "cod numeric"))
EMPLOYER = ("text", K("angajator", "societatea", "unitat", "denumire", "firma", "companie"))
CUI = ("cui", K("cui", "cod fiscal", "cod unic", "cif"))

SPECS: dict[str, dict[str, tuple[str, list[list[str]]]]] = {
    "id_record": {
        "birth_date": ("date", K("nasc", "nast")),
        "id_valid_until": ("date", K("valabil", "expir")),
        "iban": ("iban", K("iban", "cont")),
        "cnp": CNP,
        "person_name": PERSON,
    },
    "employment_contract": {
        "signing_date": ("date", K("incheier", "incheiat", "semnar")),
        "employment_end": ("date", K("incetar", "valabil pana", "data sfarsit")),
        "employment_start": ("date", K("incepe", "inceput", "debut")),
        "gross_salary": ("money", K("salari brut", "salari baza", "salari incadrare")),
        "cnp": CNP,
        "employer_cui": CUI,
        "employer_name": EMPLOYER,
        "person_name": ("text", K("salariat", "angajat", "nume")),
    },
    "salary_certificate": {
        "employment_start": ("date", K("data angaj", "angajat incep", "incadr", "incepand", "vechime")),
        "person_name_form": ("text", K("dl dna", "domnul", "doamna", "dl", "dna")),
        "issue_date": ("date", K("emit", "emis", "elibera", "eliberat")),
        "reference_month": ("month", K("luna", "perioada")),
        "declared_income": ("money", K("venit", "salari")),
        "cnp": CNP,
        "employer_cui": CUI,
        "employer_name": EMPLOYER,
        "person_name": PERSON,
    },
    "payslip": {
        "cas_base": ("money", K("baza cas")),
        "cass_base": ("money", K("baza cass")),
        "tax_exempt": ("money", K("suma neimpozabila")),
        "other_deductions": ("money", K("alte deduceri")),
        "personal_deduction": ("money", K("deducere personala", "deduceri personale")),
        "main_job": ("text", K("functie de baza")),
        "dependents": ("count", K("persoane in intretinere")),
        "school_children": ("count", K("copii scolarizati")),
        "fiscal_profile": ("text", K("regim fiscal", "profil fiscal")),
        "fx_rate": ("rate", K("curs")),
        "bonus": ("money", K("prime", "bonus")),
        "cass": ("money", K("cass", "sanatate")),
        "cas": ("money", K("cas", "pensie", "asigurari sociale")),
        "tax": ("money", K("impozit")),
        "net": ("money", K("net", "rest de plata", "incasat")),
        "gross": ("money", K("brut")),
        "pay_month": ("month", K("luna", "perioada")),
        "cnp": CNP,
        "employer_cui": CUI,
        "employer_name": EMPLOYER,
        "person_name": PERSON,
    },
    "bank_statement": {
        "opening_balance": ("money", K("sold initial", "sold anterior", "sold deschidere", "sold inceput")),
        "closing_balance": ("money", K("sold final", "sold sfarsit", "sold inchidere")),
        "period": ("period", K("perioad")),
        "iban": ("iban", K("iban")),
        "holder_name": PERSON,
    },
    "payment_confirmation": {                # proof of a single payment (bank or app transfer confirmation)
        "amount": ("money", K("suma", "valoare", "amount")),
        "value_date": ("date", K("data valutei", "data platii", "data tranzactiei", "data executarii", "data finalizarii")),
        "auth_date": ("date", K("data autorizarii")),
        "status": ("text", K("stare", "status")),
        "account_type": ("text", K("tip cont")),             # caught first so "Tip cont" is not the transfer type
        "transfer_type": ("text", K("tip")),
        "payer_name": ("text", K("nume", "platitor", "expeditor", "ordonator", "titular")),
        "payer_iban": ("iban", K("numar cont", "cont platitor", "iban platitor")),
        "currency": ("text", K("moneda")),
        "payee_tag": ("text", K("revtag")),
        "payee_iban": ("iban", K("iban beneficiar", "cont beneficiar")),
    },
    "loan_contract": {                       # an existing loan the case wants to refinance
        "contract_number": ("ref", K("contract nr", "numar contract", "nr contract", "contractul nr")),
        "contract_date": ("date", K("data contract", "data acordarii", "incheiat", "data semnarii")),
        "principal": ("money", K("suma credit", "suma acordat", "valoare credit", "suma imprumut", "plafon")),
        "repayment_iban": ("iban", K("cont de rambursare", "cont rambursare", "iban rambursare", "cont curent")),
        "purpose": ("text", K("destinati", "scop")),
        "lender": ("text", K("creditor", "imprumutator", "finantator", "banca")),
        "cnp": CNP,
        "holder_name": ("text", K("imprumutat", "debitor", "titular", "client", "nume")),
    },
    "refinancing_letter": {                  # the lender's statement of the outstanding balance
        "balance_date": ("date", K("sold la data", "la data de", "data soldului")),
        "issue_date": ("date", K("data emiterii", "emis", "eliberat")),
        "contract_number": ("ref", K("contract nr", "numar contract", "nr contract", "contractul nr")),
        "contract_date": ("date", K("data contract", "data acordarii", "incheiat")),
        "balance": ("money", K("sold", "datorie", "rest de plata")),
        "principal": ("money", K("suma credit", "suma acordat", "valoare credit")),
        "repayment_iban": ("iban", K("cont de rambursare", "cont rambursare", "iban rambursare", "iban")),
        "lender": ("text", K("creditor", "emitent", "banca")),
        "cnp": CNP,
        "holder_name": ("text", K("imprumutat", "debitor", "titular", "client", "nume")),
    },
    "purchase_precontract": {                # the property the loan buys
        "signing_date": ("date", K("data semnarii", "incheiat", "data")),
        "valid_until": ("date", K("valabil", "termen")),
        "price": ("money", K("pret", "valoare tranzact")),
        "cadastral_number": ("ref", K("numar cadastral", "nr cadastral", "cadastral")),
        "land_book_number": ("ref", K("carte funciar", "cf nr", "nr cf")),
        "surface": ("area", K("suprafat")),
        "property_address": ("address", K("adresa imobil", "adresa", "situat")),
        "seller_name": ("text", K("vanzator", "promitent vanzator")),
        "buyer_name": ("text", K("cumparator", "promitent cumparator")),
    },
    "land_register_extract": {
        "issue_date": ("date", K("data emiterii", "emis", "eliberat", "data")),
        "cadastral_number": ("ref", K("numar cadastral", "nr cadastral", "cadastral")),
        "land_book_number": ("ref", K("carte funciar", "cf nr", "nr cf")),
        "surface": ("area", K("suprafat")),
        "property_address": ("address", K("adresa imobil", "adresa")),
        "encumbrances": ("address", K("sarcini", "ipoteci", "interdicti")),
        "owner_name": ("text", K("proprietar", "titular drept")),
    },
    "energy_certificate": {
        "issue_date": ("date", K("data emiterii", "emis", "eliberat")),
        "valid_until": ("date", K("valabil", "data expirarii", "expir")),
        "energy_class": ("class", K("clasa energetic", "clasa")),
        "cadastral_number": ("ref", K("numar cadastral", "nr cadastral", "cadastral")),
        "property_address": ("address", K("adresa imobil", "adresa")),
    },
    "cadastral_plan": {
        "cadastral_number": ("ref", K("numar cadastral", "nr cadastral", "cadastral")),
        "surface": ("area", K("suprafat")),
        "property_address": ("address", K("adresa imobil", "adresa")),
        "owner_name": ("text", K("proprietar")),
    },
    "addendum": {
        "new_gross": ("money", K("salari nou", "noul salari", "salari modific")),
        "effective_from": ("month", K("aplic", "incepand")),
        "cnp": CNP,
        "employer_cui": CUI,
        "employer_name": EMPLOYER,
        "person_name": ("text", K("salariat", "angajat", "nume")),
    },
}


def label_matches(label_norm: str, groups: list[list[str]]) -> bool:
    words = label_norm.split()
    return any(all(any(w.startswith(kw) for w in words) for kw in g) for g in groups)


CNP_RE = re.compile(r"(?<!\d)([1256]\d{12})(?!\d)")
IBAN_RE = re.compile(r"\bRO\d{2}(?: ?[A-Z0-9]{4}){5}\b")
CUI_RE = re.compile(r"\b(?:cui|cod fiscal|cif|cod unic de inregistrare)\s*(?:ro)?\s*(\d{2,10})\b")


class Extraction:
    def __init__(self, case_id: str, path: Path):
        self.path = path
        self.lines, pages, self.words, self.ocr_pages = read_lines(path)
        data = path.read_bytes()
        self.doc_type = classify(self.lines)
        self.document = Document(
            doc_id=path.stem, case_id=case_id, filename=path.name,
            sha256=hashlib.sha256(data).hexdigest(), doc_type=self.doc_type, pages=pages,
            ocr=bool(self.ocr_pages),
        )
        self.claims: list[Claim] = []
        self.transactions: list[Transaction] = []
        self.conflicts: dict[str, set[str]] = {}     # key -> distinct values seen
        self.dropped: dict[str, str] = {}            # key -> why the parser value was discarded

    def span(self, line: Line) -> SourceSpan:
        return SourceSpan(doc_id=self.document.doc_id, page=line.page, bbox=line.bbox, text=line.text)

    def has(self, key: str) -> bool:
        return any(c.key == key for c in self.claims)

    def add(self, key: str, value: str, line: Line, currency=None, basis=None, extractor="parser"):
        if self.has(key):
            prev = next(c for c in self.claims if c.key == key)
            if extractor == "parser" and prev.extractor == "parser" and prev.value != value:
                self.conflicts.setdefault(key, {prev.value}).add(value)
            return
        self.claims.append(Claim(
            claim_id=f"{self.document.doc_id}:{key}", doc_id=self.document.doc_id,
            doc_type=self.doc_type, key=key, value=value, currency=currency, basis=basis,
            sources=[self.span(line)], extractor=extractor,
        ))


# ------------------------------------------------------------------ label/value rows

def split_row(line: Line) -> tuple[str, str] | None:
    if ":" in line.text:
        label, _, rest = line.text.partition(":")
        if len(label) <= 60:
            return label, rest.strip()
    if len(line.cells) >= 2:
        return line.cells[0], " ".join(line.cells[1:])
    return None


def split_prefix(text: str, groups: list[list[str]]) -> tuple[str, str] | None:
    """Rows without a separator ("C.N.P. 189..."): shortest token prefix that
    forms a matching label, followed by a value."""
    toks = text.split()
    for k in range(1, min(len(toks), 7)):
        label = " ".join(toks[:k])
        if label_matches(norm_label(label), groups) and re.search(r"\d", " ".join(toks[k:])):
            return label, " ".join(toks[k:])
    return None


def extract_document(case_id: str, path: Path, *, apply_learning: bool = True) -> Extraction:
    ex = Extraction(case_id, path)
    spec = SPECS.get(ex.doc_type, {})
    for line in ex.lines:
        if ex.doc_type == "bank_statement" and _looks_like_tx_row(line):
            continue
        pair = split_row(line)
        matched = False
        if pair:
            nl = norm_label(pair[0])
            for key, (vtype, groups) in spec.items():
                if label_matches(nl, groups):
                    matched = _store(ex, key, vtype, pair[1], line, pair[0])
                    if matched:
                        break
        if not matched:
            for key, (vtype, groups) in spec.items():
                if ex.has(key) or vtype in ("text",):
                    continue
                sp = split_prefix(line.text, groups)
                if sp and _store(ex, key, vtype, sp[1], line, sp[0]):
                    break
        _generic(ex, line)
    if ex.doc_type in ("salary_certificate", "addendum"):
        _prose(ex)
    _filled_form(ex, spec)
    _sanitize(ex)
    if ex.doc_type == "bank_statement":
        _statement_header(ex)
    if ex.doc_type == "payment_confirmation":
        _payment_header(ex)
        _card_transaction(ex)
    if ex.doc_type == "salary_certificate":
        _income_table(ex)
        _issue_from_number(ex)
    if ex.doc_type == "bank_statement":
        _parse_transactions(ex)
    from casegraph import learning                    # analyst corrections and learned reading rules (app only)
    if apply_learning:
        learning.apply(ex)
    return ex


LEGAL_FORM = re.compile(r"\b(s\.?\s?r\.?\s?l|s\.?\s?a|s\.?\s?n\.?\s?c|s\.?\s?c\.?\s?s|pfa|i\.?i|ifn|ong|inc|ltd|gmbh)\b\.?", re.I)
NAME_OK = re.compile(r"^[A-Za-zĂÂÎȘȚăâîșțŞŢşţ\-\.' ]{3,60}$")


def validate(key: str, value: str) -> str | None:
    """Plausibility checks on a parsed value; returns a reason when implausible."""
    if "__" in value or "…" in value or "...." in value:
        return "blank form line captured as value"
    if key in ("person_name", "holder_name", "seller_name", "buyer_name", "owner_name"):
        if not NAME_OK.match(value) or not 2 <= len(value.split()) <= 5:
            return "not a person name"
    if key == "employer_name" and not LEGAL_FORM.search(ro.fold(value)):
        return "no legal form (SRL, SA, ...) in employer name"
    # identifiers carry check digits: a misread digit (typical with OCR) is caught here
    if key == "cnp" and not ro.cnp_is_valid(value):
        return "CNP check digit invalid (misread?)"
    if key in ("iban", "repayment_iban") and not ro.iban_is_valid(value):
        return "IBAN check digits invalid (misread?)"
    if key == "employer_cui" and not ro.cui_is_valid(value):
        return "CUI check digit invalid (misread?)"
    return None


PAYSLIP_RATIOS = {"cas": (0.2, 0.3), "cass": (0.08, 0.12), "tax": (0.03, 0.09), "net": (0.5, 0.7)}


def _payslip_plausibility(ex: Extraction):
    """Payroll components must sit in a plausible band relative to gross; a value
    outside it is a reading error (typical with OCR), so it is dropped, not used."""
    by = {c.key: c for c in ex.claims}
    if ex.doc_type != "payslip" or "gross" not in by or not ex.ocr_pages:
        return
    g = Decimal(by["gross"].value)
    if g <= 0:
        return
    bad = []
    for k, (lo, hi) in PAYSLIP_RATIOS.items():
        if k in by and not (Decimal(str(lo)) <= Decimal(by[k].value) / g <= Decimal(str(hi))):
            bad.append(k)
    if len(bad) >= 3:                       # most components disagree with gross: gross itself is suspect
        bad = ["gross"]
    for k in bad:
        ex.dropped[k] = "implausible relative to gross pay"
    ex.claims = [c for c in ex.claims if c.key not in bad]


def _sanitize(ex: Extraction):
    """Drop parser values that are ambiguous (same label, different values) or
    implausible. Dropped keys become missing, so the agent re-reads them."""
    keep = []
    ex.claims = [c for c in ex.claims if c.key != "person_name_form"]   # helper key, only for filled forms
    for c in ex.claims:
        if c.extractor != "parser":
            keep.append(c)
            continue
        if c.key in ex.conflicts:
            ex.dropped[c.key] = f"ambiguous: {len(ex.conflicts[c.key])} different values for the same label"
            continue
        why = validate(c.key, c.value)
        if why:
            ex.dropped[c.key] = why
            continue
        keep.append(c)
    ex.claims = keep
    _payslip_plausibility(ex)


def _looks_like_tx_row(line: Line) -> bool:
    return len(line.cells) >= 3 and parse_date(line.cells[0]) is not None


def _store(ex: Extraction, key, vtype, raw, line, label) -> bool:
    if not raw:
        return False
    if vtype == "text":
        value = raw.strip(" ,")
        if re.search(r"\d{5,}", value) or len(value) > 80 or validate(key, value):
            return False                     # implausible candidates never compete
        ex.add(key, value, line)
    elif vtype == "ref":                     # contract numbers: letters, digits and separators
        m = re.search(r"[A-Z0-9][A-Z0-9/.\-]{2,29}", raw.upper())
        if not m or not re.search(r"\d", m.group(0)):
            return False
        ex.add(key, m.group(0).rstrip(".-/"), line)
    elif vtype == "address":                 # addresses and free notes: digits allowed, bounded length
        value = raw.strip(" ,;")
        if not 3 <= len(value) <= 160 or "__" in value:
            return False
        ex.add(key, value, line)
    elif vtype == "area":                    # square metres
        m = re.search(r"(\d{1,6}(?:[.,]\d{1,2})?)\s*(?:mp|m2|m²|metri)", raw.lower()) or re.search(r"(\d{1,6}(?:[.,]\d{1,2})?)", raw)
        if not m:
            return False
        ex.add(key, f"{Decimal(m.group(1).replace(',', '.')):.2f}", line)
    elif vtype == "class":                   # energy class A+ .. G
        m = re.search(r"\b(A\+|[A-G])\b", raw.upper())
        if not m:
            return False
        ex.add(key, m.group(1), line)
    elif vtype == "count":
        if not re.fullmatch(r"\s*\d{1,2}\s*", raw):
            return False
        ex.add(key, str(int(raw)), line)
    elif vtype == "date":
        d = parse_date(raw)
        if not d:
            return False
        ex.add(key, d.isoformat(), line)
    elif vtype == "month":
        m = parse_month(raw)
        if not m:
            return False
        ex.add(key, m, line)
    elif vtype == "money":
        amt = parse_money(raw)
        if amt is None:
            return False
        basis = None
        nl = norm_label(label)
        if key == "declared_income":
            basis = "net" if re.search(r"\bnet", nl) else "gross" if re.search(r"\bbrut", nl) else "unknown"
        elif key in ("gross", "gross_salary", "new_gross"):
            basis = "gross"
        elif key == "net":
            basis = "net"
        ex.add(key, f"{amt:.2f}", line, currency=parse_currency(raw) or _doc_currency(ex), basis=basis)
    elif vtype == "rate":
        m = re.search(r"\d+[.,]\d+", raw)
        if not m:
            return False
        ex.add(key, f"{Decimal(m.group(0).replace(',', '.')):.4f}", line)
    elif vtype == "iban":
        m = IBAN_RE.search(raw.upper())
        if not m:
            return False
        ex.add(key, m.group(0).replace(" ", ""), line)
    elif vtype == "cnp":
        m = CNP_RE.search(raw)
        if not m:
            return False
        ex.add(key, m.group(1), line)
    elif vtype == "cui":
        m = re.search(r"(?:RO)?\s*(\d{2,10})", raw.upper())
        if not m:
            return False
        ex.add(key, m.group(1), line)
    elif vtype == "period":
        parts = re.split(r"\s+[-–]\s+|\s+pana la\s+", raw)
        if len(parts) != 2 or not parse_date(parts[0]) or not parse_date(parts[1]):
            return False
        ex.add("period_start", parse_date(parts[0]).isoformat(), line)
        ex.add("period_end", parse_date(parts[1]).isoformat(), line)
    return True


def _doc_currency(ex: Extraction) -> str | None:
    for line in ex.lines:
        if re.match(r"moneda", norm_label(line.text)):
            return parse_currency(line.text)
    for line in ex.lines[:4]:
        m = re.match(r"(?:extras|statement)\s+(ron|eur|usd|gbp)\b", norm_label(line.text))
        if m:
            return m.group(1).upper()
    return None


def _generic(ex: Extraction, line: Line):
    """Layout-independent fallbacks: checksummed identifiers and CUI abbreviation."""
    if ex.doc_type == "bank_statement":
        return
    for m in CNP_RE.finditer(line.text):
        if ro.cnp_is_valid(m.group(1)) and "cnp" in SPECS.get(ex.doc_type, {}):
            ex.add("cnp", m.group(1), line)
    m = CUI_RE.search(norm_label(line.text))
    if m and ro.cui_is_valid(m.group(1)) and "employer_cui" in SPECS.get(ex.doc_type, {}):
        ex.add("employer_cui", m.group(1), line)


# ------------------------------------------------------------------ statements without labelled header fields

HEADER_STOP = re.compile(r"^(extras|statement|generat|iban|bic|swift|tranzac|data|sold|pagina|cont)\b")


def _payment_header(ex: Extraction):
    """Transfer confirmations from banking apps name the beneficiary as a bare line above its handle
    ("Revtag x", "@x") or account, with no label. Take that line as the payee."""
    for i, line in enumerate(ex.lines[:15]):
        t = norm_label(line.text)
        m = re.match(r"^(?:revtag|tag|@)\s*:?\s*(\S+)", t)
        if not m:
            continue
        if not ex.has("payee_tag"):
            ex.add("payee_tag", line.text.split()[-1].lstrip("@"), line)
        prev = ex.lines[i - 1] if i else None
        if prev and not ex.has("payee_name") and 2 <= len(prev.text.split()) <= 6 and not re.search(r"\d", prev.text) \
                and not re.search(r"confirmare|generat", norm_label(prev.text)):
            ex.add("payee_name", prev.text.strip(), prev)
        break


def _card_transaction(ex: Extraction):
    """Internet-banking card transaction details (e.g. "Detalii tranzactie" from Homebank): a table row
    "<date> <description> <amount>" under Data / Detalii / Debit / Credit headers, then labelled detail
    lines. The amount has no label, so its side is read from the column it sits under."""
    def row(line):
        return [w for w in ex.words.get(line.page, []) if abs(w[1] - line.bbox[1]) < 3]
    head = next((l for l in ex.lines if {"debit", "credit"} <= set(norm_label(l.text).split())), None)
    if head:
        cols = {norm_label(w[4]): w for w in row(head)}
        for line in ex.lines:
            if line.page != head.page or line.bbox[1] <= head.bbox[1] + 2 or not DATE_LONG.search(line.text):
                continue
            amt = next((w for w in row(line) if re.fullmatch(r"-?\d{1,3}(?:\.\d{3})*,\d{2}|-?\d+[.,]\d{2}", w[4])), None)
            if not amt:
                continue
            ex.add("amount", f"{parse_money(amt[4]):.2f}", line, currency=_doc_currency(ex))
            if "debit" in cols and "credit" in cols:
                mid = (amt[0] + amt[2]) / 2
                side = min(("debit", "credit"), key=lambda c: abs(mid - (cols[c][0] + cols[c][2]) / 2))
                ex.add("direction", side, line)
            d = parse_date(DATE_LONG.search(line.text).group(0))
            if d:
                ex.add("booking_date", d.isoformat(), line)
            date_end = max(w[2] for w in row(line) if w[0] < line.bbox[0] + 100)
            desc = [w[4] for w in row(line) if date_end + 5 < w[0] < amt[0] - 5]
            if desc:
                ex.add("transfer_type", " ".join(desc), line)
            break
    for c in ex.claims:                  # "Titular cont: X      Tip cont: Y" share a row: keep X only
        src = c.sources[0].text
        line = next((l for l in ex.lines if l.text == src and len(l.cells) > 1 and ":" in l.cells[0]), None)
        if c.key == "payer_name" and line:
            c.value = line.cells[0].split(":", 1)[1].strip()
    for line in ex.lines:
        t = norm_label(line.text)
        if t.startswith("tranzactie la") and not ex.has("payee_name"):
            merchant = re.sub(r"\s+\d{5,}\s*$", "", line.text.split(":", 1)[-1]).strip()
            if merchant:
                ex.add("payee_name", re.sub(r"\s{2,}", " ", merchant), line)
        elif t.startswith("numar card") and not ex.has("card_last4"):
            m = re.search(r"(\d{4})\s*$", line.text)
            if m:
                ex.add("card_last4", m.group(1), line)


def _statement_header(ex: Extraction):
    """Bank-app statements print the IBAN as "IBAN RO.." and the holder's name as a
    bare line at the top. A valid IBAN anywhere in the header is taken (checksum
    guarded); the holder is the first plausible name line in the top third."""
    if not ex.has("iban"):
        for line in ex.lines[:30]:
            for m in re.finditer(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b", line.text.upper()):
                v = m.group(0).replace(" ", "")
                if ro.iban_is_valid(v):
                    ex.add("iban", v, line)
                    break
            if ex.has("iban"):
                break
    if not ex.has("holder_name"):
        for line in ex.lines[:15]:
            if line.page != 1 or line.bbox[1] > 300 or len(line.cells) != 1:
                continue
            t = line.text.strip()
            if not HEADER_STOP.match(norm_label(t)) and not validate("holder_name", t) and not any(ch.isdigit() for ch in t):
                ex.add("holder_name", t, line)
                break


# ------------------------------------------------------------------ filled paper forms

BLANK = re.compile(r"_{3,}|\.{6,}|…{2,}")


def _filled_form(ex: Extraction, spec: dict):
    """Forms filled by typing over the blanks: the k-th value written on a row
    belongs to the k-th blank, and its label is the text just before that blank.
    Rows where the number of values differs from the number of blanks are skipped."""
    for line in ex.lines:
        first = line.cells[0]
        if not BLANK.search(first):
            continue
        parts = BLANK.split(first)
        labels, tail = parts[:-1], parts[-1]
        values = [v for v in [tail.strip(" ,.;").replace("\xa0", " ")] + [c.replace("\xa0", " ").strip() for c in line.cells[1:]] if v and v not in ("-", "\xad")]
        if not labels or len(values) != len(labels):
            continue
        for lab, val in zip(labels, values):
            nl = norm_label(lab.split(",")[-1])
            for key, (vtype, groups) in spec.items():
                target = "person_name" if key == "person_name_form" else key
                if vtype == "text" and key not in ("employer_name", "person_name_form", "person_name"):
                    continue
                if label_matches(nl, groups) and not ex.has(target):
                    if vtype == "text":
                        if not validate(target, val):
                            ex.add(target, val, line)
                    else:
                        _store(ex, target, vtype, val, line, lab)
                    break


# ------------------------------------------------------------------ multi-month income tables

def _income_table(ex: Extraction):
    """Certificates that list income for several months ("luna 01.2026, venit net
    9.313,00 lei; venit brut ...") become an income history; the most recent month
    is the reference month and its net is the declared income."""
    rows = []
    for line in ex.lines:
        f = ro.fold(line.text)
        if "luna" not in f or "net" not in f:
            continue
        month = parse_month(line.text)
        if not month:
            continue
        amounts = [parse_money(m.group(0)) for m in MONEY_RE.finditer(line.text.replace(month[5:] + "." + month[:4], " "))
                   if re.search(r"[.,]\d{2}$", m.group(0))]
        amounts = [a for a in amounts if a is not None]
        if not amounts:
            continue
        labels = sorted((f.find(k), k) for k in ("net", "brut") if k in f)
        order = [k for _, k in labels]
        net = amounts[order.index("net")] if "net" in order and order.index("net") < len(amounts) else amounts[0]
        rows.append((month, net, line))
    if len(rows) < 2:
        return
    rows.sort(key=lambda r: r[0])
    last_month, last_net, last_line = rows[-1]
    for k in ("declared_income", "reference_month"):
        ex.dropped.pop(k, None)
    ex.claims = [c for c in ex.claims if c.key not in ("declared_income", "reference_month")]
    ex.add("reference_month", last_month, last_line)
    ex.add("declared_income", f"{last_net:.2f}", last_line, currency=parse_currency(last_line.text) or "RON", basis="net")
    ex.add("income_history", ";".join(f"{m}={n:.2f}" for m, n, _ in rows), last_line)


def _issue_from_number(ex: Extraction):
    """"nr. 696 / 06.08.2026" or "nr. 696 din 06.08.2026" in the header gives the issue date."""
    if ex.has("issue_date"):
        return
    for line in ex.lines[:6]:
        if re.match(r"\s*nr\.?\b", ro.fold(line.text)):
            d = parse_date(line.text)
            if d:
                ex.add("issue_date", d.isoformat(), line)
                return


# ------------------------------------------------------------------ narrative certificates

NAME = r"([A-ZĂÂÎȘȚŞŢ][A-Za-zăâîșțşţĂÂÎȘȚŞŢ\-]+(?:\s+[A-ZĂÂÎȘȚŞŢ][A-Za-zăâîșțşţĂÂÎȘȚŞŢ\-]+){1,3})"
DATE_ANY = r"(\d{1,2}[./-]\d{1,2}[./-]\d{4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+[a-zăâîșț]+\s+\d{4})"
PROSE = [
    ("employer_name", re.compile(r"(?:Societatea|Angajatorul|Unitatea|Firma)\s+(.+?),\s*(?:cu\s+)?(?:C\.?U\.?I|cod fiscal|CIF)", re.I)),
    ("person_name", re.compile(r"(?:că|ca)\s+(?:dl\.?|dna\.?|d-l|d-na|domnul|doamna)?\s*" + NAME + r"\s*,")),
    ("employment_start", re.compile(r"(?:începând cu|incepand cu|angajat\(?ă?\)? din)\s+(?:data de\s+)?" + DATE_ANY, re.I)),
    ("reference_month", re.compile(r"(?:în|in)\s+luna\s+([a-zăâîșț]+\s+\d{4}|\d{2}[./]\d{4})", re.I)),
    ("declared_income", re.compile(r"venit(?:ul)?\s*(net|brut|salarial)?[^0-9]{0,40}?(" + MONEY_RE.pattern + r")\s*(lei|ron|eur)", re.I)),
    ("issue_date", re.compile(r"(?:eliberat[ăa]?|emis[ăa]?)[^0-9]{0,30}?" + DATE_ANY, re.I)),
]


def _prose(ex: Extraction):
    text = " ".join(l.text for l in ex.lines)
    for key, rx in PROSE:
        if ex.has(key) or key not in SPECS[ex.doc_type]:
            continue
        m = rx.search(text)
        if not m:
            continue
        line = _line_of(ex, m.group(m.lastindex if key != "declared_income" else 2))
        if key == "declared_income":
            amt = parse_money(m.group(2))
            if amt is not None:
                kind = (m.group(1) or "").lower()
                basis = {"net": "net", "brut": "gross"}.get(kind, "unknown")
                ex.add(key, f"{amt:.2f}", line, currency=parse_currency(m.group(m.lastindex)), basis=basis)
        elif key in ("employment_start", "issue_date"):
            d = parse_date(m.group(1))
            if d:
                ex.add(key, d.isoformat(), line)
        elif key == "reference_month":
            mm = parse_month(m.group(1))
            if mm:
                ex.add(key, mm, line)
        else:
            ex.add(key, m.group(1).strip(), line)


def _line_of(ex: Extraction, fragment: str) -> Line:
    for l in ex.lines:
        if fragment and fragment in l.text:
            return l
    return ex.lines[0]


# ------------------------------------------------------------------ statement table

AMOUNT_COLS = ("debit", "credit", "suma", "sume", "sold", "retrase", "adaugate", "primite", "incasate", "depuse",
               "intrari", "iesiri", "platite")
COL_MEANING = {"retrase": "debit", "platite": "debit", "iesiri": "debit", "adaugate": "credit", "primite": "credit",
               "incasate": "credit", "depuse": "credit", "intrari": "credit", "sume": "suma"}


def _parse_transactions(ex: Extraction):
    rows: dict[tuple[int, int], list] = {}
    for pno, ws in ex.words.items():
        tol = 4 if pno in ex.ocr_pages else 0
        for w in ws:
            y = round(w[3])
            key = next((k for k in rows if k[0] == pno and abs(k[1] - y) <= tol), (pno, y))
            rows.setdefault(key, []).append(w)
    header = None
    last_tx = None
    currency = _doc_currency(ex)
    for (pno, y), ws in sorted(rows.items()):
        ws.sort(key=lambda w: w[0])
        toks = [norm_label(w[4]) for w in ws]
        if any(t.startswith("data") for t in toks) and any(t in AMOUNT_COLS for t in toks):
            cols = {}
            i = 0
            while i < len(toks):
                t, w = toks[i], ws[i]
                nxt = toks[i + 1] if i + 1 < len(toks) else ""
                if t in ("suma", "sume") and (nxt in ("debit", "credit") or nxt in COL_MEANING):
                    cols.setdefault(COL_MEANING.get(nxt, nxt), w[0])   # "Suma debit" / "Sume retrase": column starts at "Suma"
                    i += 2
                    continue
                if t in AMOUNT_COLS:
                    cols.setdefault(COL_MEANING.get(t, t), w[0])
                i += 1
            header = cols
            last_tx = None
            continue
        if header is None:
            continue
        d, used = None, 0
        for k in (1, 3, 2):                                  # "15.10.2026" or "15 oct. 2026"
            d = parse_date(" ".join(w[4] for w in ws[:k]))
            if d:
                used = k
                break
        if not d:
            # continuation rows ("Către: ...", "De la: ...") enrich the previous transaction
            if last_tx is not None and ws[0][0] > ex.transactions[last_tx].source.bbox[0] + 20 \
                    and not any(norm_label(w[4]) in ("sold", "total") for w in ws):
                t_ = ex.transactions[last_tx]
                extra = " ".join(w[4] for w in ws)
                ex.transactions[last_tx] = t_.model_copy(update={
                    "description": f"{t_.description} | {extra}", "counterparty": f"{t_.counterparty} | {extra}"})
            continue
        first_col = min(header.values()) - 15
        num_ws = [w for w in ws[used:] if w[0] >= first_col and re.fullmatch(r"[+-]?[\d.,]+", w[4])]
        cur_ws = [w for w in ws[used:] if w[0] >= first_col and re.fullmatch(r"RON|EUR|USD|GBP|lei", w[4])]
        desc_ws = [w for w in ws[used:] if w not in num_ws and w not in cur_ws]
        by_col: dict[str, list] = {}
        for w in num_ws:
            col = min(header, key=lambda h: abs(header[h] - w[0]))
            by_col.setdefault(col, []).append(w)
        value = None
        for col in ("debit", "credit", "suma"):
            if col in by_col:
                v = parse_money(" ".join(w[4] for w in by_col[col]))
                if v is None or v == 0 and col in ("debit", "credit"):
                    continue
                value = -abs(v) if col == "debit" else abs(v) if col == "credit" else v
                break
        if value is None:
            numeric = [parse_money(" ".join(w[4] for w in by_col[k])) for k in ('debit', 'credit') if k in by_col]
            if numeric and all(v == 0 for v in numeric):
                value = Decimal(0)
            else:
                continue
        desc = " ".join(w[4] for w in desc_ws)
        bbox = (ws[0][0], ws[0][1], ws[-1][2], ws[-1][3])
        idx = len(ex.transactions) + 1
        row_cur = parse_currency(" ".join(w[4] for w in cur_ws)) if cur_ws else None
        last_tx = len(ex.transactions)
        ex.transactions.append(Transaction(
            tx_id=f"{ex.document.doc_id}:tx{idx:03d}", doc_id=ex.document.doc_id, booked_on=d,
            amount=value, currency=row_cur or currency or "RON", counterparty=desc, description=desc,
            balance_after=parse_money(" ".join(w[4] for w in by_col["sold"])) if "sold" in by_col else None,
            source=SourceSpan(doc_id=ex.document.doc_id, page=pno, bbox=tuple(round(v, 1) for v in bbox),
                              text=" ".join(w[4] for w in ws)),
        ))


def extract_case(case_id: str, docs_dir: Path) -> list[Extraction]:
    return [extract_document(case_id, p) for p in sorted(docs_dir.glob("*.pdf"))]
