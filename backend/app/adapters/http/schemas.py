"""Request bodies, and the limits a value must meet before any service sees it."""

from __future__ import annotations

from typing import Annotated, List, Optional

from pydantic import BaseModel, Field, StringConstraints

from app.adapters.http.examples import SAMPLE_CYCLE_CSV, SAMPLE_JET_CSV, SAMPLE_SOD_CSV, SAMPLE_TB_CSV
from app.domain.models import Priority


class SubmitExpenseRequest(BaseModel):
    payee: str = Field(..., min_length=1, max_length=120)
    iban_or_account: str = Field(..., min_length=4, max_length=64)
    amount: float = Field(..., gt=0, allow_inf_nan=False)
    currency: str = Field(default="USD", min_length=3, max_length=6)
    category: str = Field(default="Operations", max_length=80)
    priority: Priority = Priority.STANDARD
    invoice_ref: str = Field(..., min_length=1, max_length=80)
    purpose: str = Field(default="", max_length=500)


class ConfirmDraftRequest(BaseModel):
    payee: str = Field(..., min_length=1, max_length=120)
    iban_or_account: str = Field(..., min_length=4, max_length=64)
    amount: float = Field(..., gt=0, allow_inf_nan=False)
    currency: str = Field(..., min_length=3, max_length=6)
    category: str = Field(..., max_length=80)
    invoice_ref: str = Field(..., min_length=1, max_length=80)
    purpose: str = Field(default="", max_length=500)
    priority: Priority = Priority.STANDARD
    reviewed_fields: List[str] = Field(default_factory=list, max_length=10)


# ECDSA P-256 as Web Crypto returns it: r and s, 32 bytes each
SignatureHex = Annotated[str, StringConstraints(pattern="^[0-9a-f]{128}$")]


class SignExpenseRequest(BaseModel):
    signature: SignatureHex


class EnrolKeyRequest(BaseModel):
    public_key: str = Field(..., min_length=80, max_length=400)
    proof: SignatureHex


class RejectExpenseRequest(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class CsvScanRequest(BaseModel):
    csv_content: str = Field(
        ...,
        min_length=10,
        max_length=2_000_000,
        examples=[SAMPLE_SOD_CSV],
    )


class JournalScanRequest(BaseModel):
    csv_content: str = Field(
        ...,
        min_length=10,
        max_length=2_000_000,
        examples=[SAMPLE_JET_CSV],
    )
    performance_materiality: float = Field(default=10_000.0, gt=0)
    clearly_trivial: float = Field(default=500.0, ge=0)


class ExpectedPatternRequest(BaseModel):
    pattern_type: str = Field(..., pattern="^(VENDOR_ACCOUNT|USER_ACCOUNT|DOC_RULE)$")
    pattern_value: str = Field(..., min_length=2, max_length=120)
    reason: str = Field(default="Verified recurring business pattern", max_length=300)


class AuditSamplingRequest(BaseModel):
    csv_content: str = Field(
        ...,
        min_length=10,
        max_length=2_000_000,
        examples=[SAMPLE_JET_CSV],
    )
    sample_size: int = Field(default=3, ge=1, le=500)
    seed: int = Field(default=42)


class AnalyticalReviewRequest(BaseModel):
    csv_content: str = Field(
        ...,
        min_length=10,
        max_length=2_000_000,
        examples=[SAMPLE_TB_CSV],
    )
    benchmark: str = Field(default="revenue", pattern="^(pbt|revenue|total_assets)$")
    pct_threshold: float = Field(default=15.0, ge=1.0, le=100.0)


class CycleAuditRequest(BaseModel):
    csv_content: str = Field(
        ...,
        min_length=10,
        max_length=2_000_000,
        examples=[SAMPLE_CYCLE_CSV],
    )
    performance_materiality: float = Field(default=10_000.0, gt=0)
    clearly_trivial: float = Field(default=500.0, ge=0)
    fiscal_year_end: str = Field(default="2026-12-31", pattern=r"^\d{4}-\d{2}-\d{2}$")
    selected_cycles: Optional[List[str]] = Field(default=None)
