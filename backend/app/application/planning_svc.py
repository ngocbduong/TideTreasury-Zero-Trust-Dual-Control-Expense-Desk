"""Application Service for Audit Planning & Preliminary Analytical Review (ISA 315/320/520)."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from typing import Callable

from app.domain.analytical_review import (
    AnalyticalReviewReport,
    PreliminaryAnalyticalEngine,
    parse_trial_balance_csv,
)
from app.domain.models import Actor
from app.ports.repositories import UnitOfWork


class PlanningService:
    """Executes TB integrity, materiality, flux analysis & scoping, and logs immutable audit proof."""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        engine: PreliminaryAnalyticalEngine | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._engine = engine or PreliminaryAnalyticalEngine()

    def run_analytical_review(
        self,
        csv_text: str,
        actor: Actor,
        *,
        benchmark: str = "revenue",
        pct_threshold: float = 15.0,
    ) -> AnalyticalReviewReport:
        digest = hashlib.sha256(csv_text.encode("utf-8")).hexdigest()
        rows = parse_trial_balance_csv(csv_text)
        report = self._engine.analyze(rows, benchmark=benchmark, pct_threshold=pct_threshold)
        report = replace(report, input_sha256=digest)

        high_cycles = [s.audit_cycle for s in report.scoping if s.risk_level == "HIGH"]
        with self._uow_factory() as uow:
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="PLANNING_ANALYTICAL_REVIEW",
                expense_id=None,
                details=(
                    f"Ran ISA 315/320/520 Analytical Review on {report.records_analyzed} TB accounts "
                    f"(SHA-256: {digest[:12]}...). OM={report.materiality.overall_materiality:,.2f}, "
                    f"PM={report.materiality.performance_materiality:,.2f}, "
                    f"Significant Variances={report.significant_variances_count}, High-Risk Cycles={high_cycles}."
                ),
                verified=True,
                metadata={
                    "input_sha256": digest,
                    "overall_materiality": report.materiality.overall_materiality,
                    "performance_materiality": report.materiality.performance_materiality,
                    "clearly_trivial": report.materiality.clearly_trivial,
                    "high_risk_cycles": high_cycles,
                },
            )
            uow.commit()
        return report
