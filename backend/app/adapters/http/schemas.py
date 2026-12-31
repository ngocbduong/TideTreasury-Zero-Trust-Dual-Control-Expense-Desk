"""Request bodies, and the limits a value must meet before any service sees it."""

from __future__ import annotations

from typing import Annotated, List, Optional

from pydantic import AfterValidator, BaseModel, Field, StringConstraints

from app.adapters.http.examples import SAMPLE_CYCLE_CSV, SAMPLE_JET_CSV, SAMPLE_SOD_CSV, SAMPLE_TB_CSV
from app.domain.csv_input import MAX_NUMBER
from app.domain.models import MAX_AMOUNT, MIN_AMOUNT, Priority
from app.domain.text import has_hidden, match_key


def _one_line(value: str) -> str:
    value = value.strip()
    if has_hidden(value):
        raise ValueError("Remove line breaks and invisible characters.")
    return value


def _named(value: str) -> str:
    value = _one_line(value)
    if not match_key(value):
        raise ValueError("Enter at least one letter or digit.")
    return value


def _account(value: str) -> str:
    value = _named(value)
    if not value.isascii() or len(match_key(value)) < 4:
        raise ValueError("An account has at least four letters A-Z or digits, and no other alphabet.")
    return value


def _paragraph(value: str) -> str:
    if has_hidden(value, allowed="\n\r\t"):
        raise ValueError("Remove invisible characters.")
    return value


# An approver decides by reading these values, so they must contain what they seem to contain
OneLine = Annotated[str, AfterValidator(_one_line)]
Named = Annotated[str, AfterValidator(_named)]
Account = Annotated[str, AfterValidator(_account)]
Paragraph = Annotated[str, AfterValidator(_paragraph)]


class SubmitExpenseRequest(BaseModel):
    payee: Named = Field(..., min_length=1, max_length=120)
    iban_or_account: Account = Field(..., min_length=4, max_length=64)
    amount: float = Field(..., ge=MIN_AMOUNT, le=MAX_AMOUNT, allow_inf_nan=False)
    currency: str = Field(default="USD", min_length=3, max_length=6)
    category: OneLine = Field(default="Operations", max_length=80)
    priority: Priority = Priority.STANDARD
    invoice_ref: Named = Field(..., min_length=1, max_length=80)
    purpose: Paragraph = Field(default="", max_length=500)


class ConfirmDraftRequest(BaseModel):
    payee: Named = Field(..., min_length=1, max_length=120)
    iban_or_account: Account = Field(..., min_length=4, max_length=64)
    amount: float = Field(..., ge=MIN_AMOUNT, le=MAX_AMOUNT, allow_inf_nan=False)
    currency: str = Field(..., min_length=3, max_length=6)
    category: OneLine = Field(..., max_length=80)
    invoice_ref: Named = Field(..., min_length=1, max_length=80)
    purpose: Paragraph = Field(default="", max_length=500)
    priority: Priority = Priority.STANDARD
    reviewed_fields: List[str] = Field(default_factory=list, max_length=10)


# ECDSA P-384 as Web Crypto returns it (96 bytes), followed by ML-DSA-65 (3309 bytes)
SignatureHex = Annotated[str, StringConstraints(pattern="^[0-9a-f]+$", min_length=6810, max_length=6810)]
# ECDSA P-256, from an older version
OutdatedSignatureHex = Annotated[str, StringConstraints(pattern="^[0-9a-f]{128}$")]


class SignExpenseRequest(BaseModel):
    signature: SignatureHex
    # The newest log entry that the approver's browser has checked
    log_seq: int = Field(..., ge=1, le=2**53)
    log_hash: Annotated[str, StringConstraints(pattern="^(v2:)?[0-9a-f]{64}$")]


class EnrolKeyRequest(BaseModel):
    public_key: str = Field(..., min_length=80, max_length=3000)
    proof: SignatureHex
    # Made with the person's P-256 key when the new key replaces it
    replacement: Optional[OutdatedSignatureHex] = None


class RevokeKeyRequest(BaseModel):
    signature: SignatureHex


class RejectExpenseRequest(BaseModel):
    reason: Annotated[Paragraph, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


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
    performance_materiality: float = Field(default=10_000.0, gt=0, le=MAX_NUMBER)
    clearly_trivial: float = Field(default=500.0, ge=0, le=MAX_NUMBER)


class ExpectedPatternRequest(BaseModel):
    pattern_type: str = Field(..., pattern="^(VENDOR_ACCOUNT|USER_ACCOUNT|DOC_RULE)$")
    pattern_value: Named = Field(..., min_length=2, max_length=120)
    reason: OneLine = Field(default="Verified recurring business pattern", max_length=300)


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
    performance_materiality: float = Field(default=10_000.0, gt=0, le=MAX_NUMBER)
    clearly_trivial: float = Field(default=500.0, ge=0, le=MAX_NUMBER)
    fiscal_year_end: str = Field(default="2026-12-31", pattern=r"^\d{4}-\d{2}-\d{2}$")
    selected_cycles: Optional[List[str]] = Field(default=None)
