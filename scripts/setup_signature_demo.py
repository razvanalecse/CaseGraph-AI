"""Build a free, offline signature demo from an existing fictitious case.

No private key is written to disk. Only the public DEMO root is trusted by the
local app; no system/browser certificate store is modified.
"""
from __future__ import annotations

import argparse
import io
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
import shutil
import tempfile

import pymupdf
from asn1crypto import keys, x509 as asn1x509
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko.sign import signers
from pyhanko_certvalidator.registry import SimpleCertificateStore

from casegraph.config import ROOT

CASE_IDS = ('demo-sig-valid', 'demo-sig-modificat', 'demo-sig-necunoscut')


def authority(name):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name),
                         x509.NameAttribute(NameOID.ORGANIZATION_NAME, 'CaseGraph DEMO - FICTIV')])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=1), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=False, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True,
                encipher_only=None, decipher_only=None), critical=True).sign(key, hashes.SHA256()))
    return key, cert


def signer(ca_key, ca_cert):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'NOVA AGRO SERV SRL - DEMO'),
                        x509.NameAttribute(NameOID.ORGANIZATION_NAME, 'CaseGraph DEMO - FICTIV')])
    now = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(ca_cert.subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
            .not_valid_after(now + timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.KeyUsage(digital_signature=True, content_commitment=True, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=False, crl_sign=False,
                encipher_only=None, decipher_only=None), critical=True).sign(ca_key, hashes.SHA256()))
    registry = SimpleCertificateStore()
    registry.register(asn1x509.Certificate.load(ca_cert.public_bytes(serialization.Encoding.DER)))
    return signers.SimpleSigner(signing_cert=asn1x509.Certificate.load(cert.public_bytes(serialization.Encoding.DER)),
        signing_key=keys.PrivateKeyInfo.load(key.private_bytes(serialization.Encoding.DER,
            serialization.PrivateFormat.PKCS8, serialization.NoEncryption())), cert_registry=registry)


def build(base: Path, destination: Path) -> dict:
    root_path = destination / 'demo-root.pem'
    summary_path = destination / 'demo.json'
    if summary_path.is_file():
        summary = json.loads(summary_path.read_text())
        if root_path.is_file() and all((destination / c / 'case.json').is_file() for c in CASE_IDS):
            return summary
        raise ValueError('Demo existent incomplet; folosește un director nou, pentru a păstra certificatele deja folosite.')
    destination.mkdir(parents=True, exist_ok=True)
    ca_key, ca_cert = authority('CaseGraph DEMO CA - NUMAI DATE FICTIVE')
    unknown_key, unknown_cert = authority('CaseGraph DEMO CA NECUNOSCUTA')
    trusted_signer, unknown_signer = signer(ca_key, ca_cert), signer(unknown_key, unknown_cert)
    manifest = json.loads((base / 'case.json').read_text())
    with tempfile.TemporaryDirectory() as tmp:
        readable = Path(tmp) / 'unsigned.pdf'
        with pymupdf.open(base / 'docs/04_payslip.pdf') as pdf:
            # Keep content uncompressed so the altered example changes the signed bytes,
            # rather than merely adding a visible annotation after signing.
            for page in pdf:
                for xref in page.get_contents():
                    pdf.update_stream(xref, pdf.xref_stream(xref), compress=False)
            pdf.save(readable, deflate=False)
        def signed(who):
            output = io.BytesIO()
            with readable.open('rb') as stream:
                signers.sign_pdf(IncrementalPdfFileWriter(stream),
                    signers.PdfSignatureMetadata(field_name='Semnatura_DEMO', reason='Demonstratie locala, document fictiv'),
                    signer=who, output=output)
            return output.getvalue()
        valid = signed(trusted_signer)
        needle, replacement = b'8.792,00', b'9.792,00'
        if needle not in valid:
            raise ValueError('Fluturașul de bază s-a schimbat; valoarea pentru demonstrație trebuie actualizată.')
        tampered = valid.replace(needle, replacement, 1)
        contents = (valid, tampered, signed(unknown_signer))
        descriptions = ('DEMO semnătură: document integru, certificat de test de încredere.',
                        'DEMO semnătură: net schimbat de la 8.792 la 9.792 lei după semnare.',
                        'DEMO semnătură: document integru, autoritate de test necunoscută.')
        for cid, data, description in zip(CASE_IDS, contents, descriptions):
            folder = destination / cid
            shutil.copytree(base / 'docs', folder / 'docs')
            (folder / 'docs/04_payslip.pdf').write_bytes(data)
            (folder / 'case.json').write_text(json.dumps({**manifest, 'case_id': cid,
                'family': 'demo_signature', 'description': description}, ensure_ascii=False, indent=2))
    root_path.write_bytes(ca_cert.public_bytes(serialization.Encoding.PEM))
    summary = {'root_sha256': ca_cert.fingerprint(hashes.SHA256()).hex(), 'cases': list(CASE_IDS),
               'created_at': datetime.now(timezone.utc).isoformat(),
               'notice': 'Certificate generate local exclusiv pentru documente fictive; fără valoare de încredere pentru bănci sau ANAF.'}
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def configure(root_path: Path, env_path: Path):
    text = env_path.read_text() if env_path.exists() else ''
    key = 'CASEGRAPH_SIGNATURE_TRUST_ROOTS'
    lines, found = text.splitlines(), False
    for i, line in enumerate(lines):
        if line.startswith(key + '='):
            existing = line.split('=', 1)[1].strip().strip('"').strip("'")
            paths = existing.split(os.pathsep) if existing else []
            if str(root_path) not in paths:
                paths.append(str(root_path))
            lines[i] = key + '=' + os.pathsep.join(paths)
            found = True
            break
    if not found:
        lines.extend(['', '# DEMO local: autoritate fictivă, fără costuri.', key + '=' + str(root_path)])
    env_path.write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--configure', action='store_true', help='Adaugă rădăcina DEMO în .env local; nu modifică certificatele sistemului.')
    args = parser.parse_args()
    dest = ROOT / 'data/synthetic/signature_demo'
    summary = build(ROOT / 'data/synthetic/dev/s01-00-m', dest)
    if args.configure:
        configure(dest / 'demo-root.pem', ROOT / '.env')
    print(json.dumps(summary, ensure_ascii=False, indent=2))
