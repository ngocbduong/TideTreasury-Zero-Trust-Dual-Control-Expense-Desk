"""Local Zero-LLM Document Vouching Domain Engine (ISA 500 Audit Evidence).

Pure Python, 100% deterministic & explainable — zero LLM calls, immune to prompt injection.
Parses OCR text from supporting invoices/receipts and compares extracted fields against
General Ledger / MUS Sample / Expense records to detect DOC-MISMATCH anomalies.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional


@dataclass(frozen=True)
class ExtractedInvoiceFields:
    invoice_number: Optional[str]
    invoice_date: Optional[str]
    total_amount: Optional[float]
    currency: Optional[str]
    iban: Optional[str]
    raw_text_preview: str


@dataclass(frozen=True)
class VouchingMismatch:
    rule_id: str                # DOC-MISMATCH-AMOUNT, DOC-MISMATCH-IBAN, DOC-MISMATCH-DATE, DOC-MISMATCH-REF
    severity: str               # CRITICAL, HIGH, MEDIUM
    assertion: str              # Accuracy, Existence/Occurrence, Cut-off
    compliance_ref: str
    expected_value: str
    extracted_value: str
    summary: str


@dataclass(frozen=True)
class VouchingReport:
    expected_doc_number: str
    filename: str
    ocr_engine: str
    verdict: str                # MATCHED, MISMATCH, NEEDS_REVIEW
    extracted: ExtractedInvoiceFields
    mismatches: List[VouchingMismatch]
    file_sha256: str = ""
    details: Dict[str, object] = field(default_factory=dict)


def _parse_european_or_us_amount(raw: str) -> Optional[float]:
    cleaned = raw.strip().replace(" ", "")
    if not cleaned:
        return None
    # European format: 12.345,67 -> 12345.67
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts[-1]) == 2:
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


class DeterministicInvoiceParser:
    """Regex-based deterministic extractor for international/EU invoices (zero LLM)."""

    _INV_NO_RE = re.compile(
        r"\b(?:invoice\s*(?:no\.?|number|#|ref)|document\s*(?:no\.?|#)|inv\.?\s*#)\s*[:\-]?\s*([A-Z0-9][A-Z0-9\-/]{3,24})",
        re.IGNORECASE,
    )
    _ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
    _EU_DATE_RE = re.compile(r"\b(\d{2})[./](\d{2})[./](20\d{2})\b")
    _TOTAL_RE = re.compile(
        r"(?:grand\s+total|total\s+due|total\s+amount|amount\s+due|invoice\s+total|total)\s*[:\-]?\s*"
        r"(?:EUR|USD|GBP|CHF|€|\$|£)?\s*([0-9]{1,3}(?:[.,\s][0-9]{3})*(?:[.,][0-9]{2})|[0-9]+(?:[.,][0-9]{2}))",
        re.IGNORECASE,
    )
    _CURRENCY_RE = re.compile(r"\b(EUR|USD|GBP|CHF)\b|([€$£])")
    _IBAN_RE = re.compile(r"\b([A-Z]{2}\d{2}[A-Z0-9]{11,28})\b")

    def parse(self, text: str) -> ExtractedInvoiceFields:
        content = text or ""

        inv_match = self._INV_NO_RE.search(content)
        invoice_number = inv_match.group(1).strip().upper() if inv_match else None

        invoice_date: Optional[str] = None
        iso_m = self._ISO_DATE_RE.search(content)
        if iso_m:
            invoice_date = iso_m.group(1)
        else:
            eu_m = self._EU_DATE_RE.search(content)
            if eu_m:
                d, m, y = eu_m.group(1), eu_m.group(2), eu_m.group(3)
                invoice_date = f"{y}-{m}-{d}"

        total_amount: Optional[float] = None
        total_matches = list(self._TOTAL_RE.finditer(content))
        if total_matches:
            # Prefer the last "Total" occurrence (usually Grand Total at bottom of invoice)
            total_amount = _parse_european_or_us_amount(total_matches[-1].group(1))

        currency: Optional[str] = None
        cur_m = self._CURRENCY_RE.search(content)
        if cur_m:
            sym_map = {"€": "EUR", "$": "USD", "£": "GBP"}
            currency = cur_m.group(1) or sym_map.get(cur_m.group(2) or "", "EUR")

        iban_m = self._IBAN_RE.search(content.replace(" ", ""))
        iban = iban_m.group(1).upper() if iban_m else None

        return ExtractedInvoiceFields(
            invoice_number=invoice_number,
            invoice_date=invoice_date,
            total_amount=total_amount,
            currency=currency,
            iban=iban,
            raw_text_preview=content.strip()[:400],
        )


class DocumentVouchingEngine:
    """Compares OCR-extracted invoice fields against booked GL / MUS Sample values (ISA 500)."""

    def __init__(self, parser: Optional[DeterministicInvoiceParser] = None) -> None:
        self._parser = parser or DeterministicInvoiceParser()

    def vouch(
        self,
        *,
        raw_text: str,
        filename: str,
        ocr_engine: str,
        expected_doc_number: str,
        expected_amount: float,
        expected_date: Optional[str] = None,
        expected_iban: Optional[str] = None,
        amount_tolerance: float = 1.0,
    ) -> VouchingReport:
        extracted = self._parser.parse(raw_text)
        mismatches: List[VouchingMismatch] = []

        # 1. Amount Accuracy Check
        if extracted.total_amount is None:
            mismatches.append(
                VouchingMismatch(
                    rule_id="DOC-MISSING-AMOUNT",
                    severity="HIGH",
                    assertion="Accuracy",
                    compliance_ref="ISA 500 (Audit Evidence Sufficiency)",
                    expected_value=f"€{expected_amount:,.2f}",
                    extracted_value="NOT_FOUND",
                    summary="Could not extract a total invoice amount from the uploaded document.",
                )
            )
        elif abs(extracted.total_amount - expected_amount) > max(amount_tolerance, abs(expected_amount) * 0.005):
            diff = round(extracted.total_amount - expected_amount, 2)
            mismatches.append(
                VouchingMismatch(
                    rule_id="DOC-MISMATCH-AMOUNT",
                    severity="CRITICAL",
                    assertion="Accuracy",
                    compliance_ref="ISA 500 / ISA 240 (Supporting Document Amount Mismatch)",
                    expected_value=f"€{expected_amount:,.2f}",
                    extracted_value=f"€{extracted.total_amount:,.2f}",
                    summary=(
                        f"Invoice total (€{extracted.total_amount:,.2f}) does not match booked GL amount "
                        f"(€{expected_amount:,.2f}) — variance of €{diff:+,.2f}."
                    ),
                )
            )

        # 2. IBAN / Payment Diversion Fraud Check
        if expected_iban and expected_iban.strip():
            exp_iban = expected_iban.strip().replace(" ", "").upper()
            if extracted.iban and extracted.iban != exp_iban:
                mismatches.append(
                    VouchingMismatch(
                        rule_id="DOC-MISMATCH-IBAN",
                        severity="CRITICAL",
                        assertion="Existence/Occurrence",
                        compliance_ref="ISA 240 / EU DORA (Vendor IBAN Payment Diversion)",
                        expected_value=exp_iban,
                        extracted_value=extracted.iban,
                        summary=(
                            f"Invoice IBAN ({extracted.iban}) differs from booked/payee IBAN ({exp_iban}) "
                            f"— critical vendor payment diversion / invoice tampering indicator."
                        ),
                    )
                )

        # 3. Cut-off / Posting Date Variance Check
        if expected_date and extracted.invoice_date:
            try:
                d_exp = date.fromisoformat(expected_date.strip()[:10])
                d_ext = date.fromisoformat(extracted.invoice_date.strip()[:10])
                day_diff = abs((d_ext - d_exp).days)
                cross_year = d_exp.year != d_ext.year
                if cross_year or day_diff > 15:
                    mismatches.append(
                        VouchingMismatch(
                            rule_id="DOC-MISMATCH-DATE",
                            severity="CRITICAL" if cross_year else "HIGH",
                            assertion="Cut-off",
                            compliance_ref="IFRS 15 / IAS 1 (Period Cut-off Vouching)",
                            expected_value=str(d_exp),
                            extracted_value=str(d_ext),
                            summary=(
                                f"Invoice date ({d_ext}) differs from booked posting date ({d_exp}) by {day_diff} days"
                                + (" and crosses fiscal year-end!" if cross_year else ".")
                            ),
                        )
                    )
            except ValueError:
                pass

        # 4. Invoice Reference Check (only if doc_number looks like an invoice reference)
        if expected_doc_number and extracted.invoice_number:
            exp_ref = expected_doc_number.strip().upper()
            if exp_ref not in extracted.invoice_number and extracted.invoice_number not in exp_ref:
                mismatches.append(
                    VouchingMismatch(
                        rule_id="DOC-MISMATCH-REF",
                        severity="MEDIUM",
                        assertion="Existence/Occurrence",
                        compliance_ref="ISA 500 (Document Traceability)",
                        expected_value=exp_ref,
                        extracted_value=extracted.invoice_number,
                        summary=f"Invoice reference '{extracted.invoice_number}' does not match booked reference '{exp_ref}'.",
                    )
                )

        if not mismatches:
            verdict = "MATCHED"
        elif any(m.severity in {"CRITICAL", "HIGH"} for m in mismatches):
            verdict = "MISMATCH"
        else:
            verdict = "NEEDS_REVIEW"

        return VouchingReport(
            expected_doc_number=expected_doc_number,
            filename=filename,
            ocr_engine=ocr_engine,
            verdict=verdict,
            extracted=extracted,
            mismatches=mismatches,
        )
