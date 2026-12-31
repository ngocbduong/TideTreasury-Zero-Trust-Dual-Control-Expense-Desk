"""Application Use-Cases: DisbursementService and AuditService (DIP & Atomic UoW)."""

from __future__ import annotations

import secrets
import threading
import time
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Callable, Dict, List, NoReturn, Optional, Sequence, Tuple

from app.application.log_check import check_log, signed_message
from app.application.pipeline import ApprovalPipeline
from app.application.refusals import RefusalLog
from app.domain.fraud_rules import ChangedAccountRule, FraudScreeningEngine
from app.domain.ledger import (
    ChainVerificationResult,
    approval_terms,
    by_expense,
    compute_expense_digest,
    difference_from_log,
    entry_payload,
    key_is_logged,
    with_logged_payments,
)
from app.domain.models import (
    COMMITTEE_ROLES,
    Actor,
    AuditEntry,
    Expense,
    ExpenseStatus,
    PolicyConfig,
    Priority,
    RiskFlag,
    Role,
    SignatureRecord,
    UnsupportedCurrencyError,
)
from app.domain.policies import PolicyDecision, QuorumCalculator, QuorumComposition, RejectionPolicy
from app.domain.signing import ALGORITHM, approval_message
from app.domain.state_machine import ExpenseStateMachine
from app.ports.repositories import UnitOfWork
from app.ports.services import EvidenceExporterPort, SignatureServiceUnavailableError, SignatureVerifierPort


class GovernanceViolationError(PermissionError):
    def __init__(self, code: str, message: str, compliance_ref: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.compliance_ref = compliance_ref


class ExpenseNotFoundError(LookupError):
    pass


class IdempotencyConflictError(RuntimeError):
    """The key was already used for a different request."""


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
    # Set by the server when a person confirms an AI draft; never read from the public request body
    prepared_by: Optional[str] = None
    invoice_sha256: Optional[str] = None
    review_flags: Tuple[RiskFlag, ...] = ()


@dataclass(frozen=True)
class SignedApproval:
    """What an approver's browser sends: the signature, and the newest log entry it has checked."""

    signature: str
    log_seq: int
    log_hash: str


@dataclass(frozen=True)
class ApprovalSeat:
    """One signature the policy asks for: who may give it, and who did."""

    roles: Tuple[Role, ...]
    signed_by: Optional[str] = None


@dataclass(frozen=True)
class ApprovalView:
    """What a given actor may do with an expense, so that clients never re-implement the policy."""

    required_quorum: int
    seats: Tuple[ApprovalSeat, ...]
    can_sign: bool
    can_reject: bool
    code: str
    reason: str
    amount_usd: Optional[float]


@dataclass(frozen=True)
class ApprovalTier:
    """One row of the approval matrix. `above_usd` is exclusive, `from_usd` inclusive; at most one is set."""

    required_quorum: int
    seats: Tuple[ApprovalSeat, ...]
    from_usd: Optional[float] = None
    above_usd: Optional[float] = None
    includes_vip: bool = False


class DisbursementService:
    """Coordinates expense submission, fraud screening, quorum signing, and atomic audit logging."""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        verifier: SignatureVerifierPort,
        fraud_engine: FraudScreeningEngine,
        approval_pipeline: ApprovalPipeline,
        config: PolicyConfig,
        refusals: RefusalLog,
    ) -> None:
        self._uow_factory = uow_factory
        self._refusals = refusals
        self._verifier = verifier
        self._fraud = fraud_engine
        self._pipeline = approval_pipeline
        self._rejection = RejectionPolicy()
        self._config = config

    def submit(self, cmd: SubmitExpenseCommand, actor: Actor) -> Expense:
        with self._uow_factory() as uow:
            expense = self.submit_within(uow, cmd, actor)
            uow.commit()
            return expense

    def submit_within(self, uow: UnitOfWork, cmd: SubmitExpenseCommand, actor: Actor) -> Expense:
        """For a caller that saves something else in the same transaction. The caller commits."""
        if cmd.amount <= 0:
            raise ValueError("Disbursement amount must be strictly positive.")
        if actor.role == Role.AGENT:
            # Self-approval is checked against requester_id, so the requester must be a person
            raise GovernanceViolationError(
                "AGENT_CANNOT_SUBMIT", "An AI agent may only prepare drafts.", "ITGC-SoD"
            )

        recent = with_logged_payments(uow.expenses_read.list_all(), uow.audit_ledger.list_all())
        expense_id = f"EXP-{uuid.uuid4().hex[:8].upper()}"
        amount = round(float(cmd.amount), 2)  # the threshold applies to what will be paid
        req_quorum = QuorumCalculator.required_signatures(
            amount, cmd.priority, self._config, cmd.currency
        )
        expense = Expense(
            id=expense_id,
            payee=cmd.payee.strip(),
            iban_or_account=cmd.iban_or_account.strip().upper(),
            amount=amount,
            currency=cmd.currency.strip().upper(),
            category=cmd.category.strip(),
            priority=cmd.priority,
            invoice_ref=cmd.invoice_ref.strip(),
            purpose=cmd.purpose.strip(),
            requester_id=actor.id,
            requester_name=actor.name,
            digest_hash="",
            required_quorum=req_quorum,
            idempotency_key=cmd.idempotency_key,
            prepared_by=cmd.prepared_by,
            invoice_sha256=cmd.invoice_sha256,
        )
        expense.digest_hash = compute_expense_digest(expense)

        # Replaying the same request returns the first one; reusing its key for another is an error
        if cmd.idempotency_key:
            existing = uow.expenses_read.get_by_idempotency_key(cmd.idempotency_key)
            if existing is not None:
                # Recomputed, because older rows store a digest that covers fewer fields
                if compute_expense_digest(existing) != expense.digest_hash:
                    raise IdempotencyConflictError(
                        "This Idempotency-Key was already used for a different request."
                    )
                return existing

        expense.risk_flags = list(cmd.review_flags)
        self._add_flags(expense, self._new_flags(expense, recent))
        flags = expense.risk_flags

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
            metadata={
                "risk_rules": [f.rule_id for f in flags],
                **approval_terms(expense),
                **({"prepared_by": expense.prepared_by} if expense.prepared_by else {}),
            },
        )
        return expense

    def _new_flags(self, expense: Expense, others: Sequence[Expense]) -> List[RiskFlag]:
        known = {f.rule_id for f in expense.risk_flags}
        if any(rule.endswith("ACCOUNT_CHANGED") for rule in known):  # the invoice check said it already
            known.add(ChangedAccountRule.rule_id)
        return [f for f in self._fraud.screen(expense, others, self._config) if f.rule_id not in known]

    def _add_flags(self, expense: Expense, flags: Sequence[RiskFlag]) -> None:
        expense.risk_flags = [*expense.risk_flags, *flags]
        if any(f.severity in {"HIGH", "CRITICAL"} for f in expense.risk_flags):
            if expense.status is not ExpenseStatus.FLAGGED_FOR_COMPLIANCE:
                ExpenseStateMachine.assert_transition(expense.status, ExpenseStatus.FLAGGED_FOR_COMPLIANCE)
                expense.status = ExpenseStatus.FLAGGED_FOR_COMPLIANCE
            # Escalate quorum automatically when split-transaction / duplicate invoice is flagged
            expense.required_quorum = max(expense.required_quorum, self._config.standard_quorum)

    def _check_against_new_payments(self, uow: UnitOfWork, expense: Expense, actor: Actor) -> None:
        """Payments released since the request was submitted can make it suspicious. The approver who finds out has
        not read the new warning yet, so this signature is refused and the request keeps the warning."""
        others = with_logged_payments(uow.expenses_read.list_all(), uow.audit_ledger.list_all())
        paid = [e for e in others if e.status is ExpenseStatus.DISBURSED]
        flags = [f for f in self._new_flags(expense, paid) if f.severity in {"HIGH", "CRITICAL"}]
        if not flags:
            return
        self._add_flags(expense, flags)
        expense.version += 1
        uow.expenses_write.save(expense)
        rules = [f.rule_id for f in flags]
        uow.audit_ledger.append(
            actor_id=actor.id,
            actor_name=actor.name,
            action="WARNINGS_ADDED",
            expense_id=expense.id,
            details=f"New warnings on {expense.id} because of payments released since: {', '.join(rules)}. {actor.name} did not sign.",
            verified=False,
            metadata={"risk_rules": rules, **approval_terms(expense)},
        )
        uow.commit()
        raise GovernanceViolationError(
            "NEW_WARNINGS",
            f"{expense.id} has a new warning because of payments released since it was submitted. Read it, then sign again.",
            "Audit Data Analytics",
        )

    def sign(self, expense_id: str, actor: Actor, approval: Optional[SignedApproval] = None) -> Expense:
        """Accepts a signature made in the approver's browser. The server only checks it."""
        with self._uow_factory() as uow:
            expense = uow.expenses_read.get_by_id(expense_id)
            if expense is None:
                raise ExpenseNotFoundError(f"Expense {expense_id} not found.")

            # Re-derive the quorum so records stored under an older, weaker policy cannot slip through
            expense.required_quorum = self._effective_quorum(expense)

            decision = self._pipeline.validate(expense, actor, self._config)
            if not decision.allowed:
                self._block(uow, expense, actor, decision)

            record = self._checked_signature(uow, expense, actor, approval)
            self._check_against_new_payments(uow, expense, actor)
            expense.signatures.append(record)
            expense.version += 1

            reached = QuorumComposition.is_satisfied(
                expense.signatures, expense.required_quorum, self._config
            )
            if reached:
                ExpenseStateMachine.assert_transition(expense.status, ExpenseStatus.APPROVED_QUORUM)
                expense.status = ExpenseStatus.APPROVED_QUORUM
                expense.release_token = f"REL-{secrets.token_hex(16).upper()}"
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
                    else f"Attached signature {len(expense.signatures)}/{expense.required_quorum} by {actor.name} ({record.key_id})."
                ),
                verified=True,
                metadata={
                    "key_id": record.key_id,
                    "signature": record.signature_hex,
                    "log_seq": record.log_seq,
                    "log_hash": record.log_hash,
                    "digest_hash": expense.digest_hash,
                    "signatures": len(expense.signatures),
                },
            )
            uow.commit()
            return expense

    def _checked_signature(
        self, uow: UnitOfWork, expense: Expense, actor: Actor, approval: Optional[SignedApproval]
    ) -> SignatureRecord:
        def refuse(code: str, reason: str) -> NoReturn:
            self._block(uow, expense, actor, PolicyDecision(False, code, reason, "SOX 404"))

        # Someone with database access may have changed the payment after it was submitted or signed
        if compute_expense_digest(expense) != expense.digest_hash:
            refuse("RECORD_CHANGED", f"{expense.id} no longer matches its digest. Reject it and submit it again.")
        entries = uow.audit_ledger.list_all()
        log = check_log(uow)
        if not log.valid:
            refuse("RECORD_CHANGED", f"No payment can be released, because the audit log was changed. {log.reason}")
        difference = difference_from_log(expense, by_expense(entries).get(expense.id, ()))
        if difference:
            refuse("RECORD_CHANGED", difference)
        keys = {k.id: k for k in uow.signing_keys.list_all()}
        for earlier in expense.signatures:
            key = keys.get(earlier.key_id)
            if (
                key is None
                or key.actor_id != earlier.signer_id
                or not key_is_logged(key, entries)
                or not self._verifier.verify(key.public_key, signed_message(expense, earlier), earlier.signature_hex)
            ):
                refuse("RECORD_CHANGED", f"The signature of {earlier.signer_name} does not verify. Reject {expense.id}.")
            if key.is_outdated:
                refuse("KEY_OUTDATED", f"{earlier.signer_name} signed with a P-256 key and must replace it and sign again.")

        own = uow.signing_keys.active_for(actor.id)
        if own is None or approval is None:
            refuse("SIGNATURE_REQUIRED", f"{actor.name} must sign with a registered key.")
        if own.is_outdated:
            refuse("KEY_OUTDATED", f"{actor.name} must replace their P-256 key first.")
        if not key_is_logged(own, entries):
            refuse("RECORD_CHANGED", f"The signing key of {actor.name} is not the one in the audit log. Revoke it.")
        message = approval_message(
            expense.id, expense.digest_hash, actor.id, actor.role.value, approval.log_seq, approval.log_hash
        )
        if not self._verifier.verify(own.public_key, message, approval.signature):
            refuse("SIGNATURE_INVALID", f"This signature was not made with the key of {actor.name}.")
        if not any(e.seq_id == approval.log_seq and e.entry_hash == approval.log_hash for e in entries):
            refuse(
                "RECORD_CHANGED",
                f"The browser of {actor.name} has seen log entry {approval.log_seq}, which is now missing or different.",
            )
        return SignatureRecord(
            signer_id=actor.id,
            signer_name=actor.name,
            signer_role=actor.role,
            key_id=own.id,
            signature_hex=approval.signature,
            signed_at=datetime.now(timezone.utc).isoformat(),
            algorithm=ALGORITHM,
            log_seq=approval.log_seq,
            log_hash=approval.log_hash,
        )

    def reject(self, expense_id: str, actor: Actor, reason: str) -> Expense:
        reason = reason.strip()
        if not reason:
            raise ValueError("A rejection needs a reason.")

        with self._uow_factory() as uow:
            expense = uow.expenses_read.get_by_id(expense_id)
            if expense is None:
                raise ExpenseNotFoundError(f"Expense {expense_id} not found.")
            decision = self._rejection.evaluate(expense, actor, self._config)
            if not decision.allowed:
                self._block(uow, expense, actor, decision)

            ExpenseStateMachine.assert_transition(expense.status, ExpenseStatus.REJECTED)
            expense.status = ExpenseStatus.REJECTED
            expense.rejected_by = actor.name
            expense.rejection_reason = reason
            expense.version += 1
            uow.expenses_write.save(expense)
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="REJECT_DISBURSEMENT",
                expense_id=expense.id,
                details=f"Rejected {expense.id}: {reason}",
                verified=True,
                metadata={"signatures": len(expense.signatures)},
            )
            uow.commit()
            return expense

    def _block(self, uow: UnitOfWork, expense: Expense, actor: Actor, decision: PolicyDecision) -> NoReturn:
        """Record the refused attempt immutably, then raise."""
        self._refusals.record(
            uow, actor, decision.code, decision.reason, expense.id, {"compliance_ref": decision.compliance_ref}
        )
        raise GovernanceViolationError(decision.code, decision.reason, decision.compliance_ref)

    def _effective_quorum(self, expense: Expense) -> int:
        return max(
            expense.required_quorum,
            QuorumCalculator.required_signatures(
                expense.amount, expense.priority, self._config, expense.currency
            ),
        )

    def _seats(self, required_quorum: int, signatures: Sequence[SignatureRecord] = ()) -> Tuple[ApprovalSeat, ...]:
        seats = QuorumComposition.required_seats(required_quorum, self._config) or (COMMITTEE_ROLES,)
        return tuple(
            ApprovalSeat(
                roles=tuple(r for r in Role if r in seat),
                signed_by=next((s.signer_name for s in signatures if s.signer_role in seat), None),
            )
            for seat in seats
        )

    def preview_quorum(self, amount: float, currency: str, priority: Priority) -> Tuple[int, Tuple[ApprovalSeat, ...]]:
        required = QuorumCalculator.required_signatures(amount, priority, self._config, currency)
        return required, self._seats(required)

    def approval_matrix(self) -> Tuple[ApprovalTier, ...]:
        cfg = self._config
        return (
            ApprovalTier(1, self._seats(1)),
            ApprovalTier(cfg.standard_quorum, self._seats(cfg.standard_quorum), from_usd=cfg.high_value_threshold_usd),
            ApprovalTier(
                cfg.vip_quorum, self._seats(cfg.vip_quorum), above_usd=cfg.vip_threshold_usd, includes_vip=True
            ),
        )

    def approval_view(self, expense: Expense, actor: Actor) -> ApprovalView:
        can_reject = self._rejection.evaluate(expense, actor, self._config).allowed
        try:
            required = self._effective_quorum(expense)
            amount_usd = round(self._config.to_usd(expense.amount, expense.currency), 2)
        except UnsupportedCurrencyError as exc:
            required = expense.required_quorum
            return ApprovalView(
                required, self._seats(required, expense.signatures), False, can_reject, "UNSUPPORTED_CURRENCY", str(exc), None
            )
        decision = self._pipeline.validate(replace(expense, required_quorum=required), actor, self._config)
        return ApprovalView(
            required_quorum=required,
            seats=self._seats(required, expense.signatures),
            can_sign=decision.allowed,
            can_reject=can_reject,
            code=decision.code,
            reason=decision.reason,
            amount_usd=amount_usd,
        )

    def list_expenses(self, actor: Actor) -> List[Tuple[Expense, Optional[str]]]:
        """Each request with the reason why it does not match the audit log, if it does not."""
        with self._uow_factory() as uow:
            expenses = uow.expenses_read.list_all()
            log = by_expense(uow.audit_ledger.list_all())
        # Everyone else, SYSADMIN included, has no business need to read other people's payments and accounts
        visible = [e for e in expenses if actor.is_committee or e.requester_id == actor.id]
        return [(e, difference_from_log(e, log.get(e.id, ()))) for e in visible]


class AuditService:
    """Segregated read/verify/export service for External & Internal Auditors (ISP)."""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        verifier: SignatureVerifierPort,
        exporters: Dict[str, EvidenceExporterPort],
    ) -> None:
        self._uow_factory = uow_factory
        self._verifier = verifier
        self._exporters = exporters
        self._recent: Optional[Tuple[float, ChainVerificationResult]] = None
        self._recent_lock = threading.Lock()

    def list_ledger(self) -> List[AuditEntry]:
        with self._uow_factory() as uow:
            return uow.audit_ledger.list_all()

    def ledger_payloads(self, since: int = 1) -> List[Dict[str, str]]:
        """The exact bytes behind each hash, so that a browser can recompute the chain itself, from entry `since` on."""
        return [{"entry_hash": e.entry_hash, "payload": entry_payload(e)} for e in self.list_ledger() if e.seq_id >= since]

    def verify_integrity(self) -> ChainVerificationResult:
        with self._uow_factory() as uow:
            return check_log(uow, self._verifier)

    def recent_integrity(self, max_age_seconds: float = 10.0) -> ChainVerificationResult:
        """For the public health check: strangers must not be able to start the full check again and again."""
        with self._recent_lock:
            if self._recent is None or time.monotonic() - self._recent[0] > max_age_seconds:
                try:
                    result = self.verify_integrity()
                except SignatureServiceUnavailableError:  # reported by the health check itself
                    with self._uow_factory() as uow:
                        result = check_log(uow)
                self._recent = (time.monotonic(), result)
            return self._recent[1]

    def export_evidence_pack(self, fmt: str = "json") -> Tuple[str, str, bytes]:
        exporter = self._exporters.get(fmt.lower())
        if exporter is None:
            raise ValueError(f"Unsupported export format '{fmt}'. Supported: {sorted(self._exporters)}")
        with self._uow_factory() as uow:
            expenses = uow.expenses_read.list_all()
            entries = uow.audit_ledger.list_all()
            verification = check_log(uow, self._verifier)
        log = by_expense(entries)
        mismatched = [e.id for e in expenses if difference_from_log(e, log.get(e.id, ()))]
        filename, content = exporter.export(expenses, entries, verification.valid, verification.root_hash, mismatched)
        return filename, exporter.content_type, content
