"""Tests for Full-IFRS 12-Cycle Audit & Assertions Substantive Testing Engine (ISA 330 / IFRS)."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.adapters.http_api import create_app


SAMPLE_CSV = (Path(__file__).resolve().parent.parent / "samples" / "cycle_transactions_sample.csv").read_text(
    encoding="utf-8"
)


def _client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=tmp_path / "cycle_audit.db")
    return TestClient(app)


def test_full_ifrs_12_cycle_engine_covers_bs_pnl_and_cashflow(tmp_path: Path):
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

    assert data["records_analyzed"] == 31
    assert data["performance_materiality"] == 10000.0
    assert len(data["matrix"]) == 12

    rule_ids = {f["rule_id"] for f in data["findings"]}
    # Verify ALL 12 Full-IFRS cycles fired their substantive tests
    expected_rules = {
        "REV-CUTOFF-PREMATURE",
        "REV-POST-YE-REVERSAL",
        "AR-AGING-ECL",
        "AP-3WAY-VARIANCE",
        "AP-3WAY-MISSING",
        "AP-SURL-UNRECORDED",
        "CASH-YE-KITING",
        "CASH-MANUAL-ADJ",
        "CASH-OVERDRAFT-CLASS",
        "INV-NRV-WRITEDOWN",
        "INV-NEGATIVE-QTY",
        "FA-REPAIR-CAPITALIZED",
        "INTANG-RESEARCH-CAP",
        "INTANG-IMPAIRMENT",
        "IFRS16-OFF-BALANCE-LEASE",
        "PAY-DUPLICATE-IBAN",
        "IAS19-UNACCRUED-BONUS",
        "IAS37-COOKIE-JAR-REVERSAL",
        "IAS12-ETR-VARIANCE",
        "IAS12-DTA-RECOVERABILITY",
        "LOAN-CURRENT-RECLASS",
        "LOAN-RELATED-PARTY",
        "EQ-UNAPPROVED-MOVEMENT",
        "IAS23-BORROWING-CAP",
        "FX-CLOSING-RATE",
        "FX-MANUAL-OCI-MISCLASS",
        "IAS7-CF-MISCLASS",
        "IAS7-NONCASH-IN-CF",
        "IAS7-QOE-CFO-DIVERGENCE",
        "GL-TOPSIDE-CLOSING",
    }
    missing = expected_rules - rule_ids
    assert not missing, f"Missing expected IFRS rules: {missing}"

    matrix_map = {m["audit_cycle"]: m for m in data["matrix"]}
    for cyc, row in matrix_map.items():
        assert row["status"] == "FAIL", f"Expected FAIL for {cyc}, got {row['status']}"
        assert row["fs_scope"] != ""

    # Verify immutable ledger logged CYCLE_ASSERTION_AUDIT
    ledger = client.get("/api/audit/ledger", headers={"Authorization": "Bearer token-auditor"}).json()
    assert any(entry["action"] == "CYCLE_ASSERTION_AUDIT" for entry in ledger)
    verify = client.get("/api/audit/verify", headers={"Authorization": "Bearer token-auditor"}).json()
    assert verify["valid"] is True


def test_cycle_engine_filters_trivial_items_below_ctt(tmp_path: Path):
    client = _client(tmp_path)
    trivial_csv = (
        "doc_number,posting_date,account_code,account_name,audit_cycle,amount,entry_type,counterparty,description,due_date,service_date,po_ref,grn_ref,po_amount,grn_amount,bank_account,unit_cost,nrv,quantity\n"
        "FA-TINY,2026-10-01,1600,Property Plant & Equipment,Fixed & Intangible Assets,200,MANUAL,Small Vendor,Minor routine repair,,,,,,,,,,,\n"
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
    assert matrix_map["Fixed & Intangible Assets"]["status"] == "PASS"
    assert matrix_map["Revenue & AR"]["status"] == "PASS"


def test_cycle_engine_respects_selected_cycles_scope(tmp_path: Path):
    client = _client(tmp_path)
    chosen = ["Revenue & AR", "FX & Revaluation (IAS 21)"]
    resp = client.post(
        "/api/audit/cycles/analyze",
        headers={"Authorization": "Bearer token-auditor"},
        json={
            "csv_content": SAMPLE_CSV,
            "performance_materiality": 10000.0,
            "clearly_trivial": 500.0,
            "fiscal_year_end": "2026-12-31",
            "selected_cycles": chosen,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert [m["audit_cycle"] for m in data["matrix"]] == chosen
    assert all(f["audit_cycle"] in chosen for f in data["findings"])
    assert len(data["findings"]) >= 4
