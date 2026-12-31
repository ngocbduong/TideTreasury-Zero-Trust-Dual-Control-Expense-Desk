"""Local Zero-LLM Document Vouching Domain Engine (ISA 500 Audit Evidence).

Features DataSnipper-inspired capabilities running 100% locally & deterministically:
  - Spatial Coordinate (Layout-Aware) field extraction on OCR bounding boxes
  - Visual Snip Highlights (normalized [x, y, w, h] coordinates + OCR confidence)
  - Single & Batch Auto-Matching against MUS Sample tables
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, List, Optional, Sequence


@dataclass(frozen=True)
class OcrTextBox:
    text: str
    bbox: List[float]           # Normalized [x, y, w, h] in 0.0..1.0
    confidence: float = 1.0     # 0.0..1.0


@dataclass(frozen=True)
class SnipHighlight:
    field_name: str             # AMOUNT, IBAN, DATE, INVOICE_NO
    value: str
    status: str                 # MATCHED, MISMATCH, NOT_CHECKED
    bbox: List[float]           # Normalized [x, y, w, h]
    confidence: float
    source_text: str = ""       # The line the value was read from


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
    verdict: str                # MATCHED, MISMATCH, NEEDS_REVIEW, MISSING_SUPPORT
    extracted: ExtractedInvoiceFields
    mismatches: List[VouchingMismatch]
    snips: List[SnipHighlight] = field(default_factory=list)
    unchecked_fields: List[str] = field(default_factory=list)  # Not compared: a value was missing on one side
    low_confidence_warning: bool = False
    file_sha256: str = ""
    details: Dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class BatchVouchingSummary:
    total_samples: int
    matched_count: int
    mismatch_count: int
    needs_review_count: int
    missing_support_count: int
    results: List[VouchingReport]


def parse_amount(raw: str) -> Optional[float]:
    cleaned = re.sub(r"\s", "", raw)
    if not cleaned:
        return None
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


def synthetic_boxes_from_text(text: str) -> List[OcrTextBox]:
    """Generates normalized line-level bounding boxes for plain text / digital PDFs."""
    lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
    if not lines:
        return []
    step = min(0.08, 0.84 / max(len(lines), 1))
    boxes: List[OcrTextBox] = []
    for idx, ln in enumerate(lines):
        y = round(0.08 + idx * step, 4)
        w = round(min(0.86, max(0.25, len(ln) * 0.015)), 4)
        boxes.append(OcrTextBox(text=ln, bbox=[0.07, y, w, round(step * 0.72, 4)], confidence=1.0))
    return boxes


class DeterministicInvoiceParser:
    """Layout-Aware Spatial + Regex deterministic extractor for international/EU invoices (zero LLM)."""

    _INV_NO_RE = re.compile(
        r"(?:\b(?:invoice\s*(?:no\.?|number|#|ref)|rechnungs?\s*-?\s*(?:nummer|nr\.?)|document\s*(?:no\.?|#)|inv\.?\s*#"
        r"|facture\s*n\s*[°ºo]?\.?|n\s*[°ºo]\.?\s*(?:de\s*)?facture|num[ée]ro\s*de\s*facture"
        r"|(?:our|your)\s*reference|(?:notre|votre)\s*r[ée]f[ée]rence|unser\s*zeichen)|\|\s*\#)"
        r"\s*[:\-]?\s*(?=[A-Z\-/]*\d)([A-Z0-9][A-Z0-9\-/]{3,24})",
        re.IGNORECASE,
    )
    _ISO_DATE_RE = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
    _EU_DATE_RE = re.compile(r"\b(\d{2})[./](\d{2})[./](20\d{2})\b")
    _TOTAL_RE = re.compile(
        r"(?:grand\s*total|total\s*due|total\s*amount|amount\s*due|invoice\s*total|total"
        r"|gesamtbetrag|gesamtsumme|rechnungsbetrag|endbetrag|zahlbetrag|total\s*ttc|net\s*[àa]\s*payer)\s*[:\-]?\s*"
        r"(?:EUR|USD|GBP|CHF|€|\$|£)?\s*([0-9]{1,3}(?:[.,\s][0-9]{3})*(?:[.,][0-9]{2})|[0-9]+(?:[.,][0-9]{2}))",
        re.IGNORECASE,
    )
    _PURE_AMOUNT_RE = re.compile(
        r"(?:EUR|USD|GBP|CHF|€|\$|£)?\s*([0-9]{1,3}(?:[.,\s][0-9]{3})*(?:[.,][0-9]{2})|[0-9]+(?:[.,][0-9]{2}))"
    )
    _CURRENCY_RE = re.compile(r"(?<![A-Z])(EUR|USD|GBP|CHF)(?![A-Z])|([€$£])")
    _IBAN_RE = re.compile(r"\b([A-Z]{2}\d{2}[A-Z0-9]{11,28})\b")

    def _find_spatial_right_box(
        self, boxes: Sequence[OcrTextBox], label_pattern: str
    ) -> Optional[OcrTextBox]:
        """Finds a value box on the same horizontal row to the right of a label box."""
        pat = re.compile(label_pattern, re.IGNORECASE)
        label_boxes = [b for b in boxes if pat.search(b.text)]
        if not label_boxes:
            return None
        lbl = label_boxes[-1]
        lx, ly = lbl.bbox[0], lbl.bbox[1]
        candidates = [
            b
            for b in boxes
            if b is not lbl and abs(b.bbox[1] - ly) <= 0.04 and b.bbox[0] >= lx
        ]
        if not candidates:
            return lbl
        candidates.sort(key=lambda b: b.bbox[0] - lx)
        return candidates[0]

    def parse(self, text: str) -> ExtractedInvoiceFields:
        fields, _ = self.parse_with_boxes(text, synthetic_boxes_from_text(text))
        return fields

    def parse_with_boxes(
        self, text: str, boxes: Sequence[OcrTextBox]
    ) -> tuple[ExtractedInvoiceFields, Dict[str, OcrTextBox]]:
        content = text or "\n".join(b.text for b in boxes)
        box_list = list(boxes) if boxes else synthetic_boxes_from_text(content)
        field_boxes: Dict[str, OcrTextBox] = {}

        # 1. Invoice Number
        inv_match = self._INV_NO_RE.search(content)
        invoice_number = inv_match.group(1).strip().upper() if inv_match else None
        if invoice_number:
            for b in box_list:
                if invoice_number in b.text.upper():
                    field_boxes["INVOICE_NO"] = b
                    break

        # 2. Invoice Date
        invoice_date: Optional[str] = None
        iso_m = self._ISO_DATE_RE.search(content)
        if iso_m:
            invoice_date = iso_m.group(1)
            raw_date_token = iso_m.group(1)
        else:
            eu_m = self._EU_DATE_RE.search(content)
            if eu_m:
                d, m, y = eu_m.group(1), eu_m.group(2), eu_m.group(3)
                invoice_date = f"{y}-{m}-{d}"
                raw_date_token = eu_m.group(0)
            else:
                raw_date_token = ""
        if raw_date_token:
            for b in box_list:
                if raw_date_token in b.text:
                    field_boxes["DATE"] = b
                    break

        # 3. Total Amount — prefer Spatial Row Match on multi-column OCR tables, fallback to regex
        total_amount: Optional[float] = None
        spatial_total_box = self._find_spatial_right_box(
            box_list,
            r"(?:grand\s*total|total\s*due|total\s*amount|amount\s*due|invoice\s*total|total"
            r"|gesamtbetrag|gesamtsumme|rechnungsbetrag|endbetrag|zahlbetrag|total\s*ttc|net\s*[àa]\s*payer)",
        )
        if spatial_total_box:
            m_amt = self._PURE_AMOUNT_RE.search(spatial_total_box.text)
            if m_amt:
                total_amount = parse_amount(m_amt.group(1))
                field_boxes["AMOUNT"] = spatial_total_box

        if total_amount is None:
            total_matches = list(self._TOTAL_RE.finditer(content))
            if total_matches:
                raw_amt_str = total_matches[-1].group(1)
                total_amount = parse_amount(raw_amt_str)
                for b in reversed(box_list):
                    if raw_amt_str in b.text:
                        field_boxes["AMOUNT"] = b
                        break

        # 4. Currency
        currency: Optional[str] = None
        cur_m = self._CURRENCY_RE.search(content)
        if cur_m:
            sym_map = {"€": "EUR", "$": "USD", "£": "GBP"}
            currency = cur_m.group(1) or sym_map.get(cur_m.group(2) or "", "EUR")

        # 5. IBAN
        iban_m = self._IBAN_RE.search(content.replace(" ", ""))
        iban = iban_m.group(1).upper() if iban_m else None
        if iban:
            for b in box_list:
                if iban in b.text.replace(" ", "").upper():
                    field_boxes["IBAN"] = b
                    break

        return (
            ExtractedInvoiceFields(
                invoice_number=invoice_number,
                invoice_date=invoice_date,
                total_amount=total_amount,
                currency=currency,
                iban=iban,
                raw_text_preview=content.strip()[:400],
            ),
            field_boxes,
        )


class DocumentVouchingEngine:
    """Compares spatial OCR-extracted invoice fields against booked GL / MUS records (ISA 500)."""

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
        boxes: Optional[Sequence[OcrTextBox]] = None,
    ) -> VouchingReport:
        box_list = list(boxes) if boxes else synthetic_boxes_from_text(raw_text)
        extracted, field_boxes = self._parser.parse_with_boxes(raw_text, box_list)
        mismatches: List[VouchingMismatch] = []
        failed_fields: set[str] = set()
        checked_fields = {"AMOUNT"}

        # 1. Amount Accuracy Check
        if extracted.total_amount is None:
            failed_fields.add("AMOUNT")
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
            failed_fields.add("AMOUNT")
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

        # 2. IBAN / Payment Diversion Check
        if expected_iban and expected_iban.strip():
            exp_iban = expected_iban.strip().replace(" ", "").upper()
            if extracted.iban:
                checked_fields.add("IBAN")
            if extracted.iban and extracted.iban != exp_iban:
                failed_fields.add("IBAN")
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

        # 3. Cut-off / Posting Date Check
        if expected_date and extracted.invoice_date:
            try:
                d_exp = date.fromisoformat(expected_date.strip()[:10])
                d_ext = date.fromisoformat(extracted.invoice_date.strip()[:10])
                checked_fields.add("DATE")
                day_diff = abs((d_ext - d_exp).days)
                cross_year = d_exp.year != d_ext.year
                if cross_year or day_diff > 15:
                    failed_fields.add("DATE")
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

        # 4. Invoice Reference Check
        if expected_doc_number and extracted.invoice_number:
            checked_fields.add("INVOICE_NO")
            exp_ref = expected_doc_number.strip().upper()
            if exp_ref not in extracted.invoice_number and extracted.invoice_number not in exp_ref:
                failed_fields.add("INVOICE_NO")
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

        # Build Visual Snip Highlights (DataSnipper-style green/red/blue bounding boxes)
        val_lookup = {
            "INVOICE_NO": extracted.invoice_number,
            "DATE": extracted.invoice_date,
            "AMOUNT": f"€{extracted.total_amount:,.2f}" if extracted.total_amount is not None else None,
            "IBAN": extracted.iban,
        }
        snips: List[SnipHighlight] = []
        low_conf = False
        for fname in ("INVOICE_NO", "DATE", "AMOUNT", "IBAN"):
            box = field_boxes.get(fname)
            val = val_lookup.get(fname)
            if box and val:
                if box.confidence < 0.85:
                    low_conf = True
                if fname in failed_fields:
                    status = "MISMATCH"
                else:
                    status = "MATCHED" if fname in checked_fields else "NOT_CHECKED"
                snips.append(
                    SnipHighlight(
                        field_name=fname,
                        value=val,
                        status=status,
                        bbox=box.bbox,
                        confidence=round(box.confidence, 3),
                        source_text=box.text,
                    )
                )

        if any(m.severity in {"CRITICAL", "HIGH"} for m in mismatches):
            verdict = "MISMATCH"
        elif mismatches or "IBAN" not in checked_fields:
            # An invoice is not matched until its IBAN was compared with the books
            verdict = "NEEDS_REVIEW"
        else:
            verdict = "MATCHED"

        return VouchingReport(
            expected_doc_number=expected_doc_number,
            filename=filename,
            ocr_engine=ocr_engine,
            verdict=verdict,
            extracted=extracted,
            mismatches=mismatches,
            snips=snips,
            unchecked_fields=[f for f in ("INVOICE_NO", "DATE", "AMOUNT", "IBAN") if f not in checked_fields],
            low_confidence_warning=low_conf,
        )
