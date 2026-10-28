"""Scenario families. Each function edits what the documents show and declares
the expected status of the findings it affects. Every problem family has a
benign twin that looks similar on the surface but has a different correct
status, so a system that flags every surface mismatch is penalised."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from casegraph import romania as ro
from casegraph.models import FindingStatus as S
from casegen.latent import LatentCase, Payment, add_months, salary_desc, salary_payment, tx_key

CERT = "salary_certificate"


def k(doc: str, key: str) -> str:
    return f"{doc}.{key}"


# ------------------------------------------------------------------ families

def s01_consistent(lc: LatentCase) -> None:
    lc.description = "Toate documentele sunt consistente."


def s02_salary_mismatch(lc: LatentCase) -> None:
    rng = lc.rng
    if not lc.twin:
        factor = Decimal(str(rng.uniform(1.10, 1.40)))
        lc.shown["certificate_amount"] = ro.q0(lc.net * factor / 50) * 50
        lc.set_truth("R05", S.CONTRADICTED, ["genuine_inconsistency"],
                     [k(CERT, "declared_income"), k("payslip", "net")])
        lc.description = "Adeverința declară un salariu net mai mare decât fluturașul și încasările."
    else:
        new_gross = ro.q0(lc.gross * Decimal(str(rng.uniform(1.12, 1.30))) / 10) * 10
        eff = add_months(lc.pay_month, 1)
        lc.shown["addendum"] = {"new_gross": new_gross, "effective_from": eff, "number": rng.randint(2, 9)}
        lc.shown["certificate_amount"] = lc.breakdown(new_gross)["net"]
        lc.shown["certificate_ref_month"] = eff
        # The certificate can only report the raised month once that month has ended.
        lc.shown["certificate_issue"] = max(lc.shown["certificate_issue"], add_months(eff, 1))
        lc.documents.append("addendum")
        lc.set_truth("R05", S.EXPLAINED, ["salary_change_documented"],
                     [k(CERT, "declared_income"), k("payslip", "net"), k("addendum", "new_gross")])
        lc.set_truth("R13", S.INSUFFICIENT, ["missing_document"],
                     [k(CERT, "reference_month"), k("payslip", "pay_month")],
                     "Payslip for the certificate month is needed.")
        lc.description = "Mărire documentată prin act adițional; adeverința raportează luna nouă, fluturașul luna veche."


def s03_multiple_payments(lc: LatentCase) -> None:
    rng = lc.rng
    for month in (add_months(lc.pay_month, -1), lc.pay_month):
        pay = salary_payment(lc, month)
        lc.payments.remove(pay)
        advance = ro.q0(lc.net * Decimal(str(rng.uniform(0.35, 0.5))))
        adv = Payment(month.replace(day=rng.randint(24, 27)), advance, lc.employer_canonical,
                      salary_desc(rng, month, "advance"))
        bal = Payment(pay.booked_on, lc.net - advance, lc.employer_canonical, salary_desc(rng, month, "balance"))
        lc.payments += [adv, bal]
        if month == lc.pay_month:
            cur_adv, cur_bal = adv, bal
    if not lc.twin:
        lc.set_truth("R07", S.EXPLAINED, ["multiple_payments", "partial_payment"],
                     [k("payslip", "net"), tx_key(cur_adv), tx_key(cur_bal)])
        lc.description = "Salariu plătit în două tranșe (avans + lichidare), ambele pe extras."
    else:
        lc.statement_start = add_months(lc.pay_month, 1)
        lc.set_truth("R07", S.INSUFFICIENT, ["multiple_payments", "missing_document"],
                     [k("payslip", "net"), tx_key(cur_bal)])
        lc.set_truth("R11", S.INSUFFICIENT, ["missing_document"],
                     [k("bank_statement", "period_start"), k("payslip", "pay_month")])
        lc.description = "Salariu în două tranșe; avansul cade înaintea perioadei extrasului."


def s04_gross_net(lc: LatentCase) -> None:
    lc.shown["certificate_basis_label"] = "unknown"
    if not lc.twin:
        lc.shown["certificate_amount"] = lc.gross
        lc.set_truth("R05", S.EXPLAINED, ["gross_net"],
                     [k(CERT, "declared_income"), k("payslip", "gross"), k("payslip", "net")])
        lc.description = "Adeverința indică salariul brut fără să-l eticheteze."
    else:
        lc.shown["certificate_amount"] = ro.q0(lc.gross * Decimal("1.06") / 10) * 10
        lc.set_truth("R05", S.CONTRADICTED, ["genuine_inconsistency"],
                     [k(CERT, "declared_income"), k("payslip", "gross"), k("payslip", "net")])
        lc.description = "Suma din adeverință nu corespunde nici brutului, nici netului."


def s05_period_shift(lc: LatentCase) -> None:
    rng = lc.rng
    pay = salary_payment(lc, lc.pay_month)
    nxt = add_months(lc.pay_month, 1)
    if not lc.twin:
        pay.booked_on = nxt.replace(day=rng.randint(17, 24))
        lc.set_truth("R07", S.EXPLAINED, ["period_shift"], [k("payslip", "net"), tx_key(pay)])
        lc.description = "Salariul lunii a fost plătit cu întârziere, după fereastra obișnuită."
    else:
        pay.booked_on = nxt.replace(day=rng.randint(23, 27))
        lc.statement_end = nxt.replace(day=19)
        lc.set_truth("R07", S.INSUFFICIENT, ["period_shift", "missing_document"], [k("payslip", "net")])
        lc.description = "Plata întârziată a salariului cade după sfârșitul extrasului."


def s06_employer_names(lc: LatentCase) -> None:
    core, form = lc.employer_core, lc.employer_form
    dotted = "S.R.L." if form == "SRL" else "S.A."
    if not lc.twin:
        lc.shown["employer_name"].update({
            "employment_contract": f"S.C. {core} {dotted}",
            "salary_certificate": f"SC {core.upper()} {form}",
            "payslip": f"{core} {dotted}",
            "bank_statement": ro.fold(f"{core} {form}").upper(),
        })
        lc.description = "Numele angajatorului scris în patru feluri; același CUI peste tot."
    else:
        other = ro.make_cui(lc.rng)
        lc.shown["employer_name"]["salary_certificate"] = f"{core} Solutions {form}"
        lc.shown["employer_cui"]["salary_certificate"] = other
        lc.set_truth("R03", S.CONTRADICTED, ["genuine_inconsistency"],
                     [k(CERT, "employer_cui"), k("employment_contract", "employer_cui")])
        lc.description = "Adeverință emisă de o firmă cu nume asemănător, dar alt CUI."


def s07_employment_dates(lc: LatentCase) -> None:
    if not lc.twin:
        lc.shown["certificate_start"] = lc.employment_start + timedelta(days=lc.rng.randint(60, 400))
        lc.set_truth("R08", S.CONTRADICTED, ["genuine_inconsistency"],
                     [k("employment_contract", "employment_start"), k(CERT, "employment_start")])
        lc.description = "Data angajării din adeverință diferă de cea din contract."
    else:
        lc.shown["certificate_start"] = lc.signing_date
        lc.set_truth("R08", S.EXPLAINED, ["date_semantics"],
                     [k("employment_contract", "employment_start"), k(CERT, "employment_start"),
                      k("employment_contract", "signing_date")])
        lc.description = "Adeverința folosește data semnării contractului în locul datei de început."


def s08_missing_transactions(lc: LatentCase) -> None:
    debits = [p for p in lc.payments if p.amount < 0]
    if not lc.twin:
        for p in lc.rng.sample(debits, k=min(4, len(debits))):
            p.shown = False
        salary_payment(lc, lc.pay_month).shown = False
        lc.set_truth("R14", S.INSUFFICIENT, ["missing_document", "extraction_error"],
                     [k("bank_statement", "opening_balance"), k("bank_statement", "closing_balance")])
        lc.set_truth("R07", S.INSUFFICIENT, ["missing_document", "period_shift"], [k("payslip", "net")])
        lc.description = "Extrasul omite mai multe tranzacții, inclusiv salariul."
    else:
        for p in debits[3:]:
            lc.payments.remove(p)
        lc.description = "Extras cu puține tranzacții, dar complet; soldurile se reconciliază."


def s09_expired(lc: LatentCase) -> None:
    if not lc.twin:
        lc.shown["certificate_issue"] = lc.case_date - timedelta(days=lc.rng.randint(36, 60))
        lc.set_truth("R10", S.CONTRADICTED, ["genuine_inconsistency"], [k(CERT, "issue_date")])
        lc.description = "Adeverința de venit e mai veche de 30 de zile."
    else:
        lc.shown["certificate_issue"] = lc.case_date - timedelta(days=30)
        lc.description = "Adeverința emisă exact cu 30 de zile înainte de data dosarului."


def s10_identity(lc: LatentCase) -> None:
    lc.shown["person_name"]["salary_certificate"] = ro.fold(f"{lc.last} {lc.first}").title()
    if not lc.twin:
        lc.shown["certificate_cnp"] = False
        lc.set_truth("R02", S.INSUFFICIENT, ["name_variant", "missing_document"],
                     [k(CERT, "person_name"), k("id_record", "cnp")])
        lc.description = "Adeverința numește solicitantul fără CNP și cu o variantă de nume."
    else:
        lc.description = "Ordinea numelui și diacriticele diferă, CNP-ul coincide."


def s11_currency(lc: LatentCase) -> None:
    rng = lc.rng
    lc.currency = "EUR"
    lc.gross = Decimal(rng.randrange(1500, 4500, 10))
    lc.shown["payslip_currency"] = "EUR"
    for p in lc.payments:
        if p.amount > 0:
            p.amount = lc.net
        else:
            p.amount = ro.q2(p.amount / 5)
    fx = Decimal(rng.randrange(49500, 51500)) / 10000
    lc.shown["certificate_amount"] = ro.q0(lc.net * fx)
    if not lc.twin:
        lc.set_truth("R12", S.INSUFFICIENT, ["fx_conversion"], [k(CERT, "declared_income"), k("payslip", "net")])
        lc.set_truth("R05", S.INSUFFICIENT, ["fx_conversion"], [k(CERT, "declared_income"), k("payslip", "net")])
        lc.description = "Salariu în EUR, adeverință în RON, fără curs valutar documentat."
    else:
        lc.shown["fx_rate"] = fx
        lc.set_truth("R05", S.EXPLAINED, ["fx_conversion"],
                     [k(CERT, "declared_income"), k("payslip", "net"), k("payslip", "fx_rate")])
        lc.description = "Salariu în EUR; fluturașul indică cursul folosit în adeverință."


def s13_abbreviated_payer(lc: LatentCase) -> None:
    """Salary credited under an abbreviated payer name that name matching cannot
    link to the employer. Needs judgement (the investigator agent) to attribute;
    the numeric test then decides."""
    initials = ".".join(w[0] for w in lc.employer_core.split()) + ". " + lc.employer_form
    pay = salary_payment(lc, lc.pay_month)
    m = ro.MONTHS_RO[lc.pay_month.month - 1][:3].upper()
    if not lc.twin:
        pay.counterparty = initials
        pay.description = f"PLATA SAL {m}"
        lc.set_truth("R07", S.EXPLAINED, ["name_variant"], [k("payslip", "net"), tx_key(pay)])
        lc.description = "Salariu virat sub inițialele angajatorului; potrivirea de nume nu-l recunoaște."
    else:
        lc.payments.remove(pay)
        other = Payment(pay.booked_on, ro.q0(lc.net * Decimal("0.31")), initials, f"DECONT CHELTUIELI {m}")
        lc.payments.append(other)
        lc.set_truth("R07", S.INSUFFICIENT, ["missing_document", "period_shift"], [k("payslip", "net")])
        lc.description = "O încasare de la un plătitor cu inițialele angajatorului, dar suma nu e salariul."


# ------------------------------------------------------------------ edge cases and exceptions

def s14_payroll_error(lc: LatentCase) -> None:
    """Employer's payslip arithmetic is wrong (net does not follow from gross)."""
    delta = Decimal(lc.rng.choice([150, 230, 410])) if not lc.twin else Decimal(1)
    lc.shown["payslip_net_delta"] = delta
    printed = lc.net + delta
    for p in lc.payments:
        if p.amount == lc.net and p.counterparty == lc.employer_canonical:
            p.amount = printed
    lc.shown["certificate_amount"] = printed
    if not lc.twin:
        lc.set_truth("R06", S.CONTRADICTED, ["genuine_inconsistency"], [k("payslip", "gross"), k("payslip", "net")])
        lc.description = "Netul de pe fluturaș nu rezultă din brut (eroare de calcul a angajatorului)."
    else:
        lc.description = "Netul diferă cu 1 leu față de calculul teoretic (rotunjire acceptată)."


def s15_cash_salary(lc: LatentCase) -> None:
    """No salary ever reaches the account (cash payment or another account)."""
    for month in (add_months(lc.pay_month, -1), lc.pay_month):
        lc.payments.remove(salary_payment(lc, month))
    lc.twin = False
    lc.set_truth("R07", S.INSUFFICIENT, ["missing_document", "period_shift", "different_account"], [k("payslip", "net")])
    lc.description = "Niciun salariu în extras: plată cash sau în alt cont."


def s16_joint_account(lc: LatentCase) -> None:
    other = lc.rng.choice(["MARIA", "ANDREI", "ELENA", "MIHAI"])
    lc.shown["person_name"]["bank_statement"] = f"{lc.last.upper()} {lc.first.upper()} ȘI {lc.last.upper()} {other}"
    if not lc.twin:
        lc.description = "Cont comun: extrasul are doi titulari; IBAN-ul e cel declarat."
    else:
        lc.iban_statement = ro.make_iban(lc.rng)
        lc.set_truth("R04", S.CONTRADICTED, ["genuine_inconsistency"], [k("bank_statement", "iban"), k("id_record", "iban")])
        lc.description = "Cont comun, dar extrasul e pentru alt IBAN decât cel declarat."


def s17_bonus_month(lc: LatentCase) -> None:
    """Payslip month includes a bonus; the certificate states the usual net."""
    bonus = ro.q0(lc.gross * Decimal(str(lc.rng.uniform(0.15, 0.4))) / 10) * 10
    lc.shown["bonus"] = bonus
    new_net = lc.breakdown(lc.gross + bonus)["net"]
    pay = salary_payment(lc, lc.pay_month)
    pay.amount = new_net
    lc.shown["certificate_amount"] = lc.net if not lc.twin else ro.q0(lc.net * Decimal("1.08"))
    if not lc.twin:
        lc.set_truth("R05", S.EXPLAINED, ["bonus_or_reimbursement"],
                     [k(CERT, "declared_income"), k("payslip", "net"), k("payslip", "bonus")])
        lc.description = "Luna de pe fluturaș include o primă; adeverința declară salariul obișnuit."
    else:
        lc.set_truth("R05", S.CONTRADICTED, ["genuine_inconsistency"],
                     [k(CERT, "declared_income"), k("payslip", "net"), k("payslip", "bonus")])
        lc.description = "Fluturaș cu primă, dar suma din adeverință nu corespunde nici salariului obișnuit."


def s18_contract_ended(lc: LatentCase) -> None:
    issue = lc.shown["certificate_issue"]
    if not lc.twin:
        lc.shown["contract_end"] = issue - timedelta(days=lc.rng.randint(10, 40))
        lc.set_truth("R09", S.CONTRADICTED, ["genuine_inconsistency"],
                     [k("employment_contract", "employment_end"), k(CERT, "issue_date")])
        lc.description = "Contractul pe durată determinată s-a încheiat înainte de emiterea adeverinței."
    else:
        lc.shown["contract_end"] = lc.case_date + timedelta(days=lc.rng.randint(60, 400))
        lc.description = "Contract pe durată determinată, încă activ la data dosarului."


def s19_id_expired(lc: LatentCase) -> None:
    if not lc.twin:
        lc.id_valid_until = lc.case_date - timedelta(days=lc.rng.randint(5, 90))
        lc.set_truth("R10", S.CONTRADICTED, ["genuine_inconsistency"], [k("id_record", "id_valid_until")])
        lc.description = "Actul de identitate a expirat înainte de data dosarului."
    else:
        lc.id_valid_until = lc.case_date + timedelta(days=1)
        lc.description = "Actul de identitate expiră a doua zi după data dosarului."


def s20_reversed_payment(lc: LatentCase) -> None:
    """Salary credited, then reversed (storno) by the bank."""
    pay = salary_payment(lc, lc.pay_month)
    back = pay.booked_on + timedelta(days=lc.rng.randint(1, 2))
    lc.payments.append(Payment(back, -pay.amount, lc.employer_canonical, "STORNO PLATA SALARIU"))
    if not lc.twin:
        lc.set_truth("R07", S.INSUFFICIENT, ["missing_document", "period_shift"], [k("payslip", "net")])
        lc.description = "Salariul a fost virat și apoi stornat; nu a rămas încasat."
    else:
        again = back + timedelta(days=2)
        lc.payments.append(Payment(again, pay.amount, lc.employer_canonical, "RETRIMITERE PLATA SALARIU"))
        lc.description = "Salariu stornat și retrimis două zile mai târziu."


def s21_duplicate_document(lc: LatentCase) -> None:
    lc.documents.append("payslip")
    lc.twin = False
    lc.description = "Același fluturaș încărcat de două ori."


def s22_wrong_person(lc: LatentCase) -> None:
    rng = lc.rng
    from casegen.latent import FIRST_F, FIRST_M, LAST
    female = rng.random() < 0.5
    other_first = rng.choice(FIRST_F if female else FIRST_M)
    other_last = rng.choice([x for x in LAST if x != lc.last])
    birth = lc.birth.replace(year=lc.birth.year + rng.choice([-7, -3, 4, 9]))
    lc.shown["payslip_identity"] = (f"{other_last} {other_first}", ro.make_cnp(rng, birth, female))
    lc.twin = False
    lc.set_truth("R02", S.CONTRADICTED, ["genuine_inconsistency"], [k("payslip", "cnp"), k("id_record", "cnp")])
    lc.description = "Fluturașul aparține altei persoane (alt nume și alt CNP)."


COMBINABLE = ["s03", "s04", "s06", "s09"]


def s12_combined(lc: LatentCase) -> None:
    picks = sorted(lc.rng.sample(COMBINABLE, k=2))
    lc.twin = False
    for p in picks:
        FAMILIES[p](lc)
    lc.description = "Combinat: " + " + ".join(picks)


FAMILIES = {
    "s01": s01_consistent, "s02": s02_salary_mismatch, "s03": s03_multiple_payments,
    "s04": s04_gross_net, "s05": s05_period_shift, "s06": s06_employer_names,
    "s07": s07_employment_dates, "s08": s08_missing_transactions, "s09": s09_expired,
    "s10": s10_identity, "s11": s11_currency, "s12": s12_combined,
    "s13": s13_abbreviated_payer,
    "s14": s14_payroll_error, "s15": s15_cash_salary, "s16": s16_joint_account, "s17": s17_bonus_month,
    "s18": s18_contract_ended, "s19": s19_id_expired, "s20": s20_reversed_payment,
    "s21": s21_duplicate_document, "s22": s22_wrong_person,
}
HAS_TWIN = {f for f in FAMILIES if f not in ("s01", "s12", "s15", "s21", "s22")}


def apply_scenario(lc: LatentCase) -> None:
    FAMILIES[lc.family](lc)
    _post_rules(lc)


def _post_rules(lc: LatentCase) -> None:
    """Truth consequences that follow mechanically from what the documents show."""
    ref = lc.shown["certificate_ref_month"]
    issue = lc.shown["certificate_issue"]
    # A certificate cannot report a month that had not ended when it was issued.
    if ref >= date(issue.year, issue.month, 1):
        ref = add_months(date(issue.year, issue.month, 1), -1)
        lc.shown["certificate_ref_month"] = ref
    if ref != lc.pay_month and lc.truth["R13"].status == S.CONSISTENT:
        lc.set_truth("R13", S.INSUFFICIENT, ["missing_document"],
                     [k(CERT, "reference_month"), k("payslip", "pay_month")],
                     "Certificate and payslip refer to different months.")
