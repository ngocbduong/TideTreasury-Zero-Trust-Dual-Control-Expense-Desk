"""Strategy Pattern: Segregation of Duties (SoD), Quorum, and Stage-Gate Policies."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .models import Actor, Expense, ExpenseStatus, PolicyConfig, Priority, Role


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
    def required_signatures(amount: float, priority: Priority, config: PolicyConfig) -> int:
        if priority == Priority.EMERGENCY_VIP or amount >= config.vip_threshold_usd:
            return config.vip_quorum
        if amount >= config.high_value_threshold_usd:
            return config.standard_quorum
        return 1


class SegregationOfDutiesPolicy:
    """Enforces Four-Eyes Principle (Vier-Augen-Prinzip), committee eligibility & no-sysadmin bypass."""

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
                compliance_ref="ISO 27001 A.5.15 / IDW PS 330",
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
                compliance_ref="IDW PS 330 / Vier-Augen-Prinzip",
            )

        if any(sig.signer_id == actor.id for sig in expense.signatures):
            return PolicyDecision(
                allowed=False,
                code="DUPLICATE_SIGNATURE",
                reason=f"Actor {actor.name} already signed {expense.id}.",
                compliance_ref="ITGC-SoD",
            )

        return PolicyDecision(allowed=True, code="OK", reason="SoD check passed.")


class StageGatePolicy:
    """Enforces sequential VIP/Compliance stage gating on high-risk disbursements."""

    def evaluate(self, expense: Expense, actor: Actor, config: PolicyConfig) -> PolicyDecision:
        # For EMERGENCY_VIP or >= $1M, CCO or Independent Auditor must sign before CEO/CFO finalizes
        if expense.priority == Priority.EMERGENCY_VIP or expense.amount >= config.vip_threshold_usd:
            signed_roles = {sig.signer_role for sig in expense.signatures}
            has_risk_gate = bool(signed_roles & {Role.CCO, Role.AUDITOR})
            if not has_risk_gate and actor.role in {Role.CEO, Role.CFO} and len(expense.signatures) >= expense.required_quorum - 1:
                return PolicyDecision(
                    allowed=False,
                    code="STAGE_GATE_VIOLATION",
                    reason="VIP/M&A Super-Quorum requires independent CCO or Auditor co-signature before release.",
                    compliance_ref="DORA Art. 6 / Anti-Deepfake CEO Control",
                )
        return PolicyDecision(allowed=True, code="OK", reason="Stage-gate check passed.")
