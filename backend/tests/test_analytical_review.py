"""Tests for Step 0: Planning & Preliminary Analytical Review (ISA 315 / ISA 320 / ISA 520)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.adapters.http_api import create_app

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def test_analytical_review_computes_materiality_flux_ratios_and_scoping(tmp_path: Path):
    app = create_app(db_path=tmp_path / "planning.db")
    tc = TestClient(app)
    csv_text = (SAMPLES / "trial_balance_cy_py.csv").read_text(encoding="utf-8")

    r = tc.post(
        "/api/planning/analytical-review",
        headers={"Authorization": "Bearer token-auditor"},
        json={"csv_content": csv_text, "benchmark": "revenue", "pct_threshold": 15.0},
    )
    assert r.status_code == 200
    data = r.json()

    # 1. TB Integrity Check
    assert data["records_analyzed"] == 11
    assert data["integrity"]["balanced_debits_credits"] is True
    assert data["integrity"]["rollforward_clean"] is True

    # 2. ISA 320 Materiality (1% of 2,625,000 Revenue = 26,250 OM; 70% PM = 18,375; 5% CTT = 1,312.5)
    mat = data["materiality"]
    assert mat["overall_materiality"] == 26250.0
    assert mat["performance_materiality"] == 18375.0
    assert mat["clearly_trivial"] == 1312.5

    # 3. Flux / Variance Analysis flags Accounts Receivable (+65.8%), Inventory (+48.3%), Revenue (+25.0%), Marketing (+250%)
    sig_codes = {f["account_code"] for f in data["flux_analysis"] if f["significant"]}
    assert {"1200", "1400", "4000", "6200"}.issubset(sig_codes)

    # 4. Financial Ratios detect DSO jump (+21.6 days) and DIO jump (+28.5 days)
    ratios = {x["ratio_name"]: x for x in data["ratios"]}
    assert ratios["Days Sales Outstanding (DSO)"]["flagged"] is True
    assert ratios["Days Inventory Outstanding (DIO)"]["flagged"] is True

    # 5. Audit Scoping marks Revenue & AR and Inventory as HIGH risk with target assertions
    scoping = {s["audit_cycle"]: s for s in data["scoping"]}
    assert scoping["Revenue & AR"]["risk_level"] == "HIGH"
    assert "Cut-off" in scoping["Revenue & AR"]["target_assertions"]
    assert scoping["Inventory"]["risk_level"] == "HIGH"

    # 6. Immutable Audit Ledger recorded the planning run
    v = tc.get("/api/audit/verify", headers={"Authorization": "Bearer token-auditor"}).json()
    assert v["valid"] is True
    assert v["total_entries"] == 1


def test_analytical_review_flags_rollforward_and_unbalanced_tb(tmp_path: Path):
    app = create_app(db_path=tmp_path / "bad_tb.db")
    tc = TestClient(app)
    bad_csv = (
        "account_code,account_name,category,audit_cycle,py_closing,cy_opening,cy_debit,cy_credit,cy_closing\n"
        "1000,Cash and Bank,ASSET,Cash & Bank,100000,95000,50000,40000,105000\n"
        "4000,Product Revenue,REVENUE,Revenue & AR,200000,0,0,250000,250000\n"
    )
    r = tc.post(
        "/api/planning/analytical-review",
        headers={"Authorization": "Bearer token-auditor"},
        json={"csv_content": bad_csv, "benchmark": "revenue"},
    )
    assert r.status_code == 200
    integ = r.json()["integrity"]
    assert integ["balanced_debits_credits"] is False
    assert integ["rollforward_clean"] is False
    assert integ["rollforward_mismatches"][0]["account_code"] == "1000"
