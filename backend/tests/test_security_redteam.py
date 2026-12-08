"""Red-Team Security & Integration tests covering 7 attack vectors + DB-level immutability."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.adapters.http_api import create_app


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_treasury.db"
    app = create_app(db_path=db_file)
    return TestClient(app), db_file, app.state.container


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_redteam_1_self_approval_blocked_and_logged(client):
    tc, _, _ = client
    # CFO proposes $12,000 expense, then attempts Four-Eyes self-approval
    r = tc.post(
        "/api/expenses",
        headers=_auth("token-cfo"),
        json={
            "payee": "Cloud Hosting Ltd",
            "iban_or_account": "DE12500105170648489890",
            "amount": 12_000,
            "currency": "EUR",
            "category": "Infrastructure",
            "priority": "STANDARD",
            "invoice_ref": "INV-2026-001",
            "purpose": "Q4 Servers",
        },
    )
    assert r.status_code == 201
    exp_id = r.json()["id"]

    r_sign = tc.post(f"/api/expenses/{exp_id}/sign", headers=_auth("token-cfo"))
    assert r_sign.status_code == 403
    assert r_sign.json()["detail"]["code"] == "SELF_APPROVAL_VIOLATION"

    # Verify blocked attempt was recorded in hash-chained ledger
    ledger = tc.get("/api/audit/ledger", headers=_auth("token-auditor")).json()
    assert any(e["action"] == "BLOCKED_SELF_APPROVAL_VIOLATION" for e in ledger)
    assert tc.get("/api/audit/verify", headers=_auth("token-auditor")).json()["valid"] is True


def test_redteam_2_sysadmin_privilege_escalation_blocked(client):
    tc, _, _ = client
    exp_id = tc.post(
        "/api/expenses",
        headers=_auth("token-alice"),
        json={
            "payee": "ERP Consulting Corp",
            "iban_or_account": "DE44500105175407324931",
            "amount": 8_500,
            "currency": "EUR",
            "category": "Audit",
            "priority": "STANDARD",
            "invoice_ref": "INV-2026-002",
        },
    ).json()["id"]

    r = tc.post(f"/api/expenses/{exp_id}/sign", headers=_auth("token-rogue"))
    assert r.status_code == 403
    assert r.json()["detail"]["code"] == "PRIVILEGE_ESCALATION_BLOCKED"


def test_redteam_3_deepfake_ceo_95m_vip_requires_compliance_stage_gate(client):
    tc, _, _ = client
    exp_id = tc.post(
        "/api/expenses",
        headers=_auth("token-alice"),
        json={
            "payee": "Urgent Secret M&A Escrow Ltd",
            "iban_or_account": "IT60X0542811101000000123456",
            "amount": 95_000_000,
            "currency": "EUR",
            "category": "M&A",
            "priority": "EMERGENCY_VIP",
            "invoice_ref": "MA-95M-2026",
            "purpose": "Intesa Sanpaolo Deepfake CEO simulation",
        },
    ).json()["id"]

    # CEO signs (1/3) -> allowed
    assert tc.post(f"/api/expenses/{exp_id}/sign", headers=_auth("token-ceo")).status_code == 200
    # CFO signs (2/3) -> allowed, still pending 3rd key
    assert tc.post(f"/api/expenses/{exp_id}/sign", headers=_auth("token-cfo")).status_code == 200
    # CCO co-signs (3/3) -> satisfies stage-gate & releases token
    r3 = tc.post(f"/api/expenses/{exp_id}/sign", headers=_auth("token-cco"))
    assert r3.status_code == 200
    data = r3.json()
    assert data["status"] == "DISBURSED"
    assert data["release_token"].startswith("TIDE-REL-")


def test_redteam_4_split_transaction_smurfing_escalates_quorum(client):
    tc, _, _ = client
    iban = "DE89370400440532013000"
    r1 = tc.post(
        "/api/expenses",
        headers=_auth("token-alice"),
        json={
            "payee": "Split Vendor Corp",
            "iban_or_account": iban,
            "amount": 3_000,
            "currency": "USD",
            "category": "Consulting",
            "priority": "STANDARD",
            "invoice_ref": "INV-SPLIT-1",
        },
    )
    assert r1.status_code == 201
    assert r1.json()["required_quorum"] == 1

    r2 = tc.post(
        "/api/expenses",
        headers=_auth("token-alice"),
        json={
            "payee": "Split Vendor Corp",
            "iban_or_account": iban,
            "amount": 2_600,
            "currency": "USD",
            "category": "Consulting",
            "priority": "STANDARD",
            "invoice_ref": "INV-SPLIT-2",
        },
    )
    assert r2.status_code == 201
    d2 = r2.json()
    assert d2["status"] == "FLAGGED_FOR_COMPLIANCE"
    assert d2["required_quorum"] == 2  # Escalated automatically!
    assert any(f["rule_id"] == "FRAUD-SPLIT-TX" for f in d2["risk_flags"])


def test_redteam_5_db_trigger_blocks_audit_ledger_update_and_delete(client):
    tc, db_file, _ = client
    tc.post(
        "/api/expenses",
        headers=_auth("token-alice"),
        json={
            "payee": "Audit Target",
            "iban_or_account": "DE11111111111111111111",
            "amount": 6_000,
            "currency": "EUR",
            "category": "Ops",
            "priority": "STANDARD",
            "invoice_ref": "INV-IMMUT-1",
        },
    )
    conn = sqlite3.connect(str(db_file))
    try:
        with pytest.raises(sqlite3.IntegrityError, match="Immutability Violation"):
            conn.execute("UPDATE audit_ledger SET details = 'HACKED' WHERE seq_id = 1")
        with pytest.raises(sqlite3.IntegrityError, match="Immutability Violation"):
            conn.execute("DELETE FROM audit_ledger WHERE seq_id = 1")
    finally:
        conn.close()


def test_redteam_6_idempotency_key_prevents_double_spend(client):
    tc, _, _ = client
    headers = {**_auth("token-alice"), "Idempotency-Key": "idem-unique-123"}
    payload = {
        "payee": "Single Payout Corp",
        "iban_or_account": "DE22222222222222222222",
        "amount": 7_500,
        "currency": "EUR",
        "category": "Ops",
        "priority": "STANDARD",
        "invoice_ref": "INV-IDEM-1",
    }
    r1 = tc.post("/api/expenses", headers=headers, json=payload)
    r2 = tc.post("/api/expenses", headers=headers, json=payload)
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r1.json()["id"] == r2.json()["id"]
    assert len(tc.get("/api/expenses", headers=_auth("token-auditor")).json()) == 1


def test_redteam_7_enclave_outage_fails_closed_with_circuit_breaker(client):
    tc, _, container = client
    exp_id = tc.post(
        "/api/expenses",
        headers=_auth("token-alice"),
        json={
            "payee": "Resilience Test",
            "iban_or_account": "DE33333333333333333333",
            "amount": 9_000,
            "currency": "EUR",
            "category": "Ops",
            "priority": "STANDARD",
            "invoice_ref": "INV-CB-1",
        },
    ).json()["id"]

    container.enclave.simulate_outage = True
    for _ in range(3):
        r = tc.post(f"/api/expenses/{exp_id}/sign", headers=_auth("token-ceo"))
        assert r.status_code == 503
    assert container.enclave.breaker.state == "OPEN"

    # Evidence pack exports (JSON & CSV) remain available for auditors
    r_json = tc.get("/api/audit/export?fmt=json", headers=_auth("token-auditor"))
    r_csv = tc.get("/api/audit/export?fmt=csv", headers=_auth("token-auditor"))
    assert r_json.status_code == 200 and r_json.json()["integrity"]["chain_valid"] is True
    assert r_csv.status_code == 200 and "chain_valid=True" in r_csv.text
