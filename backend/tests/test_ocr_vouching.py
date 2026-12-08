"""Tests for Step 4: Local Zero-LLM OCR Document Vouching Engine (ISA 500)."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.adapters.http_api import create_app


def _client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=tmp_path / "vouching.db")
    return TestClient(app)


def test_vouching_clean_matching_invoice_and_immutable_ledger(tmp_path: Path):
    client = _client(tmp_path)
    invoice_txt = (
        "COMMERCIAL INVOICE\n"
        "Invoice No: BKPF-0004\n"
        "Date: 2026-11-17\n"
        "Vendor IBAN: NL91ABNA0417164300\n"
        "Grand Total: EUR 8,123.45\n"
    ).encode("utf-8")

    resp = client.post(
        "/api/vouching/verify",
        headers={"Authorization": "Bearer token-auditor"},
        files={"file": ("inv_bkpf_0004.txt", invoice_txt, "text/plain")},
        data={
            "expected_doc_number": "BKPF-0004",
            "expected_amount": "8123.45",
            "expected_date": "2026-11-17",
            "expected_iban": "NL91ABNA0417164300",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verdict"] == "MATCHED"
    assert data["mismatches"] == []
    assert data["extracted"]["total_amount"] == 8123.45
    assert data["extracted"]["iban"] == "NL91ABNA0417164300"

    ledger = client.get("/api/audit/ledger", headers={"Authorization": "Bearer token-auditor"}).json()
    assert any(e["action"] == "DOCUMENT_VOUCHING_OCR" for e in ledger)


def test_vouching_detects_amount_iban_and_cutoff_date_mismatches(tmp_path: Path):
    client = _client(tmp_path)
    tampered_invoice = (
        "INVOICE\n"
        "Invoice No: BKPF-0001\n"
        "Invoice Date: 03/01/2027\n"
        "Pay to IBAN: CY17002001280000001200527600\n"
        "Total Due: €44,500.00\n"
    )
    resp = client.post(
        "/api/vouching/verify",
        headers={"Authorization": "Bearer token-auditor"},
        data={
            "expected_doc_number": "BKPF-0001",
            "expected_amount": "50000.00",
            "expected_date": "2026-12-30",
            "expected_iban": "NL91ABNA0417164300",
            "ocr_text_override": tampered_invoice,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verdict"] == "MISMATCH"
    rules = {m["rule_id"] for m in data["mismatches"]}
    assert "DOC-MISMATCH-AMOUNT" in rules
    assert "DOC-MISMATCH-IBAN" in rules
    assert "DOC-MISMATCH-DATE" in rules


def test_vouching_parses_european_number_format_accurately(tmp_path: Path):
    client = _client(tmp_path)
    eu_invoice = (
        "Invoice Number: INV-2026-88\n"
        "Date: 15.11.2026\n"
        "Total Amount: EUR 12.450,50\n"
    )
    resp = client.post(
        "/api/vouching/verify",
        headers={"Authorization": "Bearer token-auditor"},
        data={
            "expected_doc_number": "INV-2026-88",
            "expected_amount": "12450.50",
            "expected_date": "2026-11-15",
            "ocr_text_override": eu_invoice,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verdict"] == "MATCHED"
    assert data["extracted"]["total_amount"] == 12450.50
    assert data["extracted"]["invoice_date"] == "2026-11-15"
