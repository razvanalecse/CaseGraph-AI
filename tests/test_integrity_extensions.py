"""Independent documents and real cryptography, without LLM calls or external services."""
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import io
import json

import pymupdf
import pytest

from casegraph.integrity import (calendar_check, fingerprints, holiday, minimum_wage,
                                 personal_deduction, payroll_check, statement_check)
from casegraph.models import Claim, SourceSpan, Transaction
from casegraph.pdf_authenticity import compare_qr, qr_codes, signatures


def claim(key, value, doc_type='payslip'):
    return Claim(claim_id=key, doc_id='d', doc_type=doc_type, key=key, value=str(value),
                 sources=[SourceSpan(doc_id='d', page=1, bbox=(1, 2, 3, 4), text=f'{key}: {value}')])


def tx(n, amount, balance=None, day=None):
    return Transaction(tx_id=str(n), doc_id='d', booked_on=day or date(2026, 3, n), amount=Decimal(amount),
                       balance_after=Decimal(balance) if balance is not None else None,
                       currency='RON', counterparty='test', description='Plată')


def pdf(path, text='Document financiar independent 1234567890123 ' * 5):
    with pymupdf.open() as d:
        p = d.new_page()
        p.insert_text((60, 60), text)
        d.set_metadata({'title': 'Original title'})
        d.save(path)
    return path


def test_actual_statement_columns_and_first_bad_row(tmp_path):
    from casegraph.extract.pdf_parser import extract_document
    path = tmp_path / 'statement.pdf'
    with pymupdf.open() as d:
        p = d.new_page()
        for y, text in [(40, 'Extras de cont'), (60, 'Moneda: RON'), (80, 'Sold initial: 1.000,00 RON'),
                        (100, 'Sold final: 1.050,00 RON')]:
            p.insert_text((60, y), text, fontsize=10)
        xs = [60, 160, 330, 410, 490]
        for y, vals in [(130, ['Data', 'Detalii', 'Debit', 'Credit', 'Sold']),
                        (150, ['02.03.2026', 'Salariu', '0,00', '100,00', '1.100,00']),
                        (170, ['03.03.2026', 'Cumparaturi', '500,00', '0,00', '1.050,00'])]:
            for x, val in zip(xs, vals):
                p.insert_text((x, y), val, fontsize=9)
        d.save(path)
    ex = extract_document('test', path)
    assert [t.amount for t in ex.transactions] == [Decimal('100'), Decimal('-500')]
    assert [t.balance_after for t in ex.transactions] == [Decimal('1100'), Decimal('1050')]
    result = statement_check(ex.claims, ex.transactions)
    assert result['status'] == 'review' and result['first_mismatch'] == 2
    assert result['rows'][1]['difference'] == '450.00'
    assert result['rows'][1]['source']['page'] == 1


def test_balance_localization_missing_and_reverse_order():
    opening = [claim('opening_balance', '1000', 'bank_statement')]
    ts = [tx(1, '100', '1100'), tx(2, '-500', '1050'), tx(3, '20', '1070')]
    rep = statement_check(opening, ts)
    assert [r['status'] for r in rep['rows']] == ['pass', 'fail', 'pass']
    assert statement_check(opening, list(reversed(ts)))['first_mismatch'] == 2
    assert statement_check(opening, [tx(1, '1')])['status'] == 'incomplete'
    assert statement_check([], [tx(1, '100', '1100'), tx(2, '-50', '1050')])['status'] == 'partial'
    assert Transaction.model_validate_json(ts[0].model_dump_json()).balance_after == Decimal('1100')


def test_balance_separates_currencies_and_hypotheticals():
    opening = [claim('opening_balance', '1000', 'bank_statement')]
    a, b = tx(1, '100', '1100'), tx(2, '-50', '1050')
    b.currency = 'EUR'
    assert statement_check(opening, [a, b])['status'] == 'incomplete'
    a.state = 'hypothetical'
    assert statement_check(opening, [a])['total'] == 0


def test_payroll_checks_components_and_uses_deduction():
    # 5000 − 1250 − 500 − round((3250 − 600)*10%) = 2985.
    claims = [claim(k, v) for k, v in dict(gross='5000', net='2985', cas='1250', cass='500', tax='265',
                                         personal_deduction='600', pay_month='2026-03').items()]
    rep = payroll_check(claims)
    assert rep['status'] == 'partial'
    assert all(c['status'] == 'pass' for c in rep['checks'])
    claims = [c.model_copy(update={'value': '1350'}) if c.key == 'cas' else c for c in claims]
    rep = payroll_check(claims)
    assert rep['status'] == 'review'
    assert any(c['key'] == 'cas' and c['status'] == 'fail' for c in rep['checks'])


def test_deduction_grid_and_effective_periods():
    assert minimum_wage(date(2026, 6, 1)) == 4050
    assert minimum_wage(date(2026, 7, 1)) == 4325
    assert minimum_wage(date(2027, 1, 1)) is None
    assert personal_deduction(Decimal('4050'), Decimal('4050'), 0) == 810
    assert personal_deduction(Decimal('4051'), Decimal('4050'), 0) == 790
    assert personal_deduction(Decimal('6050'), Decimal('4050'), 4) == 1013
    assert personal_deduction(Decimal('6051'), Decimal('4050'), 4) == 0
    # Missing family context / special regimes never becomes a confirmed lawful net.
    low = [claim(k, v) for k, v in dict(gross='4050', net='2574', pay_month='2026-03').items()]
    assert payroll_check(low)['status'] == 'incomplete'
    assert payroll_check(low + [claim('fiscal_profile', 'handicap')])['checks'] == []


def test_calendar_includes_orthodox_dates_and_never_accuses():
    assert holiday(date(2026, 4, 10)) == 'Vinerea Mare'
    assert holiday(date(2026, 4, 12)) == 'Paște ortodox'
    assert holiday(date(2026, 6, 1)) == 'Ziua Copilului'  # also Pentecost Monday
    assert holiday(date(2026, 1, 6)) == 'Boboteaza'
    assert holiday(date(2023, 1, 6)) is None  # introduced March 2023
    rep = calendar_check([tx(1, '4000', day=date(2026, 4, 12))])
    assert rep['status'] == 'info' and len(rep['rows']) == 1
    assert 'nu schimbă rutarea' in rep['detail']


def test_qr_comparison_is_not_issuer_authentication():
    assert compare_qr('{"net":"4250"}', 'Net: 4.250,00 RON')[0]['status'] == 'match'
    assert compare_qr('{"net":"7250"}', 'Net: 4.250,00 RON')[0]['status'] == 'mismatch'
    assert compare_qr('https://example.org/check?token=opaque', 'Net: 4.250,00 RON') == []
    assert compare_qr('{"cnp":"1900101123456"}', 'CNP: 1900101123456')[0]['status'] == 'match'


def test_real_qr_decoding_and_unsigned_pdf(tmp_path):
    import numpy as np
    from PIL import Image
    import zxingcpp
    barcode = zxingcpp.write_barcode(zxingcpp.BarcodeFormat.QRCode, '{"net":"7250"}', width=300, height=300)
    image = Image.fromarray(np.asarray(barcode))
    stream = io.BytesIO(); image.save(stream, format='PNG')
    path = tmp_path / 'qr.pdf'
    with pymupdf.open() as doc:
        p = doc.new_page(); p.insert_text((60, 60), 'Net: 4.250,00 RON')
        p.insert_image(pymupdf.Rect(60, 100, 210, 250), stream=stream.getvalue())
        doc.save(path)
    rep = qr_codes(path)
    assert rep['status'] == 'found' and rep['codes'][0]['status'] == 'mismatch'
    assert rep['codes'][0]['bbox'][0] >= 60
    assert signatures(path)['status'] == 'unsigned'


@pytest.fixture
def signed_pdf(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    from asn1crypto import x509 as asn1x509, keys
    from pyhanko.sign import signers
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko_certvalidator.registry import SimpleCertificateStore
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Test Bank Local')])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=30)).add_extension(x509.BasicConstraints(ca=True, path_length=None), True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=True, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True,
                encipher_only=None, decipher_only=None), True).sign(key, hashes.SHA256()))
    root = tmp_path / 'root.pem'; root.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    signer = signers.SimpleSigner(signing_cert=asn1x509.Certificate.load(cert.public_bytes(serialization.Encoding.DER)),
        signing_key=keys.PrivateKeyInfo.load(key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())),
        cert_registry=SimpleCertificateStore())
    original = pdf(tmp_path / 'unsigned.pdf')
    target = tmp_path / 'signed.pdf'
    with original.open('rb') as src, target.open('wb') as dst:
        signers.sign_pdf(IncrementalPdfFileWriter(src), signers.PdfSignatureMetadata(field_name='BankSignature'), signer=signer, output=dst)
    return target, root


def test_real_signature_separates_trust_and_tampering(signed_pdf, monkeypatch, tmp_path):
    path, root = signed_pdf
    monkeypatch.delenv('CASEGRAPH_SIGNATURE_TRUST_ROOTS', raising=False)
    sig = signatures(path)['signatures'][0]
    assert sig['status'] == 'untrusted' and sig['intact'] and sig['cryptographically_valid']
    monkeypatch.setenv('CASEGRAPH_SIGNATURE_TRUST_ROOTS', str(root))
    sig = signatures(path)['signatures'][0]
    assert sig['status'] == 'trusted' and sig['coverage'] == 'ENTIRE_FILE'
    altered = tmp_path / 'altered.pdf'
    data = path.read_bytes()
    assert b'Original title' in data
    altered.write_bytes(data.replace(b'Original title', b'Modified title', 1))
    sig = signatures(altered)['signatures'][0]
    assert sig['status'] == 'invalid' and sig['intact'] is False


def test_real_signature_detects_appended_page(signed_pdf):
    path, root = signed_pdf
    with pymupdf.open(path) as doc:
        doc.new_page().insert_text((60, 60), 'Added after signature')
        doc.saveIncr()
    sig = signatures(path)['signatures'][0]
    assert sig['modified_after_signing'] and sig['status'] == 'invalid'


def test_content_fingerprint_survives_metadata_changes(tmp_path):
    a = pdf(tmp_path / 'a.pdf')
    b = tmp_path / 'b.pdf'
    with pymupdf.open(a) as d:
        d.set_metadata({'title': 'Different export'})
        d.save(b)
    assert a.read_bytes() != b.read_bytes()
    assert fingerprints(a)['content_sha256'] == fingerprints(b)['content_sha256']
    assert fingerprints(pdf(tmp_path / 'empty.pdf', 'Blank form'))['content_sha256'] is None


def test_network_content_and_template_links(tmp_path, monkeypatch):
    from casegraph import store
    from casegraph.case_network import build_network
    monkeypatch.setattr(store, 'DB_PATH', tmp_path / 'n.db')
    from casegraph.romania import make_cui
    import random
    cui = make_cui(random.Random(42))
    rows = []
    for cid in 'ABC':
        raw = {'documents': [{'doc_id': 'p', 'filename': 'p.pdf', 'sha256': cid.lower() * 64, 'doc_type': 'payslip'}],
            'claims': [{'claim_id': 'c', 'doc_id': 'p', 'key': 'employer_cui', 'value': cui}],
            'report': {'document_fingerprints': [{'doc_id': 'p', 'content_sha256': '1' * 64, 'template_sha256': '2' * 64}]}}
        rows.append({'case_id': cid, 'description': '', 'run_id': cid, 'created_at': '', 'result_json': json.dumps(raw)})
    assert not any(g['kind'] == 'template' for g in build_network(rows[:2], 2)['groups'])
    groups = build_network(rows, 3)['groups']
    assert {g['kind'] for g in groups} >= {'document_content', 'template'}


def test_r06_deduction_and_unknown_context():
    from casegraph.rules import CaseView, r06_gross_net
    from casegraph.resolve import resolve
    cs = [claim(k, v) for k, v in dict(gross='5000', net='2985', cas='1250', cass='500', tax='265',
                                      personal_deduction='600', pay_month='2026-03').items()]
    v = CaseView(cs, [], resolve(cs), date(2026, 4, 1))
    assert r06_gross_net(v).outcome == 'pass'
    cs = [c for c in cs if c.key != 'personal_deduction']
    assert r06_gross_net(CaseView(cs, [], resolve(cs), date(2026, 4, 1))).outcome == 'missing'


def test_signature_is_preserved_before_anonymization(signed_pdf, tmp_path, monkeypatch):
    from casegraph import store, forensics
    monkeypatch.setattr(store, 'DB_PATH', tmp_path / 'upload.db')
    path, _ = signed_pdf
    cid, _ = store.create_upload_case([('signed.pdf', path.read_bytes())], date(2026, 4, 1), anonymize=True)
    case = store.get_case(cid)
    report = forensics.analyse_case(__import__('pathlib').Path(case['docs_dir']))
    assert report['documents'][0]['judged_on'] == 'original'
    sig = report['documents'][0]['signature_check']['signatures'][0]
    assert sig['cryptographically_valid'] and sig['intact']


def test_api_includes_integrity_and_detects_stale_analysis(tmp_path, monkeypatch):
    from casegraph import store
    from casegraph.api import app
    from fastapi.testclient import TestClient
    from pathlib import Path
    monkeypatch.setattr(store, 'DB_PATH', tmp_path / 'api.db')
    # Real independent PDFs, no touches to the user's cases or original dataset.
    path = pdf(tmp_path / 'p.pdf', 'Fluturas de salariu\nBrut: 10000,00 RON\nNet: 5850,00 RON\nCAS: 2500,00\nCASS: 1000,00\nImpozit: 650,00\nDeducere personala: 0,00\nLuna: martie 2026')
    with TestClient(app) as client:
        cid, _ = store.create_upload_case([('p.pdf', path.read_bytes())], date(2026, 4, 1), anonymize=False)
        assert client.get(f'/api/cases/{cid}/forensics').json()['integrity_needs_run']
        r = client.post(f'/api/cases/{cid}/investigate', json={'use_llm': False})
        assert r.status_code == 200
        rep = client.get(f'/api/cases/{cid}/forensics').json()
        assert not rep['integrity_needs_run']
        assert rep['integrity']['documents'][0]['payroll']['checks']
        d = next(Path(store.get_case(cid)['docs_dir']).glob('*.pdf'))
        with pymupdf.open(d) as doc:
            doc.set_metadata({'title': 'Changed after saved analysis'})
            doc.saveIncr()
        rep = client.get(f'/api/cases/{cid}/forensics').json()
        assert rep['integrity_needs_run'] and rep['integrity'] is None


def test_payroll_known_family_context():
    from casegraph.romania import make_cnp
    import random
    cnp = make_cnp(random.Random(4), date(1990, 1, 1), False)
    cs = [claim(k, v) for k, v in dict(gross='5000', net='3018', cas='1250', cass='500', tax='232',
        personal_deduction='930', main_job='da', dependents='2', school_children='1', cnp=cnp, pay_month='2026-03').items()]
    rep = payroll_check(cs)
    assert rep['status'] == 'pass'
    deduction = next(c for c in rep['checks'] if c['key'] == 'personal_deduction')
    assert deduction['expected'] == '930' and deduction['status'] == 'pass'
