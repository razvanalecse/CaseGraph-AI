"""Romanian identifiers, payroll arithmetic and formatting conventions.

All identifiers generated here are fictional. They pass the official checksums
so that validation logic can be exercised, but the IBAN bank code is the
non-existent "XTST" so a generated IBAN can never be mistaken for a real one.
"""
from __future__ import annotations

import random
import re
import unicodedata
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

CNP_KEY = "279146358279"
CUI_KEY = "753217532"
TEST_BANK_CODE = "XTST"

MONTHS_RO = [
    "ianuarie", "februarie", "martie", "aprilie", "mai", "iunie",
    "iulie", "august", "septembrie", "octombrie", "noiembrie", "decembrie",
]


# ---------------------------------------------------------------- CNP

def cnp_control_digit(first12: str) -> int:
    total = sum(int(d) * int(k) for d, k in zip(first12, CNP_KEY))
    rest = total % 11
    return 1 if rest == 10 else rest


def cnp_is_valid(cnp: str) -> bool:
    if not re.fullmatch(r"\d{13}", cnp or ""):
        return False
    if cnp_control_digit(cnp[:12]) != int(cnp[12]):
        return False
    return cnp_birth_date(cnp) is not None


def cnp_birth_date(cnp: str) -> date | None:
    century = {"1": 1900, "2": 1900, "5": 2000, "6": 2000}.get(cnp[0])
    if century is None:
        return None
    try:
        return date(century + int(cnp[1:3]), int(cnp[3:5]), int(cnp[5:7]))
    except ValueError:
        return None


def make_cnp(rng: random.Random, birth: date, female: bool) -> str:
    if birth.year >= 2000:
        sex = "6" if female else "5"
    else:
        sex = "2" if female else "1"
    county = f"{rng.randint(1, 40):02d}"
    serial = f"{rng.randint(1, 999):03d}"
    first12 = f"{sex}{birth.year % 100:02d}{birth.month:02d}{birth.day:02d}{county}{serial}"
    return first12 + str(cnp_control_digit(first12))


# ---------------------------------------------------------------- CUI

def cui_control_digit(body: str) -> int:
    padded = body.rjust(9, "0")
    total = sum(int(d) * int(k) for d, k in zip(padded, CUI_KEY))
    rest = (total * 10) % 11
    return 0 if rest == 10 else rest


def cui_is_valid(cui: str) -> bool:
    cui = normalize_cui(cui)
    if not re.fullmatch(r"\d{2,10}", cui):
        return False
    return cui_control_digit(cui[:-1]) == int(cui[-1])


def normalize_cui(cui: str) -> str:
    return re.sub(r"^(RO)", "", (cui or "").upper().replace(" ", ""))


def make_cui(rng: random.Random) -> str:
    body = str(rng.randint(10_000_000, 49_999_999))
    return body + str(cui_control_digit(body))


# ---------------------------------------------------------------- IBAN

def _iban_numeric(s: str) -> int:
    return int("".join(str(int(c, 36)) for c in s))


def iban_is_valid(iban: str) -> bool:
    """ISO 13616 mod-97 check; Romanian IBANs also checked for length and layout."""
    iban = (iban or "").replace(" ", "").upper()
    if iban.startswith("RO") and not re.fullmatch(r"RO\d{2}[A-Z]{4}[A-Z0-9]{16}", iban):
        return False
    if not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{10,30}", iban):
        return False
    return _iban_numeric(iban[4:] + iban[:4]) % 97 == 1


def make_iban(rng: random.Random) -> str:
    account = "".join(rng.choice("0123456789") for _ in range(16))
    bban = TEST_BANK_CODE + account
    check = 98 - _iban_numeric(bban + "RO00") % 97
    return f"RO{check:02d}{bban}"


def format_iban(iban: str) -> str:
    return " ".join(iban[i:i + 4] for i in range(0, len(iban), 4))


# ---------------------------------------------------------------- payroll

def q2(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def q0(x: Decimal) -> Decimal:
    return x.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def payroll_breakdown(gross: Decimal, rates: dict) -> dict[str, Decimal]:
    """Gross-to-net for a standard Romanian employment contract.

    Rates come from config (CAS, CASS, income tax) so they can be updated
    without code changes. Each contribution is rounded to whole lei, as on
    Romanian payslips. The personal deduction is taken as a flat config value;
    the generator only samples salaries above the deduction threshold, where
    it is zero.
    """
    cas = q0(gross * Decimal(str(rates["cas"])))
    cass = q0(gross * Decimal(str(rates["cass"])))
    deduction = Decimal(str(rates.get("personal_deduction", 0)))
    taxable = max(gross - cas - cass - deduction, Decimal(0))
    tax = q0(taxable * Decimal(str(rates["income_tax"])))
    net = gross - cas - cass - tax
    return {"gross": gross, "cas": cas, "cass": cass, "tax": tax, "net": net}


# ---------------------------------------------------------------- formatting

def fmt_money(amount: Decimal, style: str) -> str:
    """Render an amount in one of the Romanian conventions used by templates."""
    s = f"{amount:,.2f}"  # 8,500.00
    if style == "ro":       # 8.500,00
        return s.replace(",", "_").replace(".", ",").replace("_", ".")
    if style == "ro_space":  # 8 500,00
        return s.replace(",", " ").replace(".", ",")
    if style == "plain":    # 8500.00
        return f"{amount:.2f}"
    raise ValueError(style)


def fmt_date(d: date, style: str) -> str:
    if style == "dot":
        return d.strftime("%d.%m.%Y")
    if style == "iso":
        return d.isoformat()
    if style == "long":
        return f"{d.day} {MONTHS_RO[d.month - 1]} {d.year}"
    if style == "slash":
        return d.strftime("%d/%m/%Y")
    if style == "dash":
        return d.strftime("%d-%m-%Y")
    raise ValueError(style)


def fold(text: str) -> str:
    """Lowercase and strip diacritics (both cedilla and comma-below forms)."""
    norm = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in norm if not unicodedata.combining(c)).lower()
