"""Application Service for Detective ERP/SAP Audit Scanning (Immutable Ledger Logged)."""

from __future__ import annotations

import hashlib
import math
from typing import Callable, List

from app.domain.audit_statistics import (
    AuditStatisticsReport,
    MonetaryUnitSampler,
    StatisticalOutlierDetector,
    StratificationAnalyzer,
)
from app.domain.erp_scanner import (
    ExpectedPattern,
    JournalAuditEngine,
    SapSoDScanner,
    ScanReport,
    build_risk_triage_queue,
    parse_journal_entries_csv,
    parse_sap_sod_csv,
)
from app.domain.models import Actor
from app.ports.repositories import UnitOfWork


class ErpScannerService:
    """Runs SAP SoD, Journal Entry Testing (with False Positive Reduction), and ISA 530 Sampling."""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        sod_scanner: SapSoDScanner | None = None,
        jet_engine: JournalAuditEngine | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._sod = sod_scanner or SapSoDScanner()
        self._jet = jet_engine or JournalAuditEngine()
        self._mus = MonetaryUnitSampler()
        self._strat = StratificationAnalyzer()
        self._outliers = StatisticalOutlierDetector()

    def scan_sap_sod(self, csv_text: str, actor: Actor) -> ScanReport:
        digest = hashlib.sha256(csv_text.encode("utf-8")).hexdigest()
        rows = parse_sap_sod_csv(csv_text)
        findings = self._sod.scan(rows)
        report = ScanReport(
            scan_type="SAP_SOD_CONFLICTS",
            records_analyzed=len(rows),
            findings_count=len(findings),
            critical_count=sum(1 for f in findings if f.severity == "CRITICAL"),
            high_count=sum(1 for f in findings if f.severity == "HIGH"),
            input_sha256=digest,
            findings=findings,
        )
        with self._uow_factory() as uow:
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="ERP_SCAN_SAP_SOD",
                expense_id=None,
                details=(
                    f"Scanned {report.records_analyzed} SAP user-role rows (SHA-256: {digest[:12]}...). "
                    f"Findings: {report.findings_count} (CRITICAL={report.critical_count}, HIGH={report.high_count})."
                ),
                verified=True,
                metadata={"input_sha256": digest, "findings_count": report.findings_count},
            )
            uow.commit()
        return report

    def scan_journal_entries(
        self,
        csv_text: str,
        actor: Actor,
        *,
        performance_materiality: float = 10_000.0,
        clearly_trivial: float = 500.0,
    ) -> ScanReport:
        digest = hashlib.sha256(csv_text.encode("utf-8")).hexdigest()
        entries = parse_journal_entries_csv(csv_text)
        raw_findings = self._jet.scan(entries)

        with self._uow_factory() as uow:
            patterns = uow.expected_patterns.list_all()
            findings, triage, trivial_filtered, suppressed = build_risk_triage_queue(
                entries,
                raw_findings,
                performance_materiality=performance_materiality,
                clearly_trivial=clearly_trivial,
                expected_patterns=patterns,
            )
            report = ScanReport(
                scan_type="ERP_JOURNAL_ENTRY_TESTING",
                records_analyzed=len(entries),
                findings_count=len(findings),
                critical_count=sum(1 for f in findings if f.severity == "CRITICAL"),
                high_count=sum(1 for f in findings if f.severity == "HIGH"),
                input_sha256=digest,
                findings=findings,
                risk_triage=triage,
                trivial_filtered_count=trivial_filtered,
                suppressed_count=suppressed,
                performance_materiality=round(performance_materiality, 2),
                clearly_trivial=round(clearly_trivial, 2),
            )
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="ERP_SCAN_JOURNAL_ENTRIES",
                expense_id=None,
                details=(
                    f"Scanned {report.records_analyzed} ERP journal entries (SHA-256: {digest[:12]}...). "
                    f"Findings={report.findings_count}, TriageDocs={len(triage)}, "
                    f"TrivialFiltered={trivial_filtered}, Suppressed={suppressed}."
                ),
                verified=True,
                metadata={
                    "input_sha256": digest,
                    "findings_count": report.findings_count,
                    "trivial_filtered": trivial_filtered,
                    "suppressed": suppressed,
                },
            )
            uow.commit()
        return report

    def add_expected_pattern(
        self,
        *,
        pattern_type: str,
        pattern_value: str,
        reason: str,
        actor: Actor,
    ) -> ExpectedPattern:
        with self._uow_factory() as uow:
            pat = uow.expected_patterns.add(
                pattern_type=pattern_type,
                pattern_value=pattern_value,
                reason=reason,
                created_by=actor.name,
            )
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="EXPECTED_PATTERN_ADDED",
                expense_id=None,
                details=f"Marked {pat.pattern_type}={pat.pattern_value} as expected pattern ({pat.reason}).",
                verified=True,
                metadata={"pattern_id": pat.id, "pattern_type": pat.pattern_type, "pattern_value": pat.pattern_value},
            )
            uow.commit()
            return pat

    def list_expected_patterns(self) -> List[ExpectedPattern]:
        with self._uow_factory() as uow:
            return uow.expected_patterns.list_all()

    def delete_expected_pattern(self, pattern_id: str, actor: Actor) -> bool:
        with self._uow_factory() as uow:
            deleted = uow.expected_patterns.delete(pattern_id)
            if deleted:
                uow.audit_ledger.append(
                    actor_id=actor.id,
                    actor_name=actor.name,
                    action="EXPECTED_PATTERN_REMOVED",
                    expense_id=None,
                    details=f"Removed expected pattern {pattern_id} from false-positive whitelist.",
                    verified=True,
                    metadata={"pattern_id": pattern_id},
                )
                uow.commit()
            return deleted

    def run_audit_statistics(
        self,
        csv_text: str,
        actor: Actor,
        *,
        sample_size: int = 5,
        seed: int = 42,
    ) -> AuditStatisticsReport:
        digest = hashlib.sha256(csv_text.encode("utf-8")).hexdigest()
        entries = parse_journal_entries_csv(csv_text)
        vals = [abs(e.amount) for e in entries]
        total_val = sum(vals)
        mean_val = (total_val / len(vals)) if vals else 0.0
        std_val = math.sqrt(sum((v - mean_val) ** 2 for v in vals) / len(vals)) if vals else 0.0

        strata = self._strat.stratify(entries)
        mus = self._mus.sample(entries, sample_size=sample_size, seed=seed)
        outliers = self._outliers.detect(entries)

        report = AuditStatisticsReport(
            records_analyzed=len(entries),
            total_book_value=round(total_val, 2),
            mean_amount=round(mean_val, 2),
            std_amount=round(std_val, 2),
            strata=strata,
            mus_sample=mus,
            outliers=outliers,
            input_sha256=digest,
        )
        with self._uow_factory() as uow:
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="ERP_AUDIT_STATISTICS_MUS",
                expense_id=None,
                details=(
                    f"Ran ISA 530 MUS (n={mus.selected_count}/{mus.population_count}, interval={mus.sampling_interval}), "
                    f"Stratification, and IQR/Z-Score Outliers ({len(outliers)} flagged) on SHA-256 {digest[:12]}..."
                ),
                verified=True,
                metadata={"input_sha256": digest, "mus_selected": mus.selected_count, "outliers": len(outliers)},
            )
            uow.commit()
        return report
