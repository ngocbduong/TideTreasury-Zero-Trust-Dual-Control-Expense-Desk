"""Tests for Step 4: Local Zero-LLM OCR Document Vouching Engine (ISA 500)."""

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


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
        "IBAN: NL91ABNA0417164300\n"
        "Total Amount: EUR 12.450,50\n"
    )
    resp = client.post(
        "/api/vouching/verify",
        headers={"Authorization": "Bearer token-auditor"},
        data={
            "expected_doc_number": "INV-2026-88",
            "expected_amount": "12450.50",
            "expected_date": "2026-11-15",
            "expected_iban": "NL91ABNA0417164300",
            "ocr_text_override": eu_invoice,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["verdict"] == "MATCHED"
    assert data["extracted"]["total_amount"] == 12450.50
    assert data["extracted"]["invoice_date"] == "2026-11-15"
    assert len(data["snips"]) >= 3
    assert all(s["status"] == "MATCHED" and len(s["bbox"]) == 4 for s in data["snips"])
    # The page marks the line each value was read from
    assert {s["source_text"] for s in data["snips"]} <= {line.strip() for line in eu_invoice.splitlines()}


def test_vouching_spatial_layout_parser_extracts_multi_column_total():
    from app.domain.vouching import DocumentVouchingEngine, OcrTextBox

    # Multi-column invoice where "Grand Total" label is in left column and value is in right column on same Y row
    boxes = [
        OcrTextBox(text="Invoice No: BKPF-7777", bbox=[0.05, 0.10, 0.35, 0.04], confidence=0.99),
        OcrTextBox(text="IBAN: NL91ABNA0417164300", bbox=[0.05, 0.20, 0.35, 0.04], confidence=0.99),
        OcrTextBox(text="Subtotal", bbox=[0.05, 0.40, 0.20, 0.04], confidence=0.98),
        OcrTextBox(text="EUR 10,000.00", bbox=[0.70, 0.40, 0.22, 0.04], confidence=0.98),
        OcrTextBox(text="Grand Total", bbox=[0.05, 0.50, 0.22, 0.04], confidence=0.97),
        OcrTextBox(text="EUR 11,900.00", bbox=[0.70, 0.50, 0.22, 0.04], confidence=0.82),
    ]
    engine = DocumentVouchingEngine()
    rep = engine.vouch(
        raw_text="",
        filename="scan_multi_col.png",
        ocr_engine="local-rapidocr-onnx",
        expected_doc_number="BKPF-7777",
        expected_amount=11900.00,
        expected_iban="NL91ABNA0417164300",
        boxes=boxes,
    )
    assert rep.verdict == "MATCHED"
    assert rep.extracted.total_amount == 11900.00
    assert rep.low_confidence_warning is True  # 0.82 < 0.85 triggers review badge
    amt_snips = [s for s in rep.snips if s.field_name == "AMOUNT"]
    assert len(amt_snips) == 1
    assert amt_snips[0].bbox == [0.70, 0.50, 0.22, 0.04]
    assert amt_snips[0].status == "MATCHED"


def test_batch_vouching_auto_matches_mus_samples_and_flags_missing(tmp_path: Path):
    import json

    client = _client(tmp_path)
    mus_samples = [
        {"doc_number": "BKPF-0001", "amount": 50000.0, "posting_date": "2026-11-14"},
        {"doc_number": "BKPF-0004", "amount": 8123.45, "posting_date": "2026-11-17", "iban": "NL91ABNA0417164300"},
        {"doc_number": "BKPF-0005", "amount": 910.0, "posting_date": "2026-11-17"},
        {"doc_number": "BKPF-0009", "amount": 8340.50, "posting_date": "2026-11-17"},
    ]
    inv_1 = b"Invoice No: BKPF-0001\nDate: 2026-11-14\nGrand Total: EUR 44,500.00\n"
    inv_5 = b"Invoice No: BKPF-0005\nDate: 2026-11-17\nIBAN: NL91ABNA0417164300\nGrand Total: EUR 910.00\n"
    inv_4 = b"Invoice No: BKPF-0004\nDate: 2026-11-17\nIBAN: NL91ABNA0417164300\nGrand Total: EUR 8,123.45\n"

    resp = client.post(
        "/api/vouching/batch",
        headers={"Authorization": "Bearer token-auditor"},
        data={"mus_samples_json": json.dumps(mus_samples)},
        files=[
            ("files", ("inv_bkpf_0001.txt", inv_1, "text/plain")),
            ("files", ("inv_bkpf_0004.txt", inv_4, "text/plain")),
            ("files", ("inv_bkpf_0005.txt", inv_5, "text/plain")),
        ],
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_samples"] == 4
    assert data["matched_count"] == 1
    assert data["mismatch_count"] == 1
    assert data["needs_review_count"] == 1
    assert data["missing_support_count"] == 1

    verdicts = {r["expected_doc_number"]: r["verdict"] for r in data["results"]}
    assert verdicts["BKPF-0004"] == "MATCHED"
    assert verdicts["BKPF-0005"] == "NEEDS_REVIEW"  # The books have no IBAN
    assert verdicts["BKPF-0001"] == "MISMATCH"
    assert verdicts["BKPF-0009"] == "MISSING_SUPPORT"

    ledger = client.get("/api/audit/ledger", headers={"Authorization": "Bearer token-auditor"}).json()
    assert any(e["action"] == "BATCH_DOCUMENT_VOUCHING" for e in ledger)


def _vouch_iban(invoice_iban_line: str, expected_iban):
    from app.domain.vouching import DocumentVouchingEngine

    return DocumentVouchingEngine().vouch(
        raw_text=f"Invoice No: BKPF-0004\nDate: 2026-11-17\n{invoice_iban_line}Grand Total: EUR 8,123.45\n",
        filename="inv.txt",
        ocr_engine="direct-text",
        expected_doc_number="BKPF-0004",
        expected_amount=8123.45,
        expected_date="2026-11-17",
        expected_iban=expected_iban,
    )


def test_iban_is_reported_as_not_checked_when_one_side_is_missing():
    iban = "NL91ABNA0417164300"

    no_booked_iban = _vouch_iban(f"IBAN: {iban}\n", None)
    assert no_booked_iban.unchecked_fields == ["IBAN"]
    assert no_booked_iban.verdict == "NEEDS_REVIEW"
    assert {s.field_name: s.status for s in no_booked_iban.snips}["IBAN"] == "NOT_CHECKED"

    no_invoice_iban = _vouch_iban("", iban)
    assert no_invoice_iban.unchecked_fields == ["IBAN"]
    assert no_invoice_iban.verdict == "NEEDS_REVIEW"

    compared = _vouch_iban(f"IBAN: {iban}\n", iban)
    assert compared.unchecked_fields == []
    assert compared.verdict == "MATCHED"
    assert {s.field_name: s.status for s in compared.snips}["IBAN"] == "MATCHED"
