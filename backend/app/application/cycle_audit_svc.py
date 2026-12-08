"""Application Service for Audit Cycle & Assertions Substantive Testing (ISA 330 / IFRS)."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from typing import Callable, Optional, Sequence

from app.domain.cycle_assertions import (
    CycleAssertionAuditEngine,
    CycleAuditReport,
    parse_cycle_transactions_csv,
)
from app.domain.models import Actor
from app.ports.repositories import UnitOfWork


class CycleAuditService:
    """Runs materiality-aware substantive tests across all 7 Audit Cycles and logs immutable proof."""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        engine: CycleAssertionAuditEngine | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._engine = engine or CycleAssertionAuditEngine()

    def run_cycle_audit(
        self,
        csv_text: str,
        actor: Actor,
        *,
        performance_materiality: float = 10_000.0,
        clearly_trivial: float = 500.0,
        fiscal_year_end: str = "2026-12-31",
        selected_cycles: Optional[Sequence[str]] = None,
    ) -> CycleAuditReport:
        digest = hashlib.sha256(csv_text.encode("utf-8")).hexdigest()
        rows = parse_cycle_transactions_csv(csv_text)
        report = self._engine.analyze(
            rows,
            performance_materiality=performance_materiality,
            clearly_trivial=clearly_trivial,
            fiscal_year_end=fiscal_year_end,
            selected_cycles=selected_cycles,
        )
        report = replace(report, input_sha256=digest)

        failed_cycles = [m.audit_cycle for m in report.matrix if m.status == "FAIL"]
        with self._uow_factory() as uow:
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="CYCLE_ASSERTION_AUDIT",
                expense_id=None,
                details=(
                    f"Ran ISA 330/IFRS Cycle & Assertion Audit on {report.records_analyzed} entries "
                    f"(SHA-256: {digest[:12]}..., PM=€{report.performance_materiality:,.2f}). "
                    f"Findings={report.findings_count} (Material={report.material_findings_count}, "
                    f"Critical={report.critical_count}), Failed Cycles={failed_cycles}."
                ),
                verified=True,
                metadata={
                    "input_sha256": digest,
                    "performance_materiality": report.performance_materiality,
                    "clearly_trivial": report.clearly_trivial,
                    "findings_count": report.findings_count,
                    "material_findings_count": report.material_findings_count,
                    "failed_cycles": failed_cycles,
                },
            )
            uow.commit()
        return report
