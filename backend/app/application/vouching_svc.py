"""Application Service for Local Zero-LLM Document Vouching (ISA 500 Audit Evidence)."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from typing import Callable, Optional

from app.adapters.ocr_adapter import LocalOcrAdapter
from app.domain.models import Actor
from app.domain.vouching import DocumentVouchingEngine, VouchingReport
from app.ports.repositories import UnitOfWork


class VouchingService:
    """Extracts invoice text locally, vouches against GL/MUS record, and logs immutable proof."""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        ocr_adapter: LocalOcrAdapter | None = None,
        engine: DocumentVouchingEngine | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._ocr = ocr_adapter or LocalOcrAdapter()
        self._engine = engine or DocumentVouchingEngine()

    def vouch_document(
        self,
        *,
        filename: str,
        raw_bytes: bytes,
        actor: Actor,
        expected_doc_number: str,
        expected_amount: float,
        expected_date: Optional[str] = None,
        expected_iban: Optional[str] = None,
        ocr_text_override: Optional[str] = None,
    ) -> VouchingReport:
        if ocr_text_override is not None and ocr_text_override.strip():
            raw_text = ocr_text_override
            engine_name = "provided-ocr-text"
            digest = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
        else:
            digest = hashlib.sha256(raw_bytes).hexdigest()
            raw_text, engine_name = self._ocr.extract_text(filename, raw_bytes)

        report = self._engine.vouch(
            raw_text=raw_text,
            filename=filename,
            ocr_engine=engine_name,
            expected_doc_number=expected_doc_number,
            expected_amount=expected_amount,
            expected_date=expected_date,
            expected_iban=expected_iban,
        )
        report = replace(report, file_sha256=digest)

        rule_ids = [m.rule_id for m in report.mismatches]
        with self._uow_factory() as uow:
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="DOCUMENT_VOUCHING_OCR",
                expense_id=None,
                details=(
                    f"Vouched '{filename}' ({engine_name}, SHA-256: {digest[:12]}...) against "
                    f"{expected_doc_number} (€{expected_amount:,.2f}). Verdict={report.verdict}, "
                    f"Mismatches={rule_ids}."
                ),
                verified=True,
                metadata={
                    "file_sha256": digest,
                    "expected_doc_number": expected_doc_number,
                    "verdict": report.verdict,
                    "mismatches": rule_ids,
                },
            )
            uow.commit()
        return report
