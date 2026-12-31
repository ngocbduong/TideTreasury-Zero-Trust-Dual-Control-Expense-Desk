"""Evidence Exporter Adapters (Open/Closed Principle: add PDF/XBRL without editing AuditService)."""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Sequence, Tuple

from app.domain.models import AuditEntry, Expense

# Where a spreadsheet may start a cell: Excel splits at commas or semicolons, depending on the country
_FORMULA_START = re.compile(r"(^|[,;\t\r\n]\s*)(?=[=+\-@])")


def _as_text(value: object) -> object:
    """An apostrophe in front keeps a spreadsheet from running text as a formula."""
    return _FORMULA_START.sub(r"\1'", value) if isinstance(value, str) else value


class JsonEvidenceExporter:
    content_type = "application/json"
    file_extension = "json"

    def export(
        self,
        expenses: Sequence[Expense],
        entries: Sequence[AuditEntry],
        integrity_valid: bool,
        root_hash: str,
        mismatched: Sequence[str],
    ) -> Tuple[str, bytes]:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        payload = {
            "schema": "tidetreasury-audit-evidence-v2",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "compliance_frameworks": [
                "SOX 404 / ITGC",
                "IFRS Financial Reporting Controls",
                "ISA 240 / ISA 530",
                "ISO/IEC 27001 A.5/A.8",
                "EU DORA",
            ],
            "integrity": {
                "chain_valid": integrity_valid,
                "total_entries": len(entries),
                "root_hash": root_hash,
                "requests_not_matching_log": list(mismatched),
            },
            "expenses": [asdict(e) for e in expenses],
            "audit_ledger": [asdict(a) for a in entries],
        }
        return f"tidetreasury_evidence_{ts}.json", json.dumps(payload, indent=2, default=str).encode("utf-8")


class CsvEvidenceExporter:
    content_type = "text/csv"
    file_extension = "csv"

    def export(
        self,
        expenses: Sequence[Expense],
        entries: Sequence[AuditEntry],
        integrity_valid: bool,
        root_hash: str,
        mismatched: Sequence[str],
    ) -> Tuple[str, bytes]:
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["# TideTreasury Audit Evidence Pack", f"chain_valid={integrity_valid}", f"root_hash={root_hash}"])
        writer.writerow(["seq_id", "timestamp", "actor_id", "actor_name", "action", "expense_id", "verified", "prev_hash", "entry_hash", "details"])
        for a in entries:
            writer.writerow([_as_text(value) for value in (
                a.seq_id, a.timestamp, a.actor_id, a.actor_name, a.action,
                a.expense_id or "", a.verified, a.prev_hash, a.entry_hash, a.details,
            )])
        return f"tidetreasury_audit_ledger_{ts}.csv", buf.getvalue().encode("utf-8")
