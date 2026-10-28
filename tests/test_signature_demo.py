import importlib.util
import json
from pathlib import Path

import pymupdf

from casegraph.config import ROOT
from casegraph.pdf_authenticity import signatures

spec = importlib.util.spec_from_file_location('setup_signature_demo', ROOT / 'scripts/setup_signature_demo.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def test_demo_is_real_crypto_local_and_idempotent(tmp_path, monkeypatch):
    summary = module.build(ROOT / 'data/synthetic/dev/s01-00-m', tmp_path / 'demo')
    root = tmp_path / 'demo/demo-root.pem'
    monkeypatch.setenv('CASEGRAPH_SIGNATURE_TRUST_ROOTS', str(root))
    expected = {'demo-sig-valid': 'trusted', 'demo-sig-modificat': 'invalid', 'demo-sig-necunoscut': 'untrusted'}
    for cid, status in expected.items():
        path = tmp_path / 'demo' / cid / 'docs/04_payslip.pdf'
        sig = signatures(path)['signatures'][0]
        assert sig['status'] == status and sig['demo']
        with pymupdf.open(path) as doc:
            text = doc[0].get_text()
        assert ('9.792,00' if status == 'invalid' else '8.792,00') in text
    assert module.build(ROOT / 'data/synthetic/dev/s01-00-m', tmp_path / 'demo') == summary
    assert not list((tmp_path / 'demo').rglob('*.key'))
    assert b'PRIVATE KEY' not in root.read_bytes()
    assert json.loads((tmp_path / 'demo/demo-sig-valid/case.json').read_text())['family'] == 'demo_signature'


def test_configure_preserves_existing_roots_and_settings(tmp_path):
    env = tmp_path / '.env'
    env.write_text('SOME_SETTING=keep\nCASEGRAPH_SIGNATURE_TRUST_ROOTS=/approved/root.pem\n')
    root = tmp_path / 'demo-root.pem'
    module.configure(root, env)
    first = env.read_text()
    assert 'SOME_SETTING=keep' in first and '/approved/root.pem:' + str(root) in first
    module.configure(root, env)
    assert env.read_text() == first
