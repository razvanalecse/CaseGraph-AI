"""Explainable arithmetic checks, independent from fraud conclusions.

Amounts stay Decimal; statements are checked in their printed transaction order.
Unsupported fiscal profiles and missing fields stay explicitly incomplete.
"""
from __future__ import annotations

import hashlib
import re
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING

from casegraph.models import EvidenceState
from casegraph.romania import cnp_birth_date, cnp_is_valid, fold, q0

FISCAL_SOURCE = 'https://static.anaf.ro/static/10/Anaf/legislatie/OPANAF_299_2025.pdf'
HOLIDAY_SOURCE = 'https://reges.inspectiamuncii.ro/informatii-utile/codul-muncii/'


def minimum_wage(month: date) -> Decimal | None:
    # Explicit supported periods; never silently reuse today's law for a different year.
    for start, end, amount in [(date(2023, 1, 1), date(2023, 9, 30), '3000'),
                              (date(2023, 10, 1), date(2024, 6, 30), '3300'),
                              (date(2024, 7, 1), date(2024, 12, 31), '3700'),
                              (date(2025, 1, 1), date(2026, 6, 30), '4050'),
                              (date(2026, 7, 1), date(2026, 12, 31), '4325')]:
        if start <= month <= end:
            return Decimal(amount)
    return None


def personal_deduction(gross: Decimal, minimum: Decimal, dependents: int) -> Decimal:
    if gross > minimum + 2000:
        return Decimal(0)
    steps = max(Decimal(0), ((gross - minimum) / 50).to_integral_value(rounding=ROUND_CEILING))
    rate = max(Decimal(0), [Decimal(x) for x in ('0.20', '0.25', '0.30', '0.35', '0.45')][min(max(dependents, 0), 4)] - steps * Decimal('0.005'))
    return q0(minimum * rate)


def payroll_check(claims) -> dict:
    c = {x.key: x for x in claims if x.state in (EvidenceState.SUBMITTED, EvidenceState.CONFIRMED)}
    out = {'status': 'incomplete', 'checks': [], 'notes': [], 'source': FISCAL_SOURCE,
           'scope': 'CIM standard în RON; cote CAS 25%, CASS 10%, impozit 10%; rotunjire la leu.'}
    if not all(k in c for k in ('gross', 'net', 'pay_month')):
        out['notes'].append('Sunt necesare brutul, netul și luna de venit.')
        return out
    try:
        month = date.fromisoformat(c['pay_month'].value + '-01')
        minimum = minimum_wage(month)
        money = lambda k, default='0': Decimal(c[k].value) if k in c else Decimal(default)
        gross, net = money('gross'), money('net')
        if not minimum or gross <= 0 or any(c[k].currency not in (None, 'RON') for k in ('gross', 'net')):
            out['notes'].append('Perioadă, monedă sau profil fiscal nesuportat; verificare manuală necesară.')
            return out
        out.update(month=c['pay_month'].value, minimum_wage=str(minimum))
        special = c.get('fiscal_profile')
        if special and fold(special.value).strip() not in ('standard', 'cim standard'):
            out['notes'].append('Regim special declarat; formula standard nu este aplicată.')
            return out
        if money('tax_exempt') or any(k in c for k in ('cas_base', 'cass_base', 'other_deductions')):
            out['notes'].append('Facilități, baze distincte sau alte deduceri: necesită verificarea regimului fiscal aplicabil.')
            return out
        explicit_deduction = 'personal_deduction' in c
        deduction = money('personal_deduction')
        main_job = fold(c['main_job'].value).strip() if 'main_job' in c else None
        no_main = main_job in ('nu', 'no')
        has_main = main_job in ('da', 'yes')
        known_context = no_main or has_main and 'dependents' in c and 'school_children' in c and 'cnp' in c and cnp_is_valid(c['cnp'].value)
        expected_deduction = Decimal(0) if no_main else None
        if known_context and has_main:
            deps, children = int(c['dependents'].value), int(c['school_children'].value)
            if not 0 <= deps <= 50 or not 0 <= children <= 50:
                raise ValueError('invalid dependents')
            expected_deduction = personal_deduction(gross, minimum, deps)
            birth = cnp_birth_date(c['cnp'].value)
            age = month.year - birth.year - ((month.month, month.day) < (birth.month, birth.day))
            if age < 26 and gross <= minimum + 2000:
                expected_deduction += q0(minimum * Decimal('0.15'))
            expected_deduction += 100 * children
        # Missing family context matters even above the basic threshold (school children deduction).
        if not explicit_deduction and expected_deduction is None:
            out['notes'].append('Deducerea personală nu este tipărită și lipsesc datele pentru calcul (funcție de bază, persoane în întreținere, copii, vârstă). Nu presupunem deducere zero.')
        if gross <= minimum + 300:
            out['notes'].append('Venit apropiat de minim: facilitatea de 300/200 lei, norma și fracția lunii trebuie confirmate. Fără verdict pe formula standard.')
            return out
        if expected_deduction is not None and not explicit_deduction:
            deduction = expected_deduction
        if deduction < 0 or deduction > gross:
            out['notes'].append('Deducere extrasă în afara limitelor; verifică citirea documentului.')
            return out
        def compare(key, label, expected, stated):
            gap = stated - expected
            out['checks'].append({'key': key, 'label': label, 'expected': str(expected), 'stated': str(stated),
                                  'difference': str(gap), 'status': 'pass' if abs(gap) <= 1 else 'fail',
                                  'source': c[key].sources[0].model_dump(mode='json') if key in c else None})
        cas, cass = q0(gross * Decimal('.25')), q0(gross * Decimal('.10'))
        for key, label, expected in [('cas', 'CAS · 25% din brut', cas), ('cass', 'CASS · 10% din brut', cass)]:
            if key in c:
                compare(key, label, expected, money(key))
        if expected_deduction is not None and explicit_deduction:
            compare('personal_deduction', 'Deducere personală · art. 77', expected_deduction, deduction)
        elif explicit_deduction:
            out['notes'].append('Deducerea tipărită este folosită în calcul; dreptul la deducere nu poate fi confirmat fără contextul familial și funcția de bază.')
        can_tax = explicit_deduction or expected_deduction is not None
        if can_tax:
            tax = q0(max(Decimal(0), gross - cas - cass - deduction) * Decimal('.10'))
            if 'tax' in c:
                compare('tax', 'Impozit · 10% din baza după contribuții și deduceri', tax, money('tax'))
            compare('net', 'Net · brut − CAS − CASS − impozit', gross - cas - cass - tax, net)
        # Independent printed arithmetic catches a changed component even when fiscal context is absent.
        if all(k in c for k in ('cas', 'cass', 'tax')):
            compare('net', 'Aritmetica sumelor tipărite', gross - money('cas') - money('cass') - money('tax'), net)
        missing_components = [k for k in ('cas', 'cass', 'tax') if k not in c]
        if missing_components:
            out['notes'].append('Componente netipărite sau necitite: ' + ', '.join(missing_components) + '.')
        out['status'] = 'review' if any(x['status'] == 'fail' for x in out['checks']) else 'partial' if out['notes'] else 'pass'
        out['notes'].append('Diferențele cer verificarea originalului și a excepțiilor fiscale; nu sunt verdict de fals.')
        return out
    except (ValueError, ArithmeticError):
        out['notes'].append('Date fiscale ambigue sau invalide; necesită verificare manuală.')
        return out


def statement_check(claims, transactions) -> dict:
    c = {x.key: x for x in claims if x.state in (EvidenceState.SUBMITTED, EvidenceState.CONFIRMED)}
    ts = [t for t in transactions if t.state in (EvidenceState.SUBMITTED, EvidenceState.CONFIRMED)]
    out = {'status': 'incomplete', 'rows': [], 'notes': [], 'checked': 0, 'total': len(ts)}
    if not ts or not any(t.balance_after is not None for t in ts):
        out['notes'].append('Extrasul nu conține solduri pe rând sau acestea nu au putut fi citite. Nu putem confirma calculul rând cu rând.')
        return out
    if len({t.currency for t in ts}) > 1:
        out['notes'].append('Extras cu mai multe monede; nu însumăm monede diferite.')
        return out
    dates = [t.booked_on for t in ts]
    asc, desc = dates == sorted(dates), dates == sorted(dates, reverse=True)
    if not asc and not desc:
        out['notes'].append('Ordinea tranzacțiilor nu este cronologică; confirmă ordinea de contabilizare.')
        return out
    if desc and not asc:
        ts = list(reversed(ts))
    out['order'] = 'reverse_printed' if desc and not asc else 'printed'
    opening = c.get('opening_balance')
    if opening and opening.currency not in (None, ts[0].currency):
        out['notes'].append('Moneda soldului inițial diferă de cea a tranzacțiilor.')
        return out
    prev = opening.money() if opening else None
    for idx, t in enumerate(ts, 1):
        expected = prev + t.amount if prev is not None else None
        gap = t.balance_after - expected if t.balance_after is not None and expected is not None else None
        status = 'missing' if gap is None else 'pass' if abs(gap) <= Decimal('.01') else 'fail'
        out['rows'].append({'row': idx, 'tx_id': t.tx_id, 'date': t.booked_on.isoformat(), 'description': t.description,
            'amount': str(t.amount), 'previous': str(prev) if prev is not None else None,
            'expected': str(expected) if expected is not None else None,
            'stated': str(t.balance_after) if t.balance_after is not None else None,
            'difference': str(gap) if gap is not None else None, 'status': status,
            'source': t.source.model_dump(mode='json') if t.source else None})
        # Check local transitions; avoid falsely repeating a mismatch on every subsequent row.
        prev = t.balance_after if t.balance_after is not None else expected
    out['checked'] = sum(r['status'] != 'missing' for r in out['rows'])
    fails = [r for r in out['rows'] if r['status'] == 'fail']
    out['status'] = 'review' if fails else 'pass' if out['checked'] == len(ts) else 'partial'
    out['first_mismatch'] = fails[0]['row'] if fails else None
    out['notes'].append('Verificare pe rândurile citite; o omisiune sau o citire greșită poate produce o diferență. Confirmă originalul.')
    return out


def orthodox_easter(year: int) -> date:
    # Julian computus converted to Gregorian; valid for supported years 1900–2099.
    a, b, c = year % 4, year % 7, year % 19
    d = (19 * c + 15) % 30
    e = (2 * a + 4 * b - d + 34) % 7
    return date(year, (d + e + 114) // 31, (d + e + 114) % 31 + 1) + timedelta(days=13)


def holiday(d: date) -> str | None:
    if not 2023 <= d.year <= 2099:
        return None
    fixed = {(1, 1): 'Anul Nou', (1, 2): 'Anul Nou', (1, 24): 'Unirea Principatelor',
             (5, 1): 'Ziua Muncii', (6, 1): 'Ziua Copilului', (8, 15): 'Adormirea Maicii Domnului',
             (11, 30): 'Sf. Andrei', (12, 1): 'Ziua Națională', (12, 25): 'Crăciun', (12, 26): 'Crăciun'}
    if d >= date(2023, 3, 9):
        fixed.update({(1, 6): 'Boboteaza', (1, 7): 'Sf. Ioan'})
    easter = orthodox_easter(d.year)
    moving = {easter - timedelta(days=2): 'Vinerea Mare', easter: 'Paște ortodox', easter + timedelta(days=1): 'Paște ortodox',
              easter + timedelta(days=49): 'Rusalii ortodoxe', easter + timedelta(days=50): 'Rusalii ortodoxe'}
    return fixed.get((d.month, d.day)) or moving.get(d)


def calendar_check(transactions) -> dict:
    rows = []
    for t in transactions:
        if t.state not in (EvidenceState.SUBMITTED, EvidenceState.CONFIRMED):
            continue
        reason = holiday(t.booked_on) or ('Weekend' if t.booked_on.weekday() >= 5 else None)
        if reason:
            rows.append({'tx_id': t.tx_id, 'date': t.booked_on.isoformat(), 'amount': str(t.amount),
                         'reason': reason, 'description': t.description,
                         'source': t.source.model_dump(mode='json') if t.source else None})
    return {'status': 'info', 'rows': rows, 'source': HOLIDAY_SOURCE,
            'detail': 'Calendar legal românesc 2023–2099, sărbători mobile ortodoxe. Plățile instant, intrabancare și operațiunile cu cardul pot fi înregistrate în zile nelucrătoare. Data singură nu dovedește o modificare și nu schimbă rutarea dosarului.'}


def check_result(res) -> dict:
    docs = []
    for d in res.documents:
        if d.state not in (EvidenceState.SUBMITTED, EvidenceState.CONFIRMED):
            continue
        claims = [c for c in res.claims if c.doc_id == d.doc_id]
        ts = [t for t in res.transactions if t.doc_id == d.doc_id]
        if d.doc_type in ('bank_statement', 'payslip'):
            docs.append({'doc_id': d.doc_id, 'file': d.filename, 'type': d.doc_type,
                **({'balance': statement_check(claims, ts), 'calendar': calendar_check(ts)} if d.doc_type == 'bank_statement'
                   else {'payroll': payroll_check(claims)})})
    return {'version': '1', 'documents': docs}


def fingerprints(path) -> dict:
    import pymupdf
    with pymupdf.open(path) as pdf:
        text = ' '.join(p.get_text() for p in pdf)
        normalized = re.sub(r'\s+', ' ', fold(text)).strip()
        # Blank/generic forms do not qualify as duplicate personal documents.
        content = hashlib.sha256(normalized.encode()).hexdigest() if len(normalized) >= 120 and len(re.findall(r'\d', normalized)) >= 12 else None
        # Layout is deliberately weak evidence, shown only with a common valid employer.
        layout = [(pno, round(s['bbox'][0] / 10), round(s['bbox'][1] / 10), round(s['size']), s['font'])
                  for pno, p in enumerate(pdf) for b in p.get_text('dict')['blocks'] if 'lines' in b
                  for l in b['lines'] for s in l['spans'] if s['text'].strip()]
        template = hashlib.sha256(repr(layout).encode()).hexdigest() if len(layout) >= 12 else None
    return {'content_sha256': content, 'template_sha256': template}
