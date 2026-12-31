"""Segregated Repository & Unit-of-Work Ports (ISP & DIP)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Protocol

from app.domain.agent import AgentRun, ExpenseDraft
from app.domain.erp_scanner import ExpectedPattern
from app.domain.ledger import LedgerAnchor
from app.domain.models import AuditEntry, Expense
from app.domain.signing import SigningKey


class ConcurrencyConflictError(RuntimeError):
    """Raised when a record changed between being read and being saved."""


class ExpenseReadRepo(Protocol):
    def get_by_id(self, expense_id: str) -> Optional[Expense]: ...
    def get_by_idempotency_key(self, key: str) -> Optional[Expense]: ...
    def list_all(self) -> List[Expense]: ...


class ExpenseWriteRepo(Protocol):
    def save(self, expense: Expense) -> None: ...


class AuditLedgerRepo(Protocol):
    def append(
        self,
        *,
        actor_id: str,
        actor_name: str,
        action: str,
        expense_id: Optional[str],
        details: str,
        verified: bool = True,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AuditEntry: ...

    def list_all(self) -> List[AuditEntry]: ...

    def anchor(self) -> LedgerAnchor:
        """The newest entry as noted outside the database."""
        ...


class ExpectedPatternRepo(Protocol):
    def add(self, *, pattern_type: str, pattern_value: str, reason: str, created_by: str) -> ExpectedPattern: ...
    def list_all(self) -> List[ExpectedPattern]: ...
    def delete(self, pattern_id: str) -> bool: ...


class AgentRepo(Protocol):
    def save_draft(self, draft: ExpenseDraft) -> None: ...
    def get_draft(self, draft_id: str) -> Optional[ExpenseDraft]: ...
    def list_drafts(self, owner_id: str) -> List[ExpenseDraft]: ...
    def save_run(self, run: AgentRun) -> None: ...
    def get_run(self, run_id: str) -> Optional[AgentRun]: ...


class SigningKeyRepo(Protocol):
    def add(self, key: SigningKey) -> None: ...
    def list_all(self) -> List[SigningKey]: ...
    def active_for(self, actor_id: str) -> Optional[SigningKey]: ...
    def mark_revoked(self, key: SigningKey) -> None: ...


class UnitOfWork(Protocol):
    expenses_read: ExpenseReadRepo
    expenses_write: ExpenseWriteRepo
    audit_ledger: AuditLedgerRepo
    expected_patterns: ExpectedPatternRepo
    agent: AgentRepo
    signing_keys: SigningKeyRepo

    def __enter__(self) -> "UnitOfWork": ...
    def __exit__(self, exc_type, exc_val, exc_tb) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
