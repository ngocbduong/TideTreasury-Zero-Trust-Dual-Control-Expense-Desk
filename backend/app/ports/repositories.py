"""Segregated Repository & Unit-of-Work Ports (ISP & DIP)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Protocol

from app.domain.erp_scanner import ExpectedPattern
from app.domain.models import AuditEntry, Expense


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


class ExpectedPatternRepo(Protocol):
    def add(self, *, pattern_type: str, pattern_value: str, reason: str, created_by: str) -> ExpectedPattern: ...
    def list_all(self) -> List[ExpectedPattern]: ...
    def delete(self, pattern_id: str) -> bool: ...


class UnitOfWork(Protocol):
    expenses_read: ExpenseReadRepo
    expenses_write: ExpenseWriteRepo
    audit_ledger: AuditLedgerRepo
    expected_patterns: ExpectedPatternRepo

    def __enter__(self) -> "UnitOfWork": ...
    def __exit__(self, exc_type, exc_val, exc_tb) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
