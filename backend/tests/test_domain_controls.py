"""Unit tests for pure domain logic: State Machine, Hash-Chain Ledger, Quorum, Fraud Rules."""

from __future__ import annotations

import pytest

from app.domain.fraud_rules import FraudScreeningEngine
from app.domain.ledger import GENESIS_HASH, compute_entry_hash, verify_chain
from app.domain.models import AuditEntry, Expense, ExpenseStatus, PolicyConfig, Priority
from app.domain.policies import QuorumCalculator
from app.domain.state_machine import ExpenseStateMachine, InvalidStateTransitionError


def test_state_machine_blocks_direct_pending_to_disbursed():
    with pytest.raises(InvalidStateTransitionError):
        ExpenseStateMachine.assert_transition(ExpenseStatus.PENDING_REVIEW, ExpenseStatus.DISBURSED)


def test_state_machine_blocks_mutation_from_terminal_disbursed():
    with pytest.raises(InvalidStateTransitionError):
        ExpenseStateMachine.assert_transition(ExpenseStatus.DISBURSED, ExpenseStatus.REJECTED)


def test_hash_chain_detects_tampered_payload():
    h1 = compute_entry_hash(
        seq_id=1, timestamp="2026-12-08T10:00:00Z", actor_id="a1", action="PROPOSE",
        expense_id="EXP-1", details="original", prev_hash=GENESIS_HASH, actor_name="Alice", verified=True,
    )
    e1 = AuditEntry(1, "2026-12-08T10:00:00Z", "a1", "Alice", "PROPOSE", "EXP-1", "original", GENESIS_HASH, h1)
    assert verify_chain([e1]).valid is True

    tampered = AuditEntry(1, "2026-12-08T10:00:00Z", "a1", "Alice", "PROPOSE", "EXP-1", "TAMPERED", GENESIS_HASH, h1)
    res = verify_chain([tampered])
    assert res.valid is False
    assert res.broken_seq_id == 1


def test_quorum_calculator_thresholds():
    cfg = PolicyConfig()
    assert QuorumCalculator.required_signatures(1_000, Priority.STANDARD, cfg) == 1
    assert QuorumCalculator.required_signatures(5_000, Priority.STANDARD, cfg) == 2
    assert QuorumCalculator.required_signatures(100_000, Priority.STANDARD, cfg) == 2
    assert QuorumCalculator.required_signatures(100_001, Priority.STANDARD, cfg) == 3
    assert QuorumCalculator.required_signatures(95_000_000, Priority.EMERGENCY_VIP, cfg) == 3


def test_fraud_engine_flags_split_transactions_and_duplicate_invoice():
    cfg = PolicyConfig()
    engine = FraudScreeningEngine()
    e1 = Expense(
        id="EXP-1", payee="Vendor A", iban_or_account="DE89370400440532013000",
        amount=3_200, currency="EUR", category="Ops", priority=Priority.STANDARD,
        invoice_ref="INV-100", purpose="Part 1", requester_id="u1", requester_name="Alice",
        digest_hash="d1", required_quorum=1, created_at="2026-12-08T10:00:00+00:00",
    )
    e2 = Expense(
        id="EXP-2", payee="Vendor A", iban_or_account="DE89370400440532013000",
        amount=2_400, currency="EUR", category="Ops", priority=Priority.STANDARD,
        invoice_ref="INV-100", purpose="Part 2", requester_id="u1", requester_name="Alice",
        digest_hash="d2", required_quorum=1, created_at="2026-12-08T12:00:00+00:00",
    )
    flags = engine.screen(e2, [e1], cfg)
    rule_ids = {f.rule_id for f in flags}
    assert "FRAUD-SPLIT-TX" in rule_ids
    assert "FRAUD-DUP-INVOICE" in rule_ids
