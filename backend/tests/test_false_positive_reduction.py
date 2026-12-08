"""Tests for Step 2: False Positive Reduction (FTD Benford 10-99, Co-Occurrence Graph, 0-100 Risk Score, Expected Patterns)."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.adapters.http_api import create_app


def _client(tmp_path: Path) -> TestClient:
    app = create_app(db_path=tmp_path / "fp_reduction.db")
    return TestClient(app)


def _sample_csv_with_ftd_and_trivial() -> str:
    rows = [
        "doc_number,posting_date,user_id,vendor_or_account,amount,currency,entry_type,description",
        # High-value manual weekend override on rare user-vendor edge (>= PM)
        "DOC-0001,2026-11-14T22:30:00,USR_ROGUE,VEND-OFFSHORE,50000.00,EUR,MANUAL,urgent override year-end plug",
        # Trivial entry (< CTT=500) that triggers sensitive keyword/weekend — should be filtered out
        "DOC-0002,2026-11-14T21:00:00,USR_CLEAN,VEND-COFFEE,120.00,EUR,MANUAL,urgent coffee receipt",
    ]
    # Add 12 clustered 49xx entries (just under €5,000 approval limit) to trigger First-Two-Digits Benford (49xx spike)
    for i in range(3, 15):
        rows.append(
            f"DOC-{i:04d},2026-11-16T10:{i:02d}:00,USR_CLEAN,VEND-RECUR,49{10 + i}.00,EUR,AUTO,Recurring license fee"
        )
    return "\n".join(rows)


def test_step2_ftd_benford_graph_composite_score_and_materiality_filter(tmp_path: Path):
    client = _client(tmp_path)
    csv_text = _sample_csv_with_ftd_and_trivial()
    resp = client.post(
        "/api/scanner/journal-entries",
        headers={"Authorization": "Bearer token-auditor"},
        json={
            "csv_content": csv_text,
            "performance_materiality": 10000.0,
            "clearly_trivial": 500.0,
        },
    )
    assert resp.status_code == 200
    data = resp.json()

    rule_ids = {f["rule_id"] for f in data["findings"]}
    assert "JET-BENFORD-FTD" in rule_ids
    assert "JET-GRAPH-RARE-EDGE" in rule_ids

    # Trivial DOC-0002 (€120 < CTT €500) must be filtered out
    assert data["trivial_filtered_count"] >= 1
    assert all(t["doc_number"] != "DOC-0002" for t in data["risk_triage"])

    # DOC-0001 (€50k >= PM, multiple rules + HBOS + graph rare edge) must rank #1 with CRITICAL composite score
    assert len(data["risk_triage"]) >= 1
    top = data["risk_triage"][0]
    assert top["doc_number"] == "DOC-0001"
    assert top["composite_score"] >= 75
    assert top["risk_tier"] == "CRITICAL"
    assert top["material"] is True


def test_step2_expected_pattern_whitelist_suppresses_and_logs_immutably(tmp_path: Path):
    client = _client(tmp_path)
    csv_text = _sample_csv_with_ftd_and_trivial()

    # 1. Mark USR_ROGUE|VEND-OFFSHORE as Expected Pattern
    add_resp = client.post(
        "/api/scanner/expected-patterns",
        headers={"Authorization": "Bearer token-auditor"},
        json={
            "pattern_type": "USER_ACCOUNT",
            "pattern_value": "USR_ROGUE|VEND-OFFSHORE",
            "reason": "Verified annual board-approved transfer",
        },
    )
    assert add_resp.status_code == 200
    pat_id = add_resp.json()["id"]

    # 2. Re-scan: DOC-0001 findings must be suppressed
    scan2 = client.post(
        "/api/scanner/journal-entries",
        headers={"Authorization": "Bearer token-auditor"},
        json={"csv_content": csv_text, "performance_materiality": 10000.0, "clearly_trivial": 500.0},
    ).json()
    assert scan2["suppressed_count"] >= 1
    assert all(t["doc_number"] != "DOC-0001" for t in scan2["risk_triage"])

    # 3. Verify whitelist action logged immutably to audit_ledger
    ledger = client.get("/api/audit/ledger", headers={"Authorization": "Bearer token-auditor"}).json()
    assert any(e["action"] == "EXPECTED_PATTERN_ADDED" for e in ledger)

    # 4. Delete pattern & confirm DOC-0001 reappears
    del_resp = client.delete(
        f"/api/scanner/expected-patterns/{pat_id}",
        headers={"Authorization": "Bearer token-auditor"},
    )
    assert del_resp.status_code == 200
    scan3 = client.post(
        "/api/scanner/journal-entries",
        headers={"Authorization": "Bearer token-auditor"},
        json={"csv_content": csv_text, "performance_materiality": 10000.0, "clearly_trivial": 500.0},
    ).json()
    assert any(t["doc_number"] == "DOC-0001" for t in scan3["risk_triage"])
