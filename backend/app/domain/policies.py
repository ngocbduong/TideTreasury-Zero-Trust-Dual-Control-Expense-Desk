"""Strategy Pattern: Segregation of Duties (SoD), Quorum, and Stage-Gate Policies."""

from __future__ import annotations

from dataclasses import dataclass
from typing import FrozenSet, List, Protocol, Sequence, Tuple

from .models import Actor, Expense, ExpenseStatus, PolicyConfig, Priority, Role, SignatureRecord


@dataclass(frozen=True)
class PolicyDecision:
    allowed: bool
    code: str
    reason: str
    compliance_ref: str = "ITGC-SoD"


class ApprovalPolicy(Protocol):
    def evaluate(self, expense: Expense, actor: Actor, config: PolicyConfig) -> PolicyDecision: ...


class QuorumCalculator:
    """Computes required threshold signatures (2-of-4 Standard, 3-of-4 VIP Super-Quorum)."""

    @staticmethod
    def required_signatures(
        amount: float, priority: Priority, config: PolicyConfig, currency: str = "USD"
    ) -> int:
        amount_usd = config.to_usd(amount, currency)
        if priority == Priority.EMERGENCY_VIP or amount_usd > config.vip_threshold_usd:
            return config.vip_quorum
        if amount_usd >= config.high_value_threshold_usd:
            return config.standard_quorum
        return 1


RoleSeat = FrozenSet[Role]

_FINANCE: RoleSeat = frozenset({Role.CFO})
_COMPLIANCE: RoleSeat = frozenset({Role.CCO, Role.AUDITOR})
_EXECUTIVE: RoleSeat = frozenset({Role.CEO})


class QuorumComposition:
    """Which roles must sign, not only how many: CFO + CCO/Auditor, plus CEO for VIP / M&A."""

    @staticmethod
    def required_seats(required_quorum: int, config: PolicyConfig) -> Tuple[RoleSeat, ...]:
        if required_quorum >= config.vip_quorum:
            return (_FINANCE, _COMPLIANCE, _EXECUTIVE)
        if required_quorum >= config.standard_quorum:
            return (_FINANCE, _COMPLIANCE)
        return ()

    @classmethod
    def open_seats(
        cls, signatures: Sequence[SignatureRecord], required_quorum: int, config: PolicyConfig
    ) -> List[RoleSeat]:
        signed_roles = {s.signer_role for s in signatures}
        return [seat for seat in cls.required_seats(required_quorum, config) if not seat & signed_roles]

    @classmethod
    def is_satisfied(
        cls, signatures: Sequence[SignatureRecord], required_quorum: int, config: PolicyConfig
    ) -> bool:
        return len(signatures) >= required_quorum and not cls.open_seats(signatures, required_quorum, config)


class SegregationOfDutiesPolicy:
    """Enforces Four-Eyes Principle (SoD), committee eligibility & no-sysadmin bypass."""

    def evaluate(self, expense: Expense, actor: Actor, config: PolicyConfig) -> PolicyDecision:
        if expense.status in {ExpenseStatus.DISBURSED, ExpenseStatus.REJECTED, ExpenseStatus.BLOCKED}:
            return PolicyDecision(
                allowed=False,
                code="TERMINAL_STATE",
                reason=f"Expense {expense.id} is already in terminal state {expense.status.value}.",
                compliance_ref="ITGC-ChangeControl",
            )

        if actor.role == Role.SYSADMIN:
            return PolicyDecision(
                allowed=False,
                code="PRIVILEGE_ESCALATION_BLOCKED",
                reason="IT SuperAdmin cannot sign financial disbursements (Privilege Paradox blocked).",
                compliance_ref="ISO 27001 A.5.15 / SOX 404",
            )

        if not actor.is_committee:
            return PolicyDecision(
                allowed=False,
                code="NOT_COMMITTEE_MEMBER",
                reason=f"Actor {actor.name} ({actor.role.value}) lacks committee signing authority.",
                compliance_ref="ITGC-UAM",
            )

        if actor.id == expense.requester_id:
            return PolicyDecision(
                allowed=False,
                code="SELF_APPROVAL_VIOLATION",
                reason=f"Four-Eyes Violation: Requester {actor.name} cannot self-approve {expense.id}.",
                compliance_ref="SOX 404 / Four-Eyes Principle",
            )

        if any(sig.signer_id == actor.id for sig in expense.signatures):
            return PolicyDecision(
                allowed=False,
                code="DUPLICATE_SIGNATURE",
                reason=f"Actor {actor.name} already signed {expense.id}.",
                compliance_ref="ITGC-SoD",
            )

        return PolicyDecision(allowed=True, code="OK", reason="SoD check passed.")


class RejectionPolicy:
    """Any committee member may refuse an open request. Refusing releases no money, so no seat is needed."""

    def evaluate(self, expense: Expense, actor: Actor, config: PolicyConfig) -> PolicyDecision:
        if expense.status in {ExpenseStatus.DISBURSED, ExpenseStatus.REJECTED, ExpenseStatus.BLOCKED}:
            return PolicyDecision(
                allowed=False,
                code="TERMINAL_STATE",
                reason=f"Expense {expense.id} is already in terminal state {expense.status.value}.",
                compliance_ref="ITGC-ChangeControl",
            )
        if not actor.is_committee:
            return PolicyDecision(
                allowed=False,
                code="NOT_COMMITTEE_MEMBER",
                reason=f"Actor {actor.name} ({actor.role.value}) lacks committee authority.",
                compliance_ref="ITGC-UAM",
            )
        return PolicyDecision(allowed=True, code="OK", reason="May reject.")


class StageGatePolicy:
    """Only accepts a signature that fills a still-open mandatory seat (CFO, CCO/Auditor, CEO for VIP)."""

    def evaluate(self, expense: Expense, actor: Actor, config: PolicyConfig) -> PolicyDecision:
        if not QuorumComposition.required_seats(expense.required_quorum, config):
            return PolicyDecision(allowed=True, code="OK", reason="Single-signature expense.")

        open_seats = QuorumComposition.open_seats(expense.signatures, expense.required_quorum, config)
        if any(actor.role in seat for seat in open_seats):
            return PolicyDecision(allowed=True, code="OK", reason="Stage-gate check passed.")

        still_needed = " + ".join("/".join(sorted(r.value for r in seat)) for seat in open_seats)
        return PolicyDecision(
            allowed=False,
            code="STAGE_GATE_VIOLATION",
            reason=f"{actor.role.value} cannot fill a remaining seat on {expense.id}. Still required: {still_needed}.",
            compliance_ref="DORA Art. 6 / Anti-Deepfake CEO Control",
        )
