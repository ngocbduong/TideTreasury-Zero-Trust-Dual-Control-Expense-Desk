"""Tests for Detective ERP/SAP Audit Scanner (SAP SoD, JET, Benford's Law & Immutable Ledger binding)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.adapters.http_api import create_app

SAMPLES = Path(__file__).resolve().parent.parent / "samples"


def test_sap_sod_scanner_detects_conflicts_and_logs_to_immutable_ledger(tmp_path: Path):
    app = create_app(db_path=tmp_path / "scan.db")
    tc = TestClient(app)
    csv_text = (SAMPLES / "sap_user_tcodes.csv").read_text(encoding="utf-8")

    r = tc.post(
        "/api/scanner/sap-sod",
        headers={"Authorization": "Bearer token-auditor"},
        json={"csv_content": csv_text},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["records_analyzed"] == 8
    assert data["findings_count"] == 3  # XK01+F110, ME21N+MIRO, SU01+F110
    assert data["critical_count"] == 2
    assert data["high_count"] == 1
    assert len(data["input_sha256"]) == 64

    # Verify scan evidence was recorded in immutable audit ledger
    v = tc.get("/api/audit/verify", headers={"Authorization": "Bearer token-auditor"}).json()
    assert v["valid"] is True
    assert v["total_entries"] == 1


def test_journal_entry_scanner_detects_weekend_round_split_and_benford(tmp_path: Path):
    app = create_app(db_path=tmp_path / "jet.db")
    tc = TestClient(app)
    csv_text = (SAMPLES / "sap_bkpf_bseg.csv").read_text(encoding="utf-8")

    r = tc.post(
        "/api/scanner/journal-entries",
        headers={"Authorization": "Bearer token-auditor"},
        json={"csv_content": csv_text},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["records_analyzed"] == 17
    rule_ids = {f["rule_id"] for f in data["findings"]}
    assert "JET-DUP-DOC" in rule_ids
    assert "JET-SEQ-GAP" in rule_ids
    assert "JET-SENSITIVE-KEYWORD" in rule_ids
    assert "JET-WEEKEND-OFFHOURS" in rule_ids
    assert "JET-ROUND-NUMBER" in rule_ids
    assert "JET-SPLIT-PAYOUT" in rule_ids
    assert "JET-BENFORD-ANOMALY" in rule_ids
    assert "JET-ML-HBOS" in rule_ids

    # Verify adversarial prompt-injection text in BKPF-0001 still got flagged deterministically
    kw = [f for f in data["findings"] if f["rule_id"] == "JET-SENSITIVE-KEYWORD"]
    assert any(f["target_id"] == "BKPF-0001" and "override" in f["details"]["keywords"] for f in kw)

    # Verify HBOS ML anomaly finding provides full per-feature explainability
    hbos = [f for f in data["findings"] if f["rule_id"] == "JET-ML-HBOS" and f["target_id"] == "BKPF-0001"]
    assert len(hbos) == 1
    assert hbos[0]["details"]["hbos_score"] >= 4.2

    # Verify Benford reports both Nigrini MAD and Chi-square
    benford = [f for f in data["findings"] if f["rule_id"] == "JET-BENFORD-ANOMALY"]
    assert len(benford) == 1 and benford[0]["details"]["chi_square"] > 15.507

    # Verify ledger integrity
    v = tc.get("/api/audit/verify", headers={"Authorization": "Bearer token-auditor"}).json()
    assert v["valid"] is True
    assert v["total_entries"] == 1


def test_classic_audit_statistics_mus_stratification_and_iqr_zscore(tmp_path: Path):
    app = create_app(db_path=tmp_path / "stats.db")
    tc = TestClient(app)
    csv_text = (SAMPLES / "sap_bkpf_bseg.csv").read_text(encoding="utf-8")

    r = tc.post(
        "/api/scanner/audit-sampling",
        headers={"Authorization": "Bearer token-auditor"},
        json={"csv_content": csv_text, "sample_size": 5, "seed": 42},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["records_analyzed"] == 17
    assert len(data["strata"]) == 4
    assert sum(s["count"] for s in data["strata"]) == 17
    # High-value 50,000 EUR doc BKPF-0001 must be selected by MUS (amount > sampling interval)
    selected_ids = {d["doc_number"] for d in data["mus_sample"]["selected_docs"]}
    assert "BKPF-0001" in selected_ids
    # BKPF-0001 (50,000 EUR) must be flagged as statistical outlier (IQR + Z-Score)
    outlier_ids = {o["doc_number"] for o in data["outliers"]}
    assert "BKPF-0001" in outlier_ids

