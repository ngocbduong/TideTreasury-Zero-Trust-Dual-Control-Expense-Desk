"""Tests for Step 3: Large GL Multipart File Uploads (.csv 25k rows & .xlsx Excel streaming)."""

import io
from pathlib import Path
from fastapi.testclient import TestClient

from app.adapters.http_api import create_app


def _client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=tmp_path / "large_upload.db")
    return TestClient(app)


def test_large_25k_row_gl_csv_multipart_upload(tmp_path: Path):
    client = _client(tmp_path)
    lines = ["doc_number,posting_date,user_id,vendor_or_account,amount,currency,entry_type,description"]
    # 1 anomalous entry + 24,999 normal entries = 25,000 rows (> 2MB, exceeds JSON text cap)
    lines.append("BKPF-00001,2026-11-14T23:10:00,USR_ROGUE,VEND-9999,85000.00,EUR,MANUAL,urgent override plug")
    for i in range(2, 25_001):
        amt = 1234.56 + (i % 700)
        lines.append(f"BKPF-{i:05d},2026-11-16T10:15:00,USR_BATCH,VEND-{1000 + (i % 50)},{amt:.2f},EUR,AUTO,Regular invoice")

    payload = "\n".join(lines).encode("utf-8")
    assert len(payload) > 2_000_000

    resp = client.post(
        "/api/upload/scanner/journal-entries",
        headers={"Authorization": "Bearer token-auditor"},
        files={"file": ("gl_25k_extract.csv", payload, "text/csv")},
        data={"performance_materiality": "10000", "clearly_trivial": "500", "sample_size": "10"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["filename"] == "gl_25k_extract.csv"
    assert len(body["raw_file_sha256"]) == 64
    assert body["jet_report"]["records_analyzed"] == 25_000
    assert body["jet_report"]["risk_triage"][0]["doc_number"] == "BKPF-00001"
    assert body["sampling_report"]["mus_sample"]["selected_count"] == 10


def test_xlsx_trial_balance_multipart_upload(tmp_path: Path):
    import openpyxl

    client = _client(tmp_path)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["account_code", "account_name", "category", "audit_cycle", "py_closing", "cy_opening", "cy_debit", "cy_credit", "cy_closing"])
    ws.append(["1000", "Cash and Bank", "ASSET", "Cash & Bank", 400000, 400000, 500000, 450000, 450000])
    ws.append(["4000", "Product Revenue", "REVENUE", "Revenue & AR", 2000000, 0, 0, 2500000, 2500000])
    ws.append(["5000", "Cost of Goods Sold", "COGS", "Inventory", 1200000, 0, 2450000, 0, 2450000])
    buf = io.BytesIO()
    wb.save(buf)

    resp = client.post(
        "/api/upload/planning/analytical-review",
        headers={"Authorization": "Bearer token-auditor"},
        files={"file": ("trial_balance_2026.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={"benchmark": "revenue", "pct_threshold": "15"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["records_analyzed"] == 3
    assert data["materiality"]["overall_materiality"] == 25000.0


def test_upload_rejects_unsupported_extension(tmp_path: Path):
    client = _client(tmp_path)
    resp = client.post(
        "/api/upload/scanner/sap-sod",
        headers={"Authorization": "Bearer token-auditor"},
        files={"file": ("malware.exe", b"MZ\x90\x00", "application/octet-stream")},
    )
    assert resp.status_code == 400
    assert "Unsupported file format" in resp.json()["detail"]
