"""Local PDF signatures and QR checks. No URL in a document is ever fetched.

Trust anchors are supplied by the operator, never taken from the uploaded PDF.
Cryptographic integrity, certificate trust and later revisions are separate facts.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pymupdf
from casegraph.romania import fold


def trust_files() -> list[Path]:
    return [Path(p).expanduser() for p in os.getenv('CASEGRAPH_SIGNATURE_TRUST_ROOTS', '').split(os.pathsep) if p]


def cache_context() -> str:
    h = hashlib.sha256()
    for p in trust_files():
        h.update(str(p).encode())
        h.update(p.read_bytes() if p.is_file() else b'missing')
    return date.today().isoformat() + '-' + h.hexdigest()[:12]


def signatures(path: Path) -> dict:
    try:
        from pyhanko.pdf_utils.reader import PdfFileReader
        from pyhanko.sign.validation import validate_pdf_signature
        from pyhanko.keys import load_certs_from_pemder
        from pyhanko_certvalidator import ValidationContext
    except ImportError:
        return {'status': 'unavailable', 'signatures': [], 'detail': 'Biblioteca pyHanko nu este instalată; semnătura nu a fost verificată.'}
    try:
        roots = list(load_certs_from_pemder([str(p) for p in trust_files()])) if trust_files() else []
        with path.open('rb') as stream:
            reader = PdfFileReader(stream)
            out = []
            for sig in reader.embedded_regular_signatures:
                try:
                    status = validate_pdf_signature(sig, signer_validation_context=ValidationContext(
                        trust_roots=roots, allow_fetching=False, revocation_mode='soft-fail'))
                    coverage = status.coverage.name if status.coverage is not None else 'UNCLEAR'
                    modification = status.modification_level.name if status.modification_level is not None else 'UNKNOWN'
                    integrity = bool(status.intact and status.valid)
                    suspicious = modification == 'OTHER' or status.docmdp_ok is False
                    out.append({'field': sig.field_name, 'signer': status.signing_cert.subject.human_friendly,
                        'issuer': status.signing_cert.issuer.human_friendly,
                        'demo': status.signing_cert.subject.native.get('organization_name') == 'CaseGraph DEMO - FICTIV',
                        'certificate_sha256': hashlib.sha256(status.signing_cert.dump()).hexdigest(),
                        'intact': bool(status.intact), 'cryptographically_valid': bool(status.valid),
                        'trusted': bool(status.trusted), 'coverage': coverage, 'modification': modification,
                        'modified_after_signing': coverage == 'ENTIRE_REVISION',
                        'status': 'invalid' if not integrity or suspicious else 'trusted' if status.trusted else 'untrusted',
                        'revocation': 'not_checked_online',
                        'detail': 'Revocarea nu este confirmată online. Încrederea depinde de certificatele configurate de administrator.'})
                except Exception as exc:
                    out.append({'field': sig.field_name, 'status': 'error', 'detail': f'Semnătura nu a putut fi verificată ({type(exc).__name__}).'})
            return {'status': 'signed' if out else 'unsigned', 'signatures': out,
                    'detail': 'Verificare locală; nu reprezintă validare calificată eIDAS. Absența semnăturii nu indică un fals.'}
    except Exception as exc:
        return {'status': 'error', 'signatures': [], 'detail': f'Verificare indisponibilă ({type(exc).__name__}); nu se poate confirma integritatea.'}


# Only explicitly labelled values are compared. An opaque URL/token is a reference, not a proof.
QR_KEYS = {'cnp': 'cnp', 'iban': 'iban', 'net': 'net', 'gross': 'gross', 'brut': 'gross',
           'verification_code': 'verification_code', 'cod_verificare': 'verification_code', 'cod': 'verification_code'}
LABELS = {'cnp': r'cnp', 'iban': r'iban', 'net': r'(?:salariu\s+)?net',
          'gross': r'(?:salariu\s+)?brut', 'verification_code': r'cod(?:\s+de)?\s+verificare'}


def compare_qr(payload: str, text: str) -> list[dict]:
    from casegraph.extract.values import parse_money
    try:
        obj = json.loads(payload)
        data = obj if isinstance(obj, dict) else {}
    except (ValueError, TypeError):
        data = {k: vs[0] for k, vs in parse_qs(urlsplit(payload).query).items() if len(vs) == 1} if len(payload) <= 8192 else {}
    comparisons = []
    flat = text
    for key, value in data.items():
        kind = QR_KEYS.get(str(key).lower())
        if not kind or not isinstance(value, (str, int, float)):
            continue
        pat = r'([A-Z0-9 ]{15,40})' if kind == 'iban' else r'(\d{13})' if kind == 'cnp' else r'([^\n:]+)'
        printed = re.findall(r'\b' + LABELS[kind] + r'\s*[:=]?\s*' + pat, flat, re.I)
        if not printed:
            continue
        def norm(v):
            if kind in ('net', 'gross'):
                return parse_money(str(v))
            compact = re.sub(r'\s+', '', str(v)).strip()
            return compact if kind == 'verification_code' else compact.upper()
        qr = norm(value)
        vals = [norm(v) for v in printed]
        vals = [v for v in vals if v is not None]
        if qr is not None and vals:
            comparisons.append({'key': kind, 'qr': str(qr), 'printed': [str(v) for v in vals],
                                'status': 'match' if qr in vals else 'mismatch'})
    return comparisons


def qr_codes(path: Path) -> dict:
    try:
        import zxingcpp
        from PIL import Image
    except ImportError:
        return {'status': 'unavailable', 'codes': [], 'detail': 'Cititorul QR zxing-cpp nu este instalat.'}
    codes, seen, verification_codes = [], set(), []
    try:
        with pymupdf.open(path) as doc:
            text = '\n'.join(p.get_text() for p in doc)
            for pno, p in enumerate(doc, 1):
                for match in re.finditer(r'cod(?:\s+de)?\s+verificare\s*[:=]?\s*([A-Z0-9][A-Z0-9_-]{3,80})', p.get_text(), re.I):
                    verification_codes.append({'page': pno, 'code': match.group(1), 'status': 'reference_only'})
            for pno, page in enumerate(doc, 1):
                # Bound raster dimensions even for PDFs with very large page rectangles.
                scale = min(2.5, 2400 / max(page.rect.width, page.rect.height, 1))
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csRGB, alpha=False)
                img = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
                for code in zxingcpp.read_barcodes(img, formats=zxingcpp.BarcodeFormat.QRCode):
                    payload = code.text[:8192]
                    if (pno, payload) in seen:
                        continue
                    seen.add((pno, payload))
                    pts = [code.position.top_left, code.position.top_right, code.position.bottom_left, code.position.bottom_right]
                    bbox = [min(p.x for p in pts) / scale, min(p.y for p in pts) / scale,
                            max(p.x for p in pts) / scale, max(p.y for p in pts) / scale]
                    comparisons = compare_qr(payload, text)
                    codes.append({'page': pno, 'bbox': [round(v, 1) for v in bbox], 'payload': payload,
                                  'comparisons': comparisons, 'status': 'mismatch' if any(c['status'] == 'mismatch' for c in comparisons)
                                  else 'match' if comparisons else 'reference_only'})
        return {'status': 'found' if codes else 'not_found', 'codes': codes, 'verification_codes': verification_codes,
                'detail': 'Conținutul QR este comparat local cu valorile etichetate din PDF. Linkurile și codurile opace nu confirmă emitentul; nu sunt accesate automat.'}
    except Exception as exc:
        return {'status': 'error', 'codes': [], 'detail': f'Citire QR incompletă ({type(exc).__name__}).'}


def inspect(path: Path) -> dict:
    return {'signature_check': signatures(path), 'qr_check': qr_codes(path)}
