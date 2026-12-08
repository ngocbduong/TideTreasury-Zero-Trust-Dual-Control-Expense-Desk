"""State Machine Pattern: enforces legal expense lifecycle transitions."""

from __future__ import annotations

from typing import Dict, FrozenSet

from .models import ExpenseStatus


class InvalidStateTransitionError(ValueError):
    """Raised when an operation attempts an illegal disbursement state transition."""


ALLOWED_TRANSITIONS: Dict[ExpenseStatus, FrozenSet[ExpenseStatus]] = {
    ExpenseStatus.PENDING_REVIEW: frozenset({
        ExpenseStatus.PENDING_REVIEW,
        ExpenseStatus.FLAGGED_FOR_COMPLIANCE,
        ExpenseStatus.APPROVED_QUORUM,
        ExpenseStatus.REJECTED,
        ExpenseStatus.BLOCKED,
    }),
    ExpenseStatus.FLAGGED_FOR_COMPLIANCE: frozenset({
        ExpenseStatus.PENDING_REVIEW,
        ExpenseStatus.APPROVED_QUORUM,
        ExpenseStatus.REJECTED,
        ExpenseStatus.BLOCKED,
    }),
    ExpenseStatus.APPROVED_QUORUM: frozenset({
        ExpenseStatus.DISBURSED,
        ExpenseStatus.BLOCKED,
    }),
    # Terminal states: no further mutations permitted (prevents double-execution & bypass)
    ExpenseStatus.DISBURSED: frozenset(),
    ExpenseStatus.REJECTED: frozenset(),
    ExpenseStatus.BLOCKED: frozenset(),
}


class ExpenseStateMachine:
    """Explicit state transition guard ensuring no emergency bypass or replay."""

    @staticmethod
    def assert_transition(current: ExpenseStatus, target: ExpenseStatus) -> None:
        allowed = ALLOWED_TRANSITIONS.get(current, frozenset())
        if target not in allowed:
            raise InvalidStateTransitionError(
                f"Illegal state transition: {current.value} -> {target.value}"
            )
