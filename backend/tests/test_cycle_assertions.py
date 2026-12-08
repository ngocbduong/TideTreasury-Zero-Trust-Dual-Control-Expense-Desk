"""Tests for Step 1: Audit Cycles & Assertions Substantive Testing Engine (ISA 330 / IFRS)."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.adapters.http_api import create_app


SAMPLE_CSV = (Path(__file__).resolve().parent.parent / "samples" / "cycle_transactions_sample.csv").read_text(
    encoding="utf-8"
)


def _client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=tmp_path / "cycle_audit.db")
    return TestClient(app)


def test_cycle_assertion_engine_covers_all_7_cycles_and_builds_matrix(tmp_path: Path):
    client = _client(tmp_path)
    resp = client.post(
        "/api/audit/cycles/analyze",
        headers={"Authorization": "Bearer token-auditor"},
        json={
            "csv_content": SAMPLE_CSV,
            "performance_materiality": 10000.0,
            "clearly_trivial": 500.0,
            "fiscal_year_end": "2026-12-31",
        },
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["records_analyzed"] == 19
    assert data["performance_materiality"] == 10000.0
    assert len(data["matrix"]) == 8

    rule_ids = {f["rule_id"] for f in data["findings"]}
    # Verify all 8 cycle-specific substantive tests fired
    assert "REV-CUTOFF-PREMATURE" in rule_ids
    assert "REV-POST-YE-REVERSAL" in rule_ids
    assert "AR-AGING-ECL" in rule_ids
    assert "AP-3WAY-VARIANCE" in rule_ids
    assert "AP-3WAY-MISSING" in rule_ids
    assert "AP-SURL-UNRECORDED" in rule_ids
    assert "CASH-YE-KITING" in rule_ids
    assert "CASH-MANUAL-ADJ" in rule_ids
    assert "CASH-OVERDRAFT-CLASS" in rule_ids
    assert "INV-NRV-WRITEDOWN" in rule_ids
    assert "INV-NEGATIVE-QTY" in rule_ids
    assert "FA-REPAIR-CAPITALIZED" in rule_ids
    assert "PAY-DUPLICATE-IBAN" in rule_ids
    assert "LOAN-CURRENT-RECLASS" in rule_ids
    assert "LOAN-RELATED-PARTY" in rule_ids
    assert "EQ-UNAPPROVED-MOVEMENT" in rule_ids
    assert "GL-TOPSIDE-CLOSING" in rule_ids

    # Verify matrix rollup marks cycles with critical/material issues as FAIL
    matrix_map = {m["audit_cycle"]: m for m in data["matrix"]}
    assert matrix_map["Revenue & AR"]["status"] == "FAIL"
    assert matrix_map["Revenue & AR"]["assertion_status"]["Cut-off"] == "FAIL"
    assert matrix_map["Revenue & AR"]["assertion_status"]["Valuation"] == "FAIL"
    assert matrix_map["Purchases & AP"]["assertion_status"]["Completeness"] == "FAIL"
    assert matrix_map["Cash & Bank"]["assertion_status"]["Classification"] == "FAIL"
    assert matrix_map["Inventory"]["assertion_status"]["Valuation"] == "FAIL"
    assert matrix_map["Fixed Assets"]["assertion_status"]["Classification"] == "FAIL"
    assert matrix_map["Payroll & OpEx"]["assertion_status"]["Existence/Occurrence"] == "FAIL"
    assert matrix_map["Equity & Financing"]["status"] == "FAIL"
    assert matrix_map["Equity & Financing"]["assertion_status"]["Classification"] == "FAIL"
    assert matrix_map["GL Closing"]["status"] == "FAIL"

    # Verify immutable ledger logged CYCLE_ASSERTION_AUDIT
    ledger = client.get("/api/audit/ledger", headers={"Authorization": "Bearer token-auditor"}).json()
    assert any(entry["action"] == "CYCLE_ASSERTION_AUDIT" for entry in ledger)
    verify = client.get("/api/audit/verify", headers={"Authorization": "Bearer token-auditor"}).json()
    assert verify["valid"] is True


def test_cycle_engine_filters_trivial_items_below_ctt(tmp_path: Path):
    client = _client(tmp_path)
    trivial_csv = (
        "doc_number,posting_date,account_code,account_name,audit_cycle,amount,entry_type,counterparty,description,due_date,service_date,po_ref,grn_ref,po_amount,grn_amount,bank_account,unit_cost,nrv,quantity\n"
        "FA-TINY,2026-10-01,1600,Property Plant & Equipment,Fixed Assets,200,MANUAL,Small Vendor,Minor routine repair,,,,,,,,,,,\n"
        "AR-CLEAN,2026-12-15,1200,Accounts Receivable,Revenue & AR,15000,AUTO,Clean Customer,Current invoice,2027-01-15,,,,,,,,,"
    )
    resp = client.post(
        "/api/audit/cycles/analyze",
        headers={"Authorization": "Bearer token-auditor"},
        json={
            "csv_content": trivial_csv,
            "performance_materiality": 10000.0,
            "clearly_trivial": 500.0,
            "fiscal_year_end": "2026-12-31",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["findings_count"] == 0
    matrix_map = {m["audit_cycle"]: m for m in data["matrix"]}
    assert matrix_map["Fixed Assets"]["status"] == "PASS"
    assert matrix_map["Revenue & AR"]["status"] == "PASS"
