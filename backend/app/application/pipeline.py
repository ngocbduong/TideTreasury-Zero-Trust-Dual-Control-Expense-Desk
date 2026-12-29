"""Chain of Responsibility: runs the approval policies in order and stops at the first refusal."""

from __future__ import annotations

from typing import Optional, Sequence

from app.domain.models import Actor, Expense, PolicyConfig
from app.domain.policies import ApprovalPolicy, PolicyDecision, SegregationOfDutiesPolicy, StageGatePolicy


class ApprovalPipeline:
    def __init__(self, policies: Optional[Sequence[ApprovalPolicy]] = None) -> None:
        self._policies = [SegregationOfDutiesPolicy(), StageGatePolicy()] if policies is None else list(policies)

    def validate(self, expense: Expense, actor: Actor, config: PolicyConfig) -> PolicyDecision:
        for policy in self._policies:
            decision = policy.evaluate(expense, actor, config)
            if not decision.allowed:
                return decision
        return PolicyDecision(allowed=True, code="OK", reason="All governance checks passed.")
