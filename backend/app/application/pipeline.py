"""Chain of Responsibility Pattern: sequential security & governance approval pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence

from app.domain.models import Actor, Expense, PolicyConfig
from app.domain.policies import ApprovalPolicy, PolicyDecision, SegregationOfDutiesPolicy, StageGatePolicy


@dataclass(frozen=True)
class ApprovalPipelineResult:
    allowed: bool
    code: str
    reason: str
    compliance_ref: str = ""


class ApprovalPipeline:
    """Runs an ordered chain of ApprovalPolicy guards; halts immediately on first violation."""

    def __init__(self, policies: Optional[Sequence[ApprovalPolicy]] = None) -> None:
        self._policies = list(
            policies if policies is not None else [
                SegregationOfDutiesPolicy(),
                StageGatePolicy(),
            ]
        )

    def validate(self, expense: Expense, actor: Actor, config: PolicyConfig) -> ApprovalPipelineResult:
        for policy in self._policies:
            decision: PolicyDecision = policy.evaluate(expense, actor, config)
            if not decision.allowed:
                return ApprovalPipelineResult(
                    allowed=False,
                    code=decision.code,
                    reason=decision.reason,
                    compliance_ref=decision.compliance_ref,
                )
        return ApprovalPipelineResult(allowed=True, code="OK", reason="All governance checks passed.")
