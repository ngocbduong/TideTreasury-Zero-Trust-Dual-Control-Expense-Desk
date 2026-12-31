"""Endpoints for auditors: the ledger, planning, scans, sampling and vouching.

They are plain functions on purpose. Scans and OCR keep the processor busy for seconds, so FastAPI has to run
them in its thread pool; an `async def` would make every other user wait.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict
from typing import Annotated, Any, List, Optional

from fastapi import APIRouter, Form, HTTPException, Query, Response, UploadFile

from app.adapters.file_ingestion import MAX_UPLOAD_BYTES, extract_csv_and_hash
from app.adapters.http.access import AuditUser, ControlUser, Services
from app.adapters.http.schemas import (
    AnalyticalReviewRequest,
    AuditSamplingRequest,
    CsvScanRequest,
    CycleAuditRequest,
    ExpectedPatternRequest,
    JournalScanRequest,
)
from app.adapters.ocr_adapter import MAX_DOC_BYTES
from app.domain.csv_input import MAX_NUMBER

router = APIRouter()

# The same limits as in the JSON requests. All of them also refuse NaN and infinity
Materiality = Annotated[float, Form(gt=0, le=MAX_NUMBER)]
Trivial = Annotated[float, Form(ge=0, le=MAX_NUMBER)]
Percent = Annotated[float, Form(ge=1, le=100)]


def _readable(value: Any) -> Any:
    """Entries of older versions may hold infinity, which JSON does not have. They cannot be changed any more."""
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    if isinstance(value, dict):
        return {k: _readable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_readable(v) for v in value]
    return value


# ── Ledger ──────────────────────────────────────────────────────────────


@router.get("/api/audit/ledger")
def list_ledger(services: Services, actor: AuditUser):
    return [_readable(asdict(a)) for a in services.audit_svc.list_ledger()]


@router.get("/api/audit/payloads")
def ledger_payloads(services: Services, actor: AuditUser, since: Annotated[int, Query(ge=1)] = 1):
    return services.audit_svc.ledger_payloads(since)


@router.get("/api/audit/verify")
def verify_ledger(services: Services, actor: AuditUser):
    return asdict(services.audit_svc.verify_integrity())


@router.get("/api/audit/export")
def export_evidence(services: Services, actor: AuditUser, fmt: str = "json"):
    try:
        filename, content_type, content = services.audit_svc.export_evidence_pack(fmt=fmt)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}
    return Response(content=content, media_type=content_type, headers=headers)


# ── Audit steps on pasted CSV ───────────────────────────────────────────


@router.post("/api/scanner/sap-sod")
def scan_sap_sod(body: CsvScanRequest, services: Services, actor: AuditUser):
    return asdict(services.scanner_svc.scan_sap_sod(body.csv_content, actor))


@router.post("/api/scanner/journal-entries")
def scan_journal_entries(body: JournalScanRequest, services: Services, actor: AuditUser):
    options = body.model_dump(exclude={"csv_content"})
    return asdict(services.scanner_svc.scan_journal_entries(body.csv_content, actor, **options))


@router.get("/api/scanner/expected-patterns")
def list_expected_patterns(services: Services, actor: AuditUser):
    return [asdict(p) for p in services.scanner_svc.list_expected_patterns()]


@router.post("/api/scanner/expected-patterns")
def add_expected_pattern(body: ExpectedPatternRequest, services: Services, actor: ControlUser):
    return asdict(services.scanner_svc.add_expected_pattern(**body.model_dump(), actor=actor))


@router.delete("/api/scanner/expected-patterns/{pattern_id}")
def delete_expected_pattern(pattern_id: str, services: Services, actor: ControlUser):
    if not services.scanner_svc.delete_expected_pattern(pattern_id, actor):
        raise HTTPException(status_code=404, detail="Expected pattern not found")
    return {"deleted": True, "pattern_id": pattern_id}


@router.post("/api/scanner/audit-sampling")
def run_audit_sampling(body: AuditSamplingRequest, services: Services, actor: AuditUser):
    options = body.model_dump(exclude={"csv_content"})
    return asdict(services.scanner_svc.run_audit_statistics(body.csv_content, actor, **options))


@router.post("/api/planning/analytical-review")
def run_analytical_review(body: AnalyticalReviewRequest, services: Services, actor: AuditUser):
    options = body.model_dump(exclude={"csv_content"})
    return asdict(services.planning_svc.run_analytical_review(body.csv_content, actor, **options))


@router.post("/api/audit/cycles/analyze")
def run_cycle_audit(body: CycleAuditRequest, services: Services, actor: AuditUser):
    options = body.model_dump(exclude={"csv_content"})
    return asdict(services.cycle_audit_svc.run_cycle_audit(body.csv_content, actor, **options))


# ── The same steps on uploaded .csv and .xlsx files, up to 50 MB ────────


def _csv_from(file: UploadFile) -> tuple[str, str]:
    # One byte over the limit is enough for the size check, without loading a huge file
    return extract_csv_and_hash(file.filename or "upload.csv", file.file.read(MAX_UPLOAD_BYTES + 1))


@router.post("/api/upload/planning/analytical-review")
def upload_analytical_review(
    file: UploadFile,
    services: Services,
    actor: AuditUser,
    benchmark: Annotated[str, Form()] = "revenue",
    pct_threshold: Percent = 15.0,
):
    csv_text, _ = _csv_from(file)
    return asdict(
        services.planning_svc.run_analytical_review(csv_text, actor, benchmark=benchmark, pct_threshold=pct_threshold)
    )


@router.post("/api/upload/audit/cycles/analyze")
def upload_cycle_audit(
    file: UploadFile,
    services: Services,
    actor: AuditUser,
    performance_materiality: Materiality = 10_000.0,
    clearly_trivial: Trivial = 500.0,
    fiscal_year_end: Annotated[str, Form()] = "2026-12-31",
    selected_cycles: Annotated[Optional[str], Form()] = None,
):
    csv_text, _ = _csv_from(file)
    cycles = [c.strip() for c in selected_cycles.split("|") if c.strip()] if selected_cycles else None
    return asdict(
        services.cycle_audit_svc.run_cycle_audit(
            csv_text,
            actor,
            performance_materiality=performance_materiality,
            clearly_trivial=clearly_trivial,
            fiscal_year_end=fiscal_year_end,
            selected_cycles=cycles,
        )
    )


@router.post("/api/upload/scanner/journal-entries")
def upload_journal_entries(
    file: UploadFile,
    services: Services,
    actor: AuditUser,
    performance_materiality: Materiality = 10_000.0,
    clearly_trivial: Trivial = 500.0,
    sample_size: Annotated[int, Form(ge=1, le=500)] = 5,
    seed: Annotated[int, Form()] = 42,
):
    csv_text, raw_sha256 = _csv_from(file)
    anomalies = services.scanner_svc.scan_journal_entries(
        csv_text, actor, performance_materiality=performance_materiality, clearly_trivial=clearly_trivial
    )
    sampling = services.scanner_svc.run_audit_statistics(csv_text, actor, sample_size=sample_size, seed=seed)
    return {
        "filename": file.filename,
        "raw_file_sha256": raw_sha256,
        "jet_report": asdict(anomalies),
        "sampling_report": asdict(sampling),
    }


@router.post("/api/upload/scanner/sap-sod")
def upload_sap_sod(file: UploadFile, services: Services, actor: AuditUser):
    csv_text, _ = _csv_from(file)
    return asdict(services.scanner_svc.scan_sap_sod(csv_text, actor))


# ── Vouching: does the invoice support the booking? ─────────────────────


@router.post("/api/vouching/verify")
def vouch_supporting_document(
    services: Services,
    actor: AuditUser,
    expected_doc_number: Annotated[str, Form()],
    expected_amount: Annotated[float, Form(ge=-MAX_NUMBER, le=MAX_NUMBER)],
    expected_date: Annotated[Optional[str], Form()] = None,
    expected_iban: Annotated[Optional[str], Form()] = None,
    ocr_text_override: Annotated[Optional[str], Form()] = None,
    file: Optional[UploadFile] = None,
):
    raw = file.file.read(MAX_DOC_BYTES + 1) if file else b""
    if not raw and not (ocr_text_override and ocr_text_override.strip()):
        raise HTTPException(status_code=400, detail="Provide either an uploaded file or ocr_text_override.")
    report = services.vouching_svc.vouch_document(
        filename=(file.filename if file else None) or "inline_invoice.txt",
        raw_bytes=raw,
        actor=actor,
        expected_doc_number=expected_doc_number,
        expected_amount=expected_amount,
        expected_date=expected_date,
        expected_iban=expected_iban,
        ocr_text_override=ocr_text_override,
    )
    return asdict(report)


def _samples_from(raw_json: str) -> List[dict]:
    try:
        samples = json.loads(raw_json)
        if not isinstance(samples, list) or not samples:
            raise ValueError("mus_samples_json must be a non-empty JSON array.")
        for sample in samples:
            if not isinstance(sample, dict) or not sample.get("doc_number"):
                raise ValueError("each sample must be an object with a doc_number.")
            if not abs(float(sample.get("amount") or 0.0)) <= MAX_NUMBER:  # also true for NaN
                raise ValueError("sample amount must be a finite number.")
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid mus_samples_json: {exc}") from exc
    return samples


@router.post("/api/vouching/batch")
def vouch_batch_documents(
    services: Services,
    actor: AuditUser,
    mus_samples_json: Annotated[str, Form()],
    files: List[UploadFile],
):
    samples = _samples_from(mus_samples_json)
    documents = [(f.filename or "invoice.txt", f.file.read(MAX_DOC_BYTES + 1)) for f in files]
    return asdict(services.vouching_svc.vouch_batch(samples=samples, documents=documents, actor=actor))
