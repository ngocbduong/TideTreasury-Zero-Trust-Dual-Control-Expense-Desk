"""E-invoices: the values a supplier states as data, and how they are checked. No AI is involved.

In a pure XML invoice the data is the invoice. A PDF with embedded data (ZUGFeRD, Factur-X) has two versions
of the same invoice. People read the page and software reads the data, so a difference between them is a
way to redirect a payment and is always shown.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Any, Dict, FrozenSet, List, Tuple

from .agent import DraftReconciler, EvidenceStatus, FieldEvidence, find_accounts, find_final_totals, iban_is_valid

MODEL_PREFIX = "e-invoice"  # recorded as `prepared_by`, where AI drafts have the name of the model


class EInvoiceError(ValueError):
    """The file holds e-invoice data that cannot be used safely."""


class DraftSource:
    AI = "AI"
    XML = "XML"
    PDF_WITH_XML = "PDF_WITH_XML"


@dataclass(frozen=True)
class EInvoice:
    syntax: str  # "UBL" or "CII", the two formats of the European standard EN 16931
    values: Dict[str, Any]  # the five checked fields; None where the data has no single clear value
    text: str  # the data as readable lines
    questions: Tuple[str, ...] = ()
    embedded: bool = False  # True when it came out of a PDF, which also has pages to compare with

    @property
    def source(self) -> str:
        return DraftSource.PDF_WITH_XML if self.embedded else DraftSource.XML


def _same(name: str, first: Any, second: Any) -> bool:
    if name == "amount":
        return abs(first - second) < 0.005
    if name == "payee":
        return " ".join(first.split()).casefold() == " ".join(second.split()).casefold()
    return re.sub(r"\s", "", first).upper() == re.sub(r"\s", "", second).upper()


def _on_page(name: str, text: str) -> str:
    if name == "iban_or_account":
        return ", ".join(find_accounts(text))
    if name == "amount":
        return ", ".join(f"{total:,.2f}" for total in find_final_totals(text))
    return ""


def check_e_invoice(
    reconciler: DraftReconciler,
    values: Dict[str, Any],
    stated: Dict[str, Any],
    text: str,
    source: str,
    known_accounts: FrozenSet[str],
) -> List[FieldEvidence]:
    """`stated` is what the data says, `text` is the page (or the data itself when there is no page)."""
    return [
        _check(item, values.get(item.field), stated.get(item.field), text, source)
        for item in reconciler.check(values, text, known_accounts)
    ]


def _check(item: FieldEvidence, value: Any, stated: Any, text: str, source: str) -> FieldEvidence:
    status = item.status
    if stated is None:
        if status is EvidenceStatus.MISSING:
            note = "The e-invoice data does not state one clear value." + (" The text shows:" if item.other_value else "")
            return replace(item, note=note)
        return item  # typed by the employee: only the text can confirm it
    if status is EvidenceStatus.MISSING:
        return item
    if not _same(item.field, value, stated):
        note = "The data inside the file states another value."
        return replace(item, status=EvidenceStatus.DATA_MISMATCH, note=note, other_value=str(stated))
    if item.field == "payee" and status is EvidenceStatus.CONFLICT:  # an account number instead of a name
        return item
    if status in {EvidenceStatus.ACCOUNT_CHANGED, EvidenceStatus.AMBIGUOUS}:
        return item
    if item.field == "iban_or_account":
        compact = re.sub(r"\s", "", value).upper()
        if re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]{11,30}", compact) and not iban_is_valid(compact):
            return replace(item, status=EvidenceStatus.CONFLICT, note="This IBAN fails its checksum.", other_value=None)
    if source == DraftSource.XML:
        return replace(item, status=EvidenceStatus.VERIFIED, note="Stated in the e-invoice data.", other_value=None)

    differs = status is EvidenceStatus.NOT_IN_DOCUMENT or (
        status is EvidenceStatus.CONFLICT and item.field in {"iban_or_account", "amount"}
    )
    if differs:
        shown = _on_page(item.field, text)
        note = "The data inside the PDF states this value, but the page does not." + (" The page shows:" if shown else "")
        return replace(item, status=EvidenceStatus.DATA_MISMATCH, note=note, other_value=shown or None)
    if item.field == "amount" and status is EvidenceStatus.UNVERIFIED:
        return replace(item, note="The page prints this number, but not clearly as the total.")
    return replace(item, status=EvidenceStatus.VERIFIED, note="The page and the data inside the PDF agree.", other_value=None)
