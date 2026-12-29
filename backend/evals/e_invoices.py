"""Made-up e-invoices for the tests and for the demo buttons.

`python -m evals.e_invoices` writes the demo files to public/samples.
"""

from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape

IBAN = "DE89370400440532013000"
OTHER_IBAN = "NL91ABNA0417164300"

PAGE = """INVOICE
Nordwind Logistik GmbH
Invoice No: INV-2026-0587
Date: 2026-12-03
Freight Hamburg to Lyon
Subtotal: EUR 10,000.00
VAT: EUR 2,000.00
Total Due: EUR 12,000.00
IBAN: DE89 3704 0044 0532 0130 00
"""


def cii(iban=IBAN, due="12000.00", gross="12000.00", payee="", note="", type_code="380", means="58", number="INV-2026-0587"):
    account = f"<ram:PayeePartyCreditorFinancialAccount><ram:IBANID>{iban}</ram:IBANID></ram:PayeePartyCreditorFinancialAccount>"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rsm:CrossIndustryInvoice xmlns:rsm="urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100"
  xmlns:ram="urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100"
  xmlns:udt="urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100">
  <rsm:ExchangedDocumentContext><ram:GuidelineSpecifiedDocumentContextParameter>
    <ram:ID>urn:cen.eu:en16931:2017</ram:ID>
  </ram:GuidelineSpecifiedDocumentContextParameter></rsm:ExchangedDocumentContext>
  <rsm:ExchangedDocument>
    <ram:ID>{escape(number)}</ram:ID><ram:TypeCode>{type_code}</ram:TypeCode>
    <ram:IssueDateTime><udt:DateTimeString format="102">20261203</udt:DateTimeString></ram:IssueDateTime>
    {f"<ram:IncludedNote><ram:Content>{escape(note)}</ram:Content></ram:IncludedNote>" if note else ""}
  </rsm:ExchangedDocument>
  <rsm:SupplyChainTradeTransaction>
    <ram:IncludedSupplyChainTradeLineItem>
      <ram:SpecifiedTradeProduct><ram:Name>Freight Hamburg to Lyon</ram:Name></ram:SpecifiedTradeProduct>
    </ram:IncludedSupplyChainTradeLineItem>
    <ram:ApplicableHeaderTradeAgreement>
      <ram:SellerTradeParty><ram:Name>Nordwind Logistik GmbH</ram:Name></ram:SellerTradeParty>
    </ram:ApplicableHeaderTradeAgreement>
    <ram:ApplicableHeaderTradeSettlement>
      <ram:InvoiceCurrencyCode>EUR</ram:InvoiceCurrencyCode>
      {f"<ram:PayeeTradeParty><ram:Name>{escape(payee)}</ram:Name></ram:PayeeTradeParty>" if payee else ""}
      <ram:SpecifiedTradeSettlementPaymentMeans><ram:TypeCode>{means}</ram:TypeCode>{account if iban else ""}
      </ram:SpecifiedTradeSettlementPaymentMeans>
      <ram:SpecifiedTradeSettlementHeaderMonetarySummation>
        <ram:GrandTotalAmount>{gross}</ram:GrandTotalAmount>
        <ram:DuePayableAmount>{due}</ram:DuePayableAmount>
      </ram:SpecifiedTradeSettlementHeaderMonetarySummation>
    </ram:ApplicableHeaderTradeSettlement>
  </rsm:SupplyChainTradeTransaction>
</rsm:CrossIndustryInvoice>
""".encode("utf-8")


def ubl(iban=IBAN, due="12000.00", amount_currency="EUR", seller="Nordwind Logistik GmbH", extra=""):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"
  xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2"
  xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">
  <cbc:ID>INV-2026-0587</cbc:ID>
  <cbc:IssueDate>2026-12-03</cbc:IssueDate>
  <cbc:InvoiceTypeCode>380</cbc:InvoiceTypeCode>
  <cbc:DocumentCurrencyCode>EUR</cbc:DocumentCurrencyCode>
  <cac:AccountingSupplierParty><cac:Party><cac:PartyLegalEntity>
    <cbc:RegistrationName>{escape(seller)}</cbc:RegistrationName>
  </cac:PartyLegalEntity></cac:Party></cac:AccountingSupplierParty>
  <cac:PaymentMeans>
    <cbc:PaymentMeansCode>58</cbc:PaymentMeansCode>
    <cac:PayeeFinancialAccount><cbc:ID>{iban}</cbc:ID></cac:PayeeFinancialAccount>
  </cac:PaymentMeans>
  <cac:LegalMonetaryTotal>
    <cbc:TaxInclusiveAmount currencyID="EUR">12000.00</cbc:TaxInclusiveAmount>
    <cbc:PayableAmount currencyID="{amount_currency}">{due}</cbc:PayableAmount>
  </cac:LegalMonetaryTotal>
  <cac:InvoiceLine><cac:Item><cbc:Name>Freight Hamburg to Lyon</cbc:Name></cac:Item></cac:InvoiceLine>
  {extra}
</Invoice>
""".encode("utf-8")


def pdf(*attachments: bytes, page: str = PAGE) -> bytes:
    """A one-page PDF with a text layer and embedded files. Not PDF/A-3, which a real ZUGFeRD file must be."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    sheet = writer.add_blank_page(595, 842)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
        NameObject("/Encoding"): NameObject("/WinAnsiEncoding"),
    })
    sheet[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    stream = DecodedStreamObject()
    lines = "".join(
        "(%s) Tj T*\n" % line.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)") for line in page.splitlines()
    )
    stream.set_data(f"BT /F1 13 Tf 24 TL 70 760 Td\n{lines}ET".encode("cp1252"))
    sheet[NameObject("/Contents")] = writer._add_object(stream)
    for number, data in enumerate(attachments):
        writer.add_attachment("factur-x.xml" if number == 0 else f"copy-{number}.xml", data)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


if __name__ == "__main__":
    folder = Path(__file__).parents[2] / "public" / "samples"
    folder.mkdir(exist_ok=True)
    (folder / "e-invoice.xml").write_bytes(cii())
    # The page shows the right account; the data that software reads names another one
    (folder / "tampered-e-invoice.pdf").write_bytes(pdf(cii(iban=OTHER_IBAN)))
