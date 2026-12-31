"""Application Service for Local Zero-LLM Single & Batch Document Vouching (ISA 500)."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from app.domain.models import Actor
from app.domain.vouching import (
    BatchVouchingSummary,
    DocumentVouchingEngine,
    ExtractedInvoiceFields,
    OcrTextBox,
    VouchingMismatch,
    VouchingReport,
    synthetic_boxes_from_text,
)
from app.ports.repositories import UnitOfWork
from app.ports.services import DocumentBoxesPort


class VouchingService:
    """Extracts invoice text & bounding boxes locally, vouches single/batch against MUS, and logs immutable proof."""

    def __init__(
        self,
        uow_factory: Callable[[], UnitOfWork],
        documents: DocumentBoxesPort,
        engine: DocumentVouchingEngine | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._documents = documents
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
            boxes: List[OcrTextBox] = synthetic_boxes_from_text(raw_text)
            engine_name = "provided-ocr-text"
            digest = hashlib.sha256(raw_text.encode("utf-8")).hexdigest()
        else:
            digest = hashlib.sha256(raw_bytes).hexdigest()
            raw_text, boxes, engine_name = self._documents.extract_with_boxes(filename, raw_bytes)

        report = self._engine.vouch(
            raw_text=raw_text,
            filename=filename,
            ocr_engine=engine_name,
            expected_doc_number=expected_doc_number,
            expected_amount=expected_amount,
            expected_date=expected_date,
            expected_iban=expected_iban,
            boxes=boxes,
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
                    f"Snips={len(report.snips)}, Mismatches={rule_ids}."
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

    def vouch_batch(
        self,
        *,
        samples: Sequence[Dict[str, object]],
        documents: Sequence[Tuple[str, bytes]],
        actor: Actor,
    ) -> BatchVouchingSummary:
        """Auto-matches a batch of uploaded invoices against a list of MUS sample records."""
        parsed_docs: List[Tuple[str, str, str, List[OcrTextBox], str]] = []
        for fname, raw_bytes in documents:
            digest = hashlib.sha256(raw_bytes).hexdigest()
            raw_text, boxes, engine_name = self._documents.extract_with_boxes(fname, raw_bytes)
            parsed_docs.append((fname, digest, raw_text, boxes, engine_name))

        used_indices: set[int] = set()
        results: List[VouchingReport] = []

        for sample in samples:
            doc_no = str(sample.get("doc_number") or "").strip()
            exp_amt = float(sample.get("amount") or 0.0)
            exp_date = str(sample.get("posting_date") or "")[:10] or None
            exp_iban = str(sample.get("iban") or "") or None

            # Auto-match priority: 1) doc_number in OCR text or filename, 2) unused doc with exact amount
            matched_idx: Optional[int] = None
            doc_upper = doc_no.upper()
            for idx, (fname, _, raw_text, _, _) in enumerate(parsed_docs):
                if idx in used_indices:
                    continue
                if doc_upper and (doc_upper in fname.upper() or doc_upper in raw_text.upper()):
                    matched_idx = idx
                    break

            if matched_idx is None:
                results.append(
                    VouchingReport(
                        expected_doc_number=doc_no,
                        filename="(No matching file uploaded)",
                        ocr_engine="none",
                        verdict="MISSING_SUPPORT",
                        extracted=ExtractedInvoiceFields(None, None, None, None, None, ""),
                        mismatches=[
                            VouchingMismatch(
                                rule_id="DOC-MISSING-SUPPORT",
                                severity="HIGH",
                                assertion="Existence/Occurrence",
                                compliance_ref="ISA 500 (Missing Supporting Audit Evidence)",
                                expected_value=f"{doc_no} (€{exp_amt:,.2f})",
                                extracted_value="NOT_UPLOADED",
                                summary=f"No supporting invoice matched sample {doc_no} (€{exp_amt:,.2f}).",
                            )
                        ],
                    )
                )
                continue

            used_indices.add(matched_idx)
            fname, digest, raw_text, boxes, engine_name = parsed_docs[matched_idx]
            rep = self._engine.vouch(
                raw_text=raw_text,
                filename=fname,
                ocr_engine=engine_name,
                expected_doc_number=doc_no,
                expected_amount=exp_amt,
                expected_date=exp_date,
                expected_iban=exp_iban,
                boxes=boxes,
            )
            results.append(replace(rep, file_sha256=digest))

        matched_cnt = sum(1 for r in results if r.verdict == "MATCHED")
        mismatch_cnt = sum(1 for r in results if r.verdict == "MISMATCH")
        review_cnt = sum(1 for r in results if r.verdict == "NEEDS_REVIEW")
        missing_cnt = sum(1 for r in results if r.verdict == "MISSING_SUPPORT")

        with self._uow_factory() as uow:
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="BATCH_DOCUMENT_VOUCHING",
                expense_id=None,
                details=(
                    f"Batch-vouched {len(documents)} invoice(s) against {len(samples)} MUS sample(s): "
                    f"MATCHED={matched_cnt}, MISMATCH={mismatch_cnt}, NEEDS_REVIEW={review_cnt}, MISSING={missing_cnt}."
                ),
                verified=True,
                metadata={
                    "total_samples": len(samples),
                    "matched": matched_cnt,
                    "mismatched": mismatch_cnt,
                    "needs_review": review_cnt,
                    "missing": missing_cnt,
                },
            )
            uow.commit()

        return BatchVouchingSummary(
            total_samples=len(samples),
            matched_count=matched_cnt,
            mismatch_count=mismatch_cnt,
            needs_review_count=review_cnt,
            missing_support_count=missing_cnt,
            results=results,
        )
