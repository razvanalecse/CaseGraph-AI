"""Parsers for Romanian money, date and month strings."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from casegraph.romania import MONTHS_RO, fold

MONEY_RE = re.compile(r"[+-]?\d{1,3}(?:,\d{3})+\.\d{2}|[+-]?\d{1,3}(?:[.\u00a0 ]\d{3})+(?:,\d{2})?|[+-]?\d+(?:[.,]\d{2})?")
DATE_DOT = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b")
DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
DATE_LONG = re.compile(r"\b(\d{1,2})\s+(" + "|".join(MONTHS_RO) + r")\s+(\d{4})\b")
MONTH_LONG = re.compile(r"\b(" + "|".join(MONTHS_RO) + r")\s+(\d{4})\b")
MONTH_ABBR = {"ian": 1, "jan": 1, "feb": 2, "mar": 3, "apr": 4, "mai": 5, "may": 5, "iun": 6, "jun": 6,
              "iul": 7, "jul": 7, "aug": 8, "sep": 9, "sept": 9, "oct": 10, "noi": 11, "nov": 11, "dec": 12}
DATE_ABBR = re.compile(r"\b(\d{1,2})\s+(" + "|".join(sorted(MONTH_ABBR, key=len, reverse=True)) + r")\.?\s+(\d{4})\b")
MONTH_NUM = re.compile(r"\b(\d{2})[/.](\d{4})\b")


def parse_money(s: str) -> Decimal | None:
    s = s.replace("−", "-")
    s = re.sub(r"(\d)[-–](\d{3}[,.]\d{2})\b", r"\1.\2", s)        # OCR reads "3.418,00" as "3-418,00"
    m = MONEY_RE.search(s)
    if not m:
        return None
    raw = m.group(0).replace(" ", " ")
    if re.fullmatch(r"[+-]?\d{1,3}(?:,\d{3})+\.\d{2}", raw):        # 1,234.56
        return Decimal(raw.replace(",", ""))
    if "," in raw and re.search(r",\d{2}$", raw):
        raw = raw.replace(".", "").replace(" ", "").replace(",", ".")
    else:
        raw = raw.replace(" ", "").replace(",", "")
        if raw.count(".") > 1 or re.search(r"\.\d{3}$", raw):
            raw = raw.replace(".", "")
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def parse_date(s: str) -> date | None:
    f = fold(s)
    for rx, order in ((DATE_ISO, "ymd"), (DATE_DOT, "dmy")):
        m = rx.search(f)
        if m:
            a, b, c = (int(x) for x in m.groups())
            y, mo, d = (a, b, c) if order == "ymd" else (c, b, a)
            try:
                return date(y, mo, d)
            except ValueError:
                return None
    m = DATE_LONG.search(f)
    if m:
        return date(int(m.group(3)), MONTHS_RO.index(m.group(2)) + 1, int(m.group(1)))
    m = DATE_ABBR.search(f)                      # "15 oct. 2026", "3 ian 2026"
    if m:
        try:
            return date(int(m.group(3)), MONTH_ABBR[m.group(2)], int(m.group(1)))
        except ValueError:
            return None
    return None


def parse_month(s: str) -> str | None:
    f = fold(s)
    m = MONTH_LONG.search(f)
    if m:
        return f"{m.group(2)}-{MONTHS_RO.index(m.group(1)) + 1:02d}"
    m = MONTH_NUM.search(f)
    if m and 1 <= int(m.group(1)) <= 12:
        return f"{m.group(2)}-{m.group(1)}"
    m = re.search(r"\b(\d{4})-(\d{2})\b", f)
    if m:
        return f"{m.group(1)}-{m.group(2)}"
    return None


def parse_currency(s: str) -> str | None:
    f = fold(s)
    if re.search(r"\beur\b", f):
        return "EUR"
    if re.search(r"\b(lei|ron)\b", f):
        return "RON"
    return None
