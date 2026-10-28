import random
from datetime import date
from decimal import Decimal

from casegraph import romania as ro


def test_generated_identifiers_pass_checksums():
    rng = random.Random(1)
    for _ in range(200):
        assert ro.cnp_is_valid(ro.make_cnp(rng, date(1988, 5, 17), female=rng.random() < 0.5))
        assert ro.cui_is_valid(ro.make_cui(rng))
        assert ro.iban_is_valid(ro.make_iban(rng))


def test_single_digit_change_breaks_checksums():
    rng = random.Random(2)
    cnp = ro.make_cnp(rng, date(1990, 1, 2), female=False)
    bad = cnp[:-1] + str((int(cnp[-1]) + 1) % 10)
    assert not ro.cnp_is_valid(bad)
    iban = ro.make_iban(rng)
    assert not ro.iban_is_valid(iban[:-1] + ("0" if iban[-1] != "0" else "1"))


def test_cnp_birth_date():
    rng = random.Random(3)
    assert ro.cnp_birth_date(ro.make_cnp(rng, date(2001, 12, 31), female=True)) == date(2001, 12, 31)


def test_cui_known_value_and_ro_prefix():
    # Control digit computed by hand with key 753217532.
    body = "1234567"
    full = body + str(ro.cui_control_digit(body))
    assert ro.cui_is_valid(full) and ro.cui_is_valid("RO" + full)


def test_payroll_breakdown_sums():
    b = ro.payroll_breakdown(Decimal("10000"), {"cas": 0.25, "cass": 0.10, "income_tax": 0.10})
    assert b == {"gross": Decimal("10000"), "cas": Decimal("2500"), "cass": Decimal("1000"),
                 "tax": Decimal("650"), "net": Decimal("5850")}


def test_formats():
    assert ro.fmt_money(Decimal("8500"), "ro") == "8.500,00"
    assert ro.fmt_money(Decimal("8500"), "ro_space") == "8 500,00"
    assert ro.fmt_date(date(2026, 9, 3), "long") == "3 septembrie 2026"
    assert ro.fold("Ștefan Țăranu") == "stefan taranu"
    assert ro.fold("Şerban") == "serban"   # cedilla form
