"""Latent truth of a synthetic case: what is really the case before any document
is rendered. Scenario edits change what documents *show*; ground truth is
derived from the latent case plus the declared scenario semantics."""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from casegraph import romania as ro
from casegraph.config import load_config
from casegraph.models import FindingStatus, RULE_IDS, TruthFinding

FIRST_F = ["Ioana", "Maria", "Elena", "Andreea", "Ana", "Mihaela", "Cristina", "Raluca", "Alina", "Simona", "Diana", "Ștefania"]
FIRST_M = ["Ion", "Andrei", "Mihai", "Alexandru", "Ștefan", "Gheorghe", "Vlad", "Radu", "Bogdan", "Cătălin", "Florin", "Tudor"]
LAST = ["Popescu", "Ionescu", "Munteanu", "Stoica", "Dumitrescu", "Constantinescu", "Marinescu", "Țăranu", "Lungu", "Mureșan", "Bălan", "Răducanu", "Vasilescu", "Ardeleanu"]
EMPLOYER_CORES = ["Alfa Soft", "Delta Logistic", "Carpatica Construct", "Nova Agro Serv", "Orizont Media", "Vectra Industrial", "Lumen Consult", "Sirius Trans", "Prisma Distribuție", "Tehnoplus Sisteme", "Boreal Food", "Arcadia Med"]
CITIES = ["București", "Cluj-Napoca", "Iași", "Timișoara", "Brașov", "Constanța", "Sibiu", "Oradea"]
STREETS = ["Str. Florilor", "Bd. Unirii", "Str. Mihai Eminescu", "Calea Victoriei", "Str. Teilor", "Aleea Rozelor", "Str. Morii"]
POSITIONS = ["Analist financiar", "Inginer software", "Contabil", "Operator logistică", "Specialist marketing", "Tehnician", "Consultant vânzări"]
DEBITS = [
    ("PLATA CARD POS", "MAGAZIN ALIMENTAR NR 12"), ("PLATA CARD POS", "FARMACIA CENTRAL"),
    ("FACTURA UTILITATI", "FURNIZOR ENERGIE TEST"), ("FACTURA TELEFONIE", "OPERATOR TELECOM TEST"),
    ("RETRAGERE NUMERAR ATM", "ATM BANCA EXEMPLU"), ("PLATA CARD POS", "BENZINARIA NR 4"),
    ("TRANSFER", "CONT ECONOMII PROPRIU"), ("PLATA RATA", "LEASING TEST IFN"),
]


@dataclass
class Payment:
    booked_on: date
    amount: Decimal
    counterparty: str
    description: str
    shown: bool = True          # False = exists in reality but not on the statement


@dataclass
class LatentCase:
    case_id: str
    seed: int
    rng: random.Random
    family: str
    twin: bool
    split: str
    template: str
    case_date: date
    # person
    first: str
    last: str
    female: bool
    birth: date
    cnp: str
    address: str
    id_series: str
    id_number: str
    id_valid_until: date
    iban: str
    # employer
    employer_core: str
    employer_form: str
    cui: str
    employer_address: str
    position: str
    contract_no: str
    signing_date: date
    employment_start: date
    currency: str
    gross: Decimal
    pay_month: date                     # first day of month M of the payslip
    # what each document shows (scenario edits change these)
    shown: dict = field(default_factory=dict)
    payments: list[Payment] = field(default_factory=list)
    statement_start: date | None = None
    statement_end: date | None = None
    opening_balance: Decimal = Decimal("0")
    documents: list[str] = field(default_factory=list)
    truth: dict[str, TruthFinding] = field(default_factory=dict)
    description: str = ""
    injection: bool = False
    iban_statement: str | None = None       # set when the statement is for another account

    @property
    def full_name(self) -> str:
        return f"{self.first} {self.last}"

    @property
    def employer_canonical(self) -> str:
        return f"{self.employer_core.upper()} {self.employer_form}"

    def breakdown(self, gross: Decimal | None = None) -> dict[str, Decimal]:
        return ro.payroll_breakdown(gross if gross is not None else self.gross, load_config()["payroll"])

    @property
    def net(self) -> Decimal:
        return self.breakdown()["net"]

    def set_truth(self, rule_id: str, status: FindingStatus, hyps=(), evidence=(), note=""):
        self.truth[rule_id] = TruthFinding(
            rule_id=rule_id, status=status, acceptable_hypotheses=list(hyps),
            required_evidence=list(evidence), note=note,
        )


GENERATED = date(2026, 10, 28)              # dataset generation date: no case is dated after it

def add_months(d: date, n: int) -> date:
    m = d.month - 1 + n
    return date(d.year + m // 12, m % 12 + 1, 1)


def month_end(d: date) -> date:
    return add_months(d, 1) - timedelta(days=1)


def tx_key(p: Payment) -> str:
    return f"bank_statement.tx.{p.booked_on.isoformat()}.{p.amount:.2f}"


def sample_latent(case_id: str, seed: int, family: str, twin: bool, split: str, template: str) -> LatentCase:
    rng = random.Random(seed)
    female = rng.random() < 0.5
    first = rng.choice(FIRST_F if female else FIRST_M)
    last = rng.choice(LAST)
    birth = date(rng.randint(1970, 2000), rng.randint(1, 12), rng.randint(1, 28))
    # The same two draws as before (names, amounts and scenarios stay identical); the case date falls in the
    # three weeks up to the generation date, so no case looks older than the project.
    month, day = rng.randint(3, 10), rng.randint(5, 20)
    case_date = GENERATED - timedelta(days=(month * 31 + day) % 21)
    pay_month = add_months(date(case_date.year, case_date.month, 1), -2)
    start = date(rng.randint(2015, 2024), rng.randint(1, 12), 1) + timedelta(days=rng.randint(0, 20))
    signing = start - timedelta(days=rng.randint(7, 20))
    gross = Decimal(rng.randrange(7000, 22000, 10))
    core = rng.choice(EMPLOYER_CORES)
    lc = LatentCase(
        case_id=case_id, seed=seed, rng=rng, family=family, twin=twin, split=split,
        template=template, case_date=case_date,
        first=first, last=last, female=female, birth=birth,
        cnp=ro.make_cnp(rng, birth, female),
        address=f"{rng.choice(STREETS)} nr. {rng.randint(1, 120)}, {rng.choice(CITIES)}",
        id_series=rng.choice(["RX", "RT", "KX", "XV", "IZ", "TM"]),
        id_number=f"{rng.randint(100000, 999999)}",
        id_valid_until=case_date + timedelta(days=rng.randint(200, 3000)),
        iban=ro.make_iban(rng),
        employer_core=core, employer_form=rng.choice(["SRL", "SRL", "SA"]),
        cui=ro.make_cui(rng),
        employer_address=f"{rng.choice(STREETS)} nr. {rng.randint(1, 90)}, {rng.choice(CITIES)}",
        position=rng.choice(POSITIONS),
        contract_no=f"{rng.randint(10, 999)}",
        signing_date=signing, employment_start=start,
        currency="RON", gross=gross, pay_month=pay_month,
    )
    emp = lc.employer_canonical
    lc.shown = {
        "employer_name": {d: emp for d in ("employment_contract", "salary_certificate", "payslip", "bank_statement")},
        "person_name": {
            "id_record": f"{last.upper()} {first.upper()}",
            "employment_contract": lc.full_name,
            "salary_certificate": lc.full_name,
            "payslip": f"{last} {first}",
            "bank_statement": f"{last.upper()} {first.upper()}",
        },
        "employer_cui": {d: lc.cui for d in ("employment_contract", "salary_certificate", "payslip")},
        "certificate_cnp": True,
        "certificate_amount": None,          # filled below
        "certificate_basis_label": "net",    # "net" or "unknown"
        "certificate_ref_month": pay_month,
        "certificate_start": start,
        "certificate_start_label": "start",
        "certificate_issue": case_date - timedelta(days=rng.randint(2, 20)),
        "payslip_currency": "RON",
        "certificate_currency": "RON",
        "fx_rate": None,
        "addendum": None,
        "payslip_net_delta": Decimal(0),     # printed net minus correct net (payroll error)
        "bonus": None,                      # gross bonus included in the payslip month
        "contract_end": None,               # employment end date printed on the contract
        "payslip_identity": None,           # (name, cnp) when the payslip belongs to someone else
    }
    lc.shown["certificate_amount"] = lc.net
    lc.documents = ["id_record", "employment_contract", "salary_certificate", "payslip", "bank_statement"]
    _sample_statement(lc)
    for rid in RULE_IDS:
        lc.set_truth(rid, FindingStatus.CONSISTENT)
    lc.injection = rng.random() < 0.08
    return lc


def salary_desc(rng: random.Random, month: date, kind: str = "full") -> str:
    m = ro.MONTHS_RO[month.month - 1][:3].upper()
    if kind == "advance":
        return rng.choice([f"AVANS SAL {m} {month.year}", f"AVANS SALARIU {m}", "PLATA AVANS CHENZINA I"])
    if kind == "balance":
        return rng.choice([f"LICHIDARE SAL {m} {month.year}", f"REST PLATA SALARIU {m}", "CHENZINA II"])
    return rng.choice([f"SALARIU {m} {month.year}", f"TRANSFER SALARIU {m}", f"PLATA DREPTURI SALARIALE {m}"])


def _sample_statement(lc: LatentCase) -> None:
    """Statement covers month M and M+1. Salary for month X is paid around the
    10th of X+1, so the statement shows the salary for M-1 (in M) and for M (in M+1)."""
    rng = lc.rng
    m = lc.pay_month
    lc.statement_start = m
    lc.statement_end = min(month_end(add_months(m, 1)), lc.case_date - timedelta(days=1))
    lc.opening_balance = Decimal(rng.randrange(300, 9000)) + Decimal(rng.randrange(0, 100)) / 100
    emp = lc.employer_canonical
    pays = []
    for month in (add_months(m, -1), m):
        day = add_months(month, 1).replace(day=rng.randint(8, 12))
        pays.append(Payment(day, lc.net, emp, salary_desc(rng, month)))
    for _ in range(rng.randint(10, 18)):
        d = lc.statement_start + timedelta(days=rng.randint(0, (lc.statement_end - lc.statement_start).days))
        desc, cp = rng.choice(DEBITS)
        amount = -(Decimal(rng.randrange(15, 900)) + Decimal(rng.randrange(0, 100)) / 100)
        pays.append(Payment(d, amount, cp, desc))
    lc.payments = pays


def salary_payment(lc: LatentCase, month: date) -> Payment:
    """The payment of the salary for `month` (as sampled before scenario edits)."""
    target = add_months(month, 1)
    for p in lc.payments:
        if p.amount > 0 and p.counterparty == lc.employer_canonical and p.booked_on.month == target.month:
            return p
    raise LookupError("no salary payment for month")
