"""Application Service for Detective ERP/SAP Audit Scanning (GoBD-logged)."""

from __future__ import annotations

import hashlib
from typing import Callable

from app.domain.erp_scanner import (
    JournalAuditEngine,
    SapSoDScanner,
    ScanReport,
    parse_journal_entries_csv,
    parse_sap_sod_csv,
)
from app.domain.models import Actor
from app.ports.repositories import UnitOfWork


class ErpScannerService:
    """Runs SAP SoD & Journal Entry Testing scans and records immutable audit proof."""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        sod_scanner: SapSoDScanner | None = None,
        jet_engine: JournalAuditEngine | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._sod = sod_scanner or SapSoDScanner()
        self._jet = jet_engine or JournalAuditEngine()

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

    def scan_journal_entries(self, csv_text: str, actor: Actor) -> ScanReport:
        digest = hashlib.sha256(csv_text.encode("utf-8")).hexdigest()
        entries = parse_journal_entries_csv(csv_text)
        findings = self._jet.scan(entries)
        report = ScanReport(
            scan_type="ERP_JOURNAL_ENTRY_TESTING",
            records_analyzed=len(entries),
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
                action="ERP_SCAN_JOURNAL_ENTRIES",
                expense_id=None,
                details=(
                    f"Scanned {report.records_analyzed} ERP journal entries (SHA-256: {digest[:12]}...). "
                    f"Findings: {report.findings_count} (CRITICAL={report.critical_count}, HIGH={report.high_count})."
                ),
                verified=True,
                metadata={"input_sha256": digest, "findings_count": report.findings_count},
            )
            uow.commit()
        return report
