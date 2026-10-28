"""Card-payment details as printed by internet banking ("Detalii tranzactie"): parsed by column,
and anonymised without touching the merchant or the bank's own details."""
import pymupdf

from casegraph import anonymize
from casegraph.extract.pdf_parser import extract_document

HOLDER = "Popescu Marian Gelu"


def _card_pdf(path):
    doc = pymupdf.open()
    pg = doc.new_page(width=595, height=842)
    put = lambda x, y, t, s=9: pg.insert_text((x, y), t, fontsize=s, fontname="helv")
    put(497, 40, "Detalii tranzactie", 11)
    put(20, 75, "ING Bank N.V. Amsterdam - Sucursala Bucuresti")
    put(20, 146, f"Titular cont: {HOLDER}")
    put(346, 146, "Tip cont:")
    put(415, 146, "Cont Curent")
    put(20, 159, "Str. Florilor, Nr. 12, Sat Vladeni")
    put(346, 160, "Numar cont:")
    put(415, 160, "RO21INGB0000999901234567")
    put(20, 180, "107000, Tomsani - Sat, Prahova, Romania")
    put(346, 174, "Moneda:")
    put(415, 174, "RON")
    for x, t in ((20, "Data"), (130, "Detalii tranzactie"), (472, "Debit"), (537, "Credit")):
        put(x, 220, t, 12)
    put(20, 259, "24 septembrie 2026", 10)
    put(130, 259, "Cumparare POS", 10)
    put(482, 259, "5,99", 10)
    put(130, 272, "Data finalizarii (decontarii): 24-09-2026", 8)
    put(130, 284, "Numar card:**** 4947", 8)
    put(130, 296, "Tranzactie la:APPLE.COM/BILL  IRELAND  0812345678", 8)
    put(130, 308, "Data autorizarii:22-09-2026", 8)
    put(130, 320, "Numar autorizare:051234", 8)
    put(21, 712, "Raluca Pavel")
    put(21, 744, "Sef Serviciu Dezvoltare Produse")
    doc.save(path)


def test_card_payment_fields(tmp_path):
    p = tmp_path / "01_card.pdf"
    _card_pdf(p)
    ex = extract_document("t", p)
    c = {k.key: k.value for k in ex.claims}
    assert ex.doc_type == "payment_confirmation"
    assert c["amount"] == "5.99" and c["direction"] == "debit"
    assert c["value_date"] == "2026-09-24" and c["auth_date"] == "2026-09-22"
    assert c["transfer_type"] == "Cumparare POS" and c["card_last4"] == "4947"
    assert c["payer_name"] == HOLDER                       # the "Tip cont" cell on the same row is not part of it
    assert c["payer_iban"] == "RO21INGB0000999901234567"
    assert c["payee_name"].startswith("APPLE.COM/BILL")


def test_card_payment_anonymised(tmp_path):
    src, dst = tmp_path / "in", tmp_path / "out"
    src.mkdir()
    _card_pdf(src / "01_card.pdf")
    rep = anonymize.anonymize_case(src, dst)
    assert rep.residual == []
    txt = pymupdf.open(dst / "01_card.pdf")[0].get_text()
    for secret in ("Popescu", "Marian", "Florilor", "Vladeni", "4947", "051234", "Raluca", "Pavel", "999901234567"):
        assert secret not in txt
    assert "APPLE.COM/BILL" in txt and "ING Bank" in txt   # merchant and bank stay readable
    c = {k.key: k.value for k in extract_document("t", dst / "01_card.pdf").claims}
    assert c["amount"] == "5.99" and c["transfer_type"] == "Cumparare POS"


def test_reading_agent_classifies_and_grounds_payment_proof(tmp_path):
    """An unknown-looking proof of payment: the reading agent may type it and fill the amount,
    but only with values printed on the cited line."""
    from casegraph.extract.llm_extractor import run_agent
    from casegraph.extract.pdf_parser import Extraction
    from tests.test_llm_agent import FakeClient
    p = tmp_path / "01_card.pdf"
    _card_pdf(p)
    ex = Extraction("t", p)
    ex.doc_type = "unknown"
    n = lambda needle: next(i for i, l in enumerate(ex.lines, start=1) if needle in l.text)
    client = FakeClient([{"doc_type": "payment_confirmation", "fields": [
        {"key": "amount", "value": "5.99", "line": n("5,99")},
        {"key": "value_date", "value": "2026-09-24", "line": n("finalizarii")},
        {"key": "payer_name", "value": "Ion Inventat", "line": n("Titular")}]}])
    rep = run_agent(ex, client, max_rounds=1)
    c = {k.key: k.value for k in ex.claims}
    assert ex.doc_type == "payment_confirmation"
    assert c["amount"] == "5.99" and c["value_date"] == "2026-09-24"
    assert "payer_name" not in c and any(r.startswith("payer_name") for r in rep.rejected)      # not printed there: refused
