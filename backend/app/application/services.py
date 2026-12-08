"""Application Use-Cases: DisbursementService and AuditService (DIP & Atomic UoW)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Tuple

from app.application.pipeline import ApprovalPipeline
from app.domain.fraud_rules import FraudScreeningEngine
from app.domain.ledger import ChainVerificationResult, compute_expense_digest, verify_chain
from app.domain.models import (
    Actor,
    AuditEntry,
    Expense,
    ExpenseStatus,
    PolicyConfig,
    Priority,
)
from app.domain.policies import QuorumCalculator
from app.domain.state_machine import ExpenseStateMachine
from app.ports.repositories import UnitOfWork
from app.ports.services import EvidenceExporterPort, QuorumEnclavePort


class GovernanceViolationError(PermissionError):
    def __init__(self, code: str, message: str, compliance_ref: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.compliance_ref = compliance_ref


class ExpenseNotFoundError(LookupError):
    pass


@dataclass(frozen=True)
class SubmitExpenseCommand:
    payee: str
    iban_or_account: str
    amount: float
    currency: str
    category: str
    priority: Priority
    invoice_ref: str
    purpose: str
    idempotency_key: Optional[str] = None


class DisbursementService:
    """Coordinates expense submission, fraud screening, quorum signing, and atomic audit logging."""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        enclave: QuorumEnclavePort,
        fraud_engine: FraudScreeningEngine,
        approval_pipeline: ApprovalPipeline,
        config: PolicyConfig,
    ) -> None:
        self._uow_factory = uow_factory
        self._enclave = enclave
        self._fraud = fraud_engine
        self._pipeline = approval_pipeline
        self._config = config

    def submit(self, cmd: SubmitExpenseCommand, actor: Actor) -> Expense:
        if cmd.amount <= 0:
            raise ValueError("Disbursement amount must be strictly positive.")

        with self._uow_factory() as uow:
            # Idempotency-Key guard prevents duplicate payouts / replay attacks
            if cmd.idempotency_key:
                existing = uow.expenses_read.get_by_idempotency_key(cmd.idempotency_key)
                if existing is not None:
                    return existing

            recent = uow.expenses_read.list_all()
            expense_id = f"EXP-{uuid.uuid4().hex[:8].upper()}"
            digest = compute_expense_digest(
                payee=cmd.payee,
                iban_or_account=cmd.iban_or_account,
                amount=cmd.amount,
                currency=cmd.currency,
                invoice_ref=cmd.invoice_ref,
                requester_id=actor.id,
            )
            req_quorum = QuorumCalculator.required_signatures(cmd.amount, cmd.priority, self._config)
            expense = Expense(
                id=expense_id,
                payee=cmd.payee.strip(),
                iban_or_account=cmd.iban_or_account.strip().upper(),
                amount=round(float(cmd.amount), 2),
                currency=cmd.currency.strip().upper(),
                category=cmd.category.strip(),
                priority=cmd.priority,
                invoice_ref=cmd.invoice_ref.strip(),
                purpose=cmd.purpose.strip(),
                requester_id=actor.id,
                requester_name=actor.name,
                digest_hash=digest,
                required_quorum=req_quorum,
                idempotency_key=cmd.idempotency_key,
            )

            flags = self._fraud.screen(expense, recent, self._config)
            expense.risk_flags = flags
            if any(f.severity in {"HIGH", "CRITICAL"} for f in flags):
                ExpenseStateMachine.assert_transition(expense.status, ExpenseStatus.FLAGGED_FOR_COMPLIANCE)
                expense.status = ExpenseStatus.FLAGGED_FOR_COMPLIANCE
                # Escalate quorum automatically when split-transaction / duplicate invoice is flagged
                expense.required_quorum = max(expense.required_quorum, self._config.standard_quorum)

            uow.expenses_write.save(expense)
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="PROPOSE_DISBURSEMENT",
                expense_id=expense.id,
                details=(
                    f"Submitted {expense.id} for {expense.currency} {expense.amount:,.2f} to {expense.payee}. "
                    f"Required quorum: {expense.required_quorum}/4. Risk flags: {len(flags)}."
                ),
                verified=True,
                metadata={"risk_rules": [f.rule_id for f in flags], "digest_hash": expense.digest_hash},
            )
            uow.commit()
            return expense

    def sign(self, expense_id: str, actor: Actor) -> Expense:
        with self._uow_factory() as uow:
            expense = uow.expenses_read.get_by_id(expense_id)
            if expense is None:
                raise ExpenseNotFoundError(f"Expense {expense_id} not found.")

            decision = self._pipeline.validate(expense, actor, self._config)
            if not decision.allowed:
                # Record blocked attempt immutably before raising
                uow.audit_ledger.append(
                    actor_id=actor.id,
                    actor_name=actor.name,
                    action=f"BLOCKED_{decision.code}",
                    expense_id=expense.id,
                    details=decision.reason,
                    verified=False,
                    metadata={"compliance_ref": decision.compliance_ref},
                )
                uow.commit()
                raise GovernanceViolationError(decision.code, decision.reason, decision.compliance_ref)

            # Fail-closed cryptographic signing via Quorum Enclave
            sig = self._enclave.sign_digest(expense.digest_hash, actor)
            expense.signatures.append(sig)
            expense.version += 1

            reached = len(expense.signatures) >= expense.required_quorum
            if reached:
                ExpenseStateMachine.assert_transition(expense.status, ExpenseStatus.APPROVED_QUORUM)
                expense.status = ExpenseStatus.APPROVED_QUORUM
                expense.release_token = self._enclave.issue_release_token(
                    expense.digest_hash, expense.signatures
                )
                ExpenseStateMachine.assert_transition(expense.status, ExpenseStatus.DISBURSED)
                expense.status = ExpenseStatus.DISBURSED

            uow.expenses_write.save(expense)
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="QUORUM_REACHED_DISBURSED" if reached else "RECORD_THRESHOLD_SIGNATURE",
                expense_id=expense.id,
                details=(
                    f"Quorum reached ({len(expense.signatures)}/{expense.required_quorum}). "
                    f"Disbursed {expense.currency} {expense.amount:,.2f} to {expense.payee}."
                    if reached
                    else f"Attached signature {len(expense.signatures)}/{expense.required_quorum} by {actor.name} ({actor.key_id})."
                ),
                verified=True,
                metadata={"key_id": actor.key_id, "signatures": len(expense.signatures)},
            )
            uow.commit()
            return expense

    def list_expenses(self) -> List[Expense]:
        with self._uow_factory() as uow:
            return uow.expenses_read.list_all()


class AuditService:
    """Segregated read/verify/export service for External & Internal Auditors (ISP)."""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        exporters: Dict[str, EvidenceExporterPort],
    ) -> None:
        self._uow_factory = uow_factory
        self._exporters = exporters

    def list_ledger(self) -> List[AuditEntry]:
        with self._uow_factory() as uow:
            return uow.audit_ledger.list_all()

    def verify_integrity(self) -> ChainVerificationResult:
        with self._uow_factory() as uow:
            entries = uow.audit_ledger.list_all()
        return verify_chain(entries)

    def export_evidence_pack(self, fmt: str = "json") -> Tuple[str, str, bytes]:
        exporter = self._exporters.get(fmt.lower())
        if exporter is None:
            raise ValueError(f"Unsupported export format '{fmt}'. Supported: {sorted(self._exporters)}")
        with self._uow_factory() as uow:
            expenses = uow.expenses_read.list_all()
            entries = uow.audit_ledger.list_all()
        verification = verify_chain(entries)
        filename, content = exporter.export(expenses, entries, verification.valid, verification.root_hash)
        return filename, exporter.content_type, content
