"""Segregated Repository & Unit-of-Work Ports (ISP & DIP)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Protocol

from app.domain.models import AuditEntry, Expense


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


class UnitOfWork(Protocol):
    expenses_read: ExpenseReadRepo
    expenses_write: ExpenseWriteRepo
    audit_ledger: AuditLedgerRepo

    def __enter__(self) -> "UnitOfWork": ...
    def __exit__(self, exc_type, exc_val, exc_tb) -> None: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
