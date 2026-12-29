"""Reads e-invoice data: XRechnung (UBL or CII), Peppol BIS, and the CII file inside ZUGFeRD 2 / Factur-X PDFs.

The file comes from outside the company. DTDs are refused (no external entities, no entity expansion), and a
value that must be unique but appears twice is an error: two programs could each pick a different one.
"""

from __future__ import annotations

import io
import re
from dataclasses import replace
from pathlib import Path
from typing import Any, Dict, List, Optional
from xml.etree import ElementTree
from xml.parsers import expat

from app.domain.einvoice import EInvoice, EInvoiceError

MAX_XML_BYTES = 5 * 1024 * 1024
_CREDIT_NOTES = {"81", "83", "261", "381", "396", "532"}
_DIRECT_DEBIT = {"49", "59"}

_UBL = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}
_CII = {
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
}
_UBL_INVOICE = "{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice"
_UBL_CREDIT_NOTE = "{urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2}CreditNote"
_CII_INVOICE = "{%s}CrossIndustryInvoice" % _CII["rsm"]


def _parse(raw: bytes) -> ElementTree.Element:
    if len(raw) > MAX_XML_BYTES:
        raise EInvoiceError("The e-invoice data is larger than 5 MB.")

    def refuse(*_: Any) -> None:
        raise EInvoiceError("This XML file contains a DTD, which e-invoices do not use. It was not read.")

    guard = expat.ParserCreate()
    guard.StartDoctypeDeclHandler = refuse
    try:
        guard.Parse(raw, True)
        return ElementTree.fromstring(raw)
    except (expat.ExpatError, ElementTree.ParseError, LookupError, ValueError) as exc:
        if isinstance(exc, EInvoiceError):
            raise
        raise EInvoiceError("The e-invoice data is damaged and cannot be read.") from exc


class _Reader:
    def __init__(self, root: ElementTree.Element, namespaces: Dict[str, str]) -> None:
        self._root = root
        self._ns = namespaces

    def nodes(self, path: str) -> List[ElementTree.Element]:
        return self._root.findall(path, self._ns)

    def all(self, path: str) -> List[str]:
        # One line per value, so that a name cannot add lines of its own such as "IBAN: ..."
        texts = (" ".join("".join(c if c.isprintable() else " " for c in n.text or "").split()) for n in self.nodes(path))
        return list(dict.fromkeys(t for t in texts if t))

    def one(self, path: str) -> Optional[str]:
        if len(self.nodes(path)) > 1:
            raise EInvoiceError(f"The e-invoice data states {path.rsplit(':', 1)[-1]} more than once. It was not read.")
        found = self.all(path)
        return found[0] if found else None

    def number(self, path: str) -> Optional[float]:
        value = self.one(path)
        if value is None:
            return None
        if not re.fullmatch(r"[+-]?(\d{1,12}(\.\d{0,6})?|\.\d{1,6})", value, re.ASCII):
            raise EInvoiceError("An amount in the e-invoice data is not a number.")
        return float(value)

    def attribute(self, path: str, name: str) -> Optional[str]:
        nodes = self.nodes(path)
        return nodes[0].get(name) if nodes else None


def _read_ubl(xml: _Reader) -> EInvoice:
    seller = "cac:AccountingSupplierParty/cac:Party/"
    total = "cac:LegalMonetaryTotal/cbc:"
    return _build(
        "UBL",
        type_code=xml.one("cbc:InvoiceTypeCode"),
        number=xml.one("cbc:ID"),
        date=xml.one("cbc:IssueDate"),
        seller=xml.one(seller + "cac:PartyLegalEntity/cbc:RegistrationName")
        or xml.one(seller + "cac:PartyName/cbc:Name"),
        payee=xml.one("cac:PayeeParty/cac:PartyName/cbc:Name"),
        currency=xml.one("cbc:DocumentCurrencyCode"),
        amount_currency=xml.attribute(total + "PayableAmount", "currencyID"),
        due=xml.number(total + "PayableAmount"),
        gross=xml.number(total + "TaxInclusiveAmount"),
        prepaid=xml.number(total + "PrepaidAmount"),
        rounding=xml.number(total + "PayableRoundingAmount"),
        accounts=xml.all("cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID"),
        means=xml.all("cac:PaymentMeans/cbc:PaymentMeansCode"),
        items=xml.all("cac:InvoiceLine/cac:Item/cbc:Name"),
        notes=xml.all("cbc:Note") + xml.all("cac:PaymentTerms/cbc:Note"),
    )


def _read_cii(xml: _Reader) -> EInvoice:
    trade = "rsm:SupplyChainTradeTransaction/"
    pay = trade + "ram:ApplicableHeaderTradeSettlement/"
    total = pay + "ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:"
    account = pay + "ram:SpecifiedTradeSettlementPaymentMeans/ram:PayeePartyCreditorFinancialAccount/ram:"
    grand = xml.nodes(total + "GrandTotalAmount")
    return _build(
        "CII",
        type_code=xml.one("rsm:ExchangedDocument/ram:TypeCode"),
        number=xml.one("rsm:ExchangedDocument/ram:ID"),
        date=xml.one("rsm:ExchangedDocument/ram:IssueDateTime/udt:DateTimeString"),
        seller=xml.one(trade + "ram:ApplicableHeaderTradeAgreement/ram:SellerTradeParty/ram:Name"),
        payee=xml.one(pay + "ram:PayeeTradeParty/ram:Name"),
        currency=xml.one(pay + "ram:InvoiceCurrencyCode"),
        amount_currency=xml.attribute(total + "DuePayableAmount", "currencyID"),
        due=xml.number(total + "DuePayableAmount"),
        # The extended profile may repeat this total in a second currency
        gross=xml.number(total + "GrandTotalAmount") if len(grand) == 1 else None,
        prepaid=xml.number(total + "TotalPrepaidAmount"),
        rounding=xml.number(total + "RoundingAmount"),
        accounts=xml.all(account + "IBANID") + xml.all(account + "ProprietaryID"),
        means=xml.all(pay + "ram:SpecifiedTradeSettlementPaymentMeans/ram:TypeCode"),
        items=xml.all(trade + "ram:IncludedSupplyChainTradeLineItem/ram:SpecifiedTradeProduct/ram:Name"),
        notes=xml.all("rsm:ExchangedDocument/ram:IncludedNote/ram:Content")
        + xml.all(pay + "ram:SpecifiedTradePaymentTerms/ram:Description"),
    )


def _build(
    syntax: str,
    *,
    type_code: Optional[str],
    number: Optional[str],
    date: Optional[str],
    seller: Optional[str],
    payee: Optional[str],
    currency: Optional[str],
    amount_currency: Optional[str],
    due: Optional[float],
    gross: Optional[float],
    prepaid: Optional[float],
    rounding: Optional[float],
    accounts: List[str],
    means: List[str],
    items: List[str],
    notes: List[str],
) -> EInvoice:
    if type_code in _CREDIT_NOTES:
        raise EInvoiceError("This is a credit note, so there is nothing to pay.")
    if due is not None and due <= 0:
        raise EInvoiceError(f"The amount due on this e-invoice is {due:.2f}, so there is nothing to pay.")

    questions = []
    if _DIRECT_DEBIT & set(means):
        questions.append("The supplier collects this invoice by direct debit. Paying it as well would pay it twice.")
    if type_code == "384":
        questions.append("This invoice corrects an earlier one. Was the earlier one already paid?")
    if payee and seller and payee.casefold() != seller.casefold():
        questions.append("The money goes to another company than the seller. Is that expected?")
    if due is not None and gross is not None:
        expected = gross - (prepaid or 0) + (rounding or 0)
        if abs(expected - due) >= 0.005:
            questions.append(f"The amount due does not follow from the invoice total, which gives {expected:,.2f}.")
    if amount_currency and currency and amount_currency != currency:
        questions.append(f"The data names two currencies: {currency[:3]} and {amount_currency[:3]}.")
        currency = None

    accounts = list(dict.fromkeys(
        re.sub(r"\s", "", a).upper() if re.match(r"[A-Za-z]{2}\d{2}", a) else a for a in accounts
    ))
    lines = [f"Invoice number: {number}", f"Invoice date: {date}", f"Seller: {seller}"]
    if payee:
        lines.append(f"Payee: {payee}")
    lines += [f"Account: {account}" for account in accounts]
    lines.append(f"Currency: {currency}")
    if due is not None:
        lines.append(f"Amount due: {due:,.2f}")
    if gross is not None:
        lines.append(f"Total with tax: {gross:,.2f}")
    if prepaid:
        lines.append(f"Already paid: {prepaid:,.2f}")
    lines += [f"Item: {item[:200]}" for item in items[:50]]
    # Notes can name another account, and the checks must see it
    lines += [f"Note: {note}" for note in notes]
    return EInvoice(
        syntax=syntax,
        values={
            "payee": payee or seller,
            "iban_or_account": accounts[0] if accounts else None,
            "amount": due,
            "currency": currency,
            "invoice_ref": number,
        },
        text="\n".join(line for line in lines if not line.endswith(": None")),
        questions=tuple(questions),
    )


def _read(raw: bytes) -> Optional[EInvoice]:
    """None when the XML is something else than an invoice in one of the two formats."""
    root = _parse(raw)
    if root.tag == _UBL_CREDIT_NOTE:
        raise EInvoiceError("This is a credit note, so there is nothing to pay.")
    if root.tag == _UBL_INVOICE:
        return _read_ubl(_Reader(root, _UBL))
    if root.tag == _CII_INVOICE:
        return _read_cii(_Reader(root, _CII))
    return None


def _attached_xml(raw: bytes) -> List[bytes]:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    try:
        attachments = PdfReader(io.BytesIO(raw)).attachments
        return [data for name, files in attachments.items() if name.lower().endswith(".xml") for data in files]
    except (PyPdfError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        return []  # a damaged PDF is reported by the text reader


class XmlEInvoiceReader:
    def read(self, filename: str, raw: bytes) -> Optional[EInvoice]:
        ext = Path(filename or "").suffix.lower()
        if ext == ".xml":
            invoice = _read(raw)
            if invoice is None:
                raise EInvoiceError("This XML file is not an e-invoice in UBL or CII format.")
            return invoice
        if ext != ".pdf":
            return None
        invoices = [found for found in map(_read, _attached_xml(raw)) if found]
        if len(invoices) > 1:
            raise EInvoiceError("This PDF contains more than one e-invoice. It was not read.")
        return replace(invoices[0], embedded=True) if invoices else None
