"""Full-IFRS 12-Cycle Financial Statements & Assertions Substantive Testing Engine (ISA 330 / IFRS).

Covers all three primary IFRS financial statements:
  - Statement of Financial Position (Balance Sheet — IAS 1)
  - Statement of Profit or Loss & OCI (P&L — IAS 1 / IFRS 15 / IAS 12 / IAS 19 / IAS 21 / IAS 23)
  - Statement of Cash Flows (Cash Flow Statement — IAS 7)

Pure Python domain module — zero framework dependencies, 100% deterministic & Zero-LLM.
Builds a 12x6 Audit Assertions Coverage Matrix across 12 IFRS Audit Cycles and 6 Assertions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional, Protocol, Sequence

from .csv_input import MAX_NUMBER, AuditInputError, parse_amount, read_csv_rows

AUDIT_CYCLES: List[str] = [
    "Revenue & AR",
    "Purchases & AP",
    "Cash & Bank",
    "Inventory & COGS",
    "Fixed & Intangible Assets",
    "Leases (IFRS 16)",
    "Payroll & Employee Benefits",
    "Provisions & Contingencies",
    "Income Taxes (IAS 12)",
    "Equity, Loans & Finance Costs",
    "FX & Revaluation (IAS 21)",
    "P&L, Cash Flow & GL Closing",
]

CYCLE_FS_SCOPE: Dict[str, str] = {
    "Revenue & AR": "P&L + BS",
    "Purchases & AP": "P&L + BS",
    "Cash & Bank": "BS + CF",
    "Inventory & COGS": "BS + P&L",
    "Fixed & Intangible Assets": "BS + P&L",
    "Leases (IFRS 16)": "BS + P&L",
    "Payroll & Employee Benefits": "P&L + BS",
    "Provisions & Contingencies": "BS + P&L",
    "Income Taxes (IAS 12)": "P&L + BS",
    "Equity, Loans & Finance Costs": "BS + P&L",
    "FX & Revaluation (IAS 21)": "BS + P&L + CF",
    "P&L, Cash Flow & GL Closing": "P&L + CF + BS",
}

AUDIT_ASSERTIONS: List[str] = [
    "Existence/Occurrence",
    "Completeness",
    "Accuracy",
    "Cut-off",
    "Valuation",
    "Classification",
]


@dataclass(frozen=True)
class CycleTransaction:
    doc_number: str
    posting_date: str               # YYYY-MM-DD (or ISO timestamp)
    account_code: str
    account_name: str
    audit_cycle: str                # Auto-mapped via CoA if omitted
    amount: float                   # Amount in functional currency (e.g. EUR)
    entry_type: str                 # AUTO, MANUAL, CLOSING, CREDIT_MEMO, PAYROLL, CASH_ADJ, FX_ADJ, CF_LINE
    counterparty: str               # Customer, Vendor, Employee, Bank, Lessor, Tax Authority
    description: str
    due_date: str = ""              # For AR/AP Aging & IAS 1.69 Loan Maturity
    service_date: str = ""          # For IFRS 15 Cut-off & SURL
    po_ref: str = ""                # For 3-Way Match / Board Resolution ref
    grn_ref: str = ""               # For 3-Way Match
    po_amount: Optional[float] = None
    grn_amount: Optional[float] = None
    bank_account: str = ""          # For Payroll duplicate IBAN / ghost employee test
    unit_cost: Optional[float] = None
    nrv: Optional[float] = None     # IAS 2 NRV or IAS 36 Recoverable Amount
    quantity: Optional[float] = None
    # Extended Full-IFRS fields (all optional for backward compatibility)
    currency: str = "EUR"           # Transaction currency (IAS 21)
    booked_rate: Optional[float] = None   # Booked FX rate (functional per 1 unit FC)
    closing_rate: Optional[float] = None  # Year-end closing FX rate (IAS 21.23)
    lease_term_months: Optional[int] = None  # IFRS 16 lease duration in months
    cf_section: str = ""            # IAS 7 Cash Flow section: CFO, CFI, CFF, NON_CASH
    statutory_tax_rate: Optional[float] = None  # IAS 12 statutory rate (e.g., 25.0)
    tax_base_pbt: Optional[float] = None        # IAS 12 Profit Before Tax base


@dataclass(frozen=True)
class CycleFinding:
    rule_id: str
    audit_cycle: str
    assertions: List[str]
    severity: str                   # CRITICAL, HIGH, MEDIUM, LOW
    doc_number: str
    amount: float
    material: bool                  # True when abs(amount) >= performance_materiality
    compliance_ref: str
    summary: str
    details: Dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class CycleMatrixRow:
    audit_cycle: str
    fs_scope: str
    entries_tested: int
    total_exposure: float
    findings_count: int
    material_findings_count: int
    status: str                     # FAIL, WARNING, PASS, NOT_TESTED
    assertion_status: Dict[str, str]  # assertion -> "FAIL" | "WARNING" | "PASS" | "N/A"


@dataclass(frozen=True)
class CycleAuditReport:
    records_analyzed: int
    fiscal_year_end: str
    performance_materiality: float
    clearly_trivial: float
    trivial_filtered_count: int
    findings_count: int
    material_findings_count: int
    critical_count: int
    high_count: int
    matrix: List[CycleMatrixRow]
    findings: List[CycleFinding]
    input_sha256: str = ""


class CoACycleMapper:
    """Maps standard 4-digit IFRS / SAP Chart of Accounts codes into 12 Full-IFRS Audit Cycles."""

    LEGACY_ALIASES: Dict[str, str] = {
        "Inventory": "Inventory & COGS",
        "Fixed Assets": "Fixed & Intangible Assets",
        "Payroll & OpEx": "Payroll & Employee Benefits",
        "Equity & Financing": "Equity, Loans & Finance Costs",
        "GL Closing": "P&L, Cash Flow & GL Closing",
    }

    @classmethod
    def resolve(cls, account_code: str, explicit_cycle: str = "", entry_type: str = "", cf_section: str = "") -> str:
        et = (entry_type or "").strip().upper()
        cf = (cf_section or "").strip().upper()
        if et in {"CLOSING", "CF_LINE"} or cf in {"CFO", "CFI", "CFF", "NON_CASH"}:
            return "P&L, Cash Flow & GL Closing"
        if et == "FX_ADJ":
            return "FX & Revaluation (IAS 21)"
        cleaned = (explicit_cycle or "").strip()
        if cleaned in AUDIT_CYCLES:
            return cleaned
        if cleaned in cls.LEGACY_ALIASES:
            return cls.LEGACY_ALIASES[cleaned]

        code = (account_code or "").strip()
        if code.startswith(("10", "11")):
            return "Cash & Bank"
        if code.startswith(("12", "4")):
            return "Revenue & AR"
        if code.startswith(("14", "50")):
            return "Inventory & COGS"
        if code.startswith(("16", "17", "18", "68")):
            return "Fixed & Intangible Assets"
        if code.startswith(("19", "27", "64")):
            return "Leases (IFRS 16)"
        if code.startswith(("20", "21", "51")):
            return "Purchases & AP"
        if code.startswith(("22", "23", "74")):
            return "Provisions & Contingencies"
        if code.startswith(("24", "82", "83")):
            return "Income Taxes (IAS 12)"
        if code.startswith(("25", "26", "30", "31", "32", "33", "34", "35", "75")):
            return "Equity, Loans & Finance Costs"
        if code.startswith(("61", "62", "63", "65")):
            return "Payroll & Employee Benefits"
        if code.startswith(("76", "77")):
            return "FX & Revaluation (IAS 21)"
        return "P&L, Cash Flow & GL Closing"


def _parse_date(raw: str) -> Optional[date]:
    s = (raw or "").strip()
    if not s:
        return None
    try:
        return date.fromisoformat(s[:10])
    except ValueError:
        try:
            return datetime.fromisoformat(s).date()
        except ValueError:
            return None


def _opt_float(raw: Optional[str]) -> Optional[float]:
    s = (raw or "").strip()
    if not s:
        return None
    try:
        value = float(s)
    except ValueError:
        return None
    return value if abs(value) <= MAX_NUMBER else None


def _opt_int(raw: Optional[str]) -> Optional[int]:
    s = (raw or "").strip()
    if not s:
        return None
    try:
        return int(float(s))
    except (ValueError, OverflowError):
        return None


def parse_cycle_transactions_csv(csv_text: str) -> List[CycleTransaction]:
    source = read_csv_rows(
        csv_text, ["doc_number", "posting_date", "account_code", "amount"], key_column="doc_number"
    )
    rows: List[CycleTransaction] = []
    for r in source:
        acc = (r.get("account_code") or "").strip()
        et = (r.get("entry_type") or "AUTO").strip().upper()
        cf = (r.get("cf_section") or "").strip().upper()
        cyc = CoACycleMapper.resolve(acc, r.get("audit_cycle", ""), et, cf)
        rows.append(
            CycleTransaction(
                doc_number=r["doc_number"].strip(),
                posting_date=(r.get("posting_date") or "").strip(),
                account_code=acc,
                account_name=(r.get("account_name") or "").strip(),
                audit_cycle=cyc,
                amount=parse_amount(r, "amount", r["doc_number"]),
                entry_type=et,
                counterparty=(r.get("counterparty") or "").strip(),
                description=(r.get("description") or "").strip(),
                due_date=(r.get("due_date") or "").strip(),
                service_date=(r.get("service_date") or "").strip(),
                po_ref=(r.get("po_ref") or "").strip(),
                grn_ref=(r.get("grn_ref") or "").strip(),
                po_amount=_opt_float(r.get("po_amount")),
                grn_amount=_opt_float(r.get("grn_amount")),
                bank_account=(r.get("bank_account") or "").strip(),
                unit_cost=_opt_float(r.get("unit_cost")),
                nrv=_opt_float(r.get("nrv")),
                quantity=_opt_float(r.get("quantity")),
                currency=(r.get("currency") or "EUR").strip().upper(),
                booked_rate=_opt_float(r.get("booked_rate")),
                closing_rate=_opt_float(r.get("closing_rate")),
                lease_term_months=_opt_int(r.get("lease_term_months")),
                cf_section=cf,
                statutory_tax_rate=_opt_float(r.get("statutory_tax_rate")),
                tax_base_pbt=_opt_float(r.get("tax_base_pbt")),
            )
        )
    return rows


class CycleSubstantiveTest(Protocol):
    """Strategy interface for pluggable audit cycle substantive procedures (OCP / DIP)."""

    def evaluate(
        self,
        rows: Sequence[CycleTransaction],
        *,
        fye: date,
        pm: float,
        ctt: float,
    ) -> List[CycleFinding]: ...


# ── 1. Revenue & AR (IFRS 15 / IFRS 9) ─────────────────────────────────────────
class RevenueCutOffAndAgingTest:
    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Revenue & AR":
                continue
            amt = abs(r.amount)
            pdate = _parse_date(r.posting_date)
            sdate = _parse_date(r.service_date)
            ddate = _parse_date(r.due_date)

            if pdate and r.account_code.startswith("4"):
                days_to_fye = (fye - pdate).days
                if 0 <= days_to_fye <= 5 and amt >= pm:
                    if sdate and sdate > fye:
                        findings.append(
                            CycleFinding(
                                rule_id="REV-CUTOFF-PREMATURE",
                                audit_cycle="Revenue & AR",
                                assertions=["Cut-off", "Existence/Occurrence"],
                                severity="CRITICAL",
                                doc_number=r.doc_number,
                                amount=amt,
                                material=True,
                                compliance_ref="IFRS 15 / ISA 240 (Revenue Cut-off)",
                                summary=(
                                    f"Premature revenue €{amt:,.2f} posted {pdate} before FYE {fye}, "
                                    f"but delivery/service occurred post-year-end on {sdate}."
                                ),
                                details={"posting_date": str(pdate), "service_date": str(sdate), "counterparty": r.counterparty},
                            )
                        )
                    elif r.entry_type == "MANUAL":
                        findings.append(
                            CycleFinding(
                                rule_id="REV-CUTOFF-MANUAL",
                                audit_cycle="Revenue & AR",
                                assertions=["Cut-off", "Existence/Occurrence"],
                                severity="HIGH",
                                doc_number=r.doc_number,
                                amount=amt,
                                material=True,
                                compliance_ref="IFRS 15 / ISA 240 (Year-End Revenue)",
                                summary=f"Material manual revenue entry €{amt:,.2f} posted {days_to_fye} day(s) before FYE ({pdate}).",
                                details={"posting_date": str(pdate), "counterparty": r.counterparty},
                            )
                        )
                if r.entry_type == "CREDIT_MEMO" and 1 <= (pdate - fye).days <= 15 and amt >= pm:
                    findings.append(
                        CycleFinding(
                            rule_id="REV-POST-YE-REVERSAL",
                            audit_cycle="Revenue & AR",
                            assertions=["Existence/Occurrence", "Cut-off"],
                            severity="CRITICAL",
                            doc_number=r.doc_number,
                            amount=amt,
                            material=True,
                            compliance_ref="IFRS 15 / ISA 240 (Channel Stuffing)",
                            summary=(
                                f"Material credit memo / revenue reversal €{amt:,.2f} posted {(pdate - fye).days} days "
                                f"after FYE ({pdate}) for {r.counterparty} — potential year-end channel stuffing."
                            ),
                            details={"posting_date": str(pdate), "counterparty": r.counterparty},
                        )
                    )

            if ddate and r.account_code.startswith("12") and amt >= ctt:
                overdue_days = (fye - ddate).days
                if overdue_days > 90:
                    sev = "HIGH" if (overdue_days > 120 or amt >= pm) else "MEDIUM"
                    findings.append(
                        CycleFinding(
                            rule_id="AR-AGING-ECL",
                            audit_cycle="Revenue & AR",
                            assertions=["Valuation", "Existence/Occurrence"],
                            severity=sev,
                            doc_number=r.doc_number,
                            amount=amt,
                            material=amt >= pm,
                            compliance_ref="IFRS 9 (Expected Credit Loss / AR Valuation)",
                            summary=(
                                f"Receivable €{amt:,.2f} from {r.counterparty} is {overdue_days} days past due "
                                f"at FYE {fye} — assess bad debt allowance / recoverability."
                            ),
                            details={"overdue_days": overdue_days, "due_date": str(ddate), "counterparty": r.counterparty},
                        )
                    )
        return findings


# ── 2. Purchases & AP (ISA 330 / IAS 1 SURL) ───────────────────────────────────
class PurchasesThreeWayMatchAndSurlTest:
    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Purchases & AP":
                continue
            amt = abs(r.amount)
            pdate = _parse_date(r.posting_date)
            sdate = _parse_date(r.service_date)

            if amt >= pm and (not r.po_ref or not r.grn_ref):
                findings.append(
                    CycleFinding(
                        rule_id="AP-3WAY-MISSING",
                        audit_cycle="Purchases & AP",
                        assertions=["Existence/Occurrence", "Completeness"],
                        severity="HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="ISA 330 / SOX 404 (P2P 3-Way Match)",
                        summary=(
                            f"Material AP invoice €{amt:,.2f} ({r.counterparty}) lacks full 3-Way Match "
                            f"(PO='{r.po_ref or 'MISSING'}', GRN='{r.grn_ref or 'MISSING'}')."
                        ),
                        details={"po_ref": r.po_ref, "grn_ref": r.grn_ref, "counterparty": r.counterparty},
                    )
                )

            if r.po_amount is not None and abs(amt - r.po_amount) >= ctt and abs(amt - r.po_amount) / max(r.po_amount, 1.0) > 0.02:
                diff = round(amt - r.po_amount, 2)
                findings.append(
                    CycleFinding(
                        rule_id="AP-3WAY-VARIANCE",
                        audit_cycle="Purchases & AP",
                        assertions=["Accuracy", "Existence/Occurrence"],
                        severity="CRITICAL" if abs(diff) >= pm else "HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=abs(diff) >= pm or amt >= pm,
                        compliance_ref="ISA 330 (3-Way Match Variance)",
                        summary=(
                            f"AP invoice €{amt:,.2f} ({r.counterparty}) exceeds PO {r.po_ref} (€{r.po_amount:,.2f}) "
                            f"by €{diff:+,.2f} (>2% tolerance)."
                        ),
                        details={"invoice_amount": amt, "po_amount": r.po_amount, "grn_amount": r.grn_amount, "diff": diff},
                    )
                )

            if pdate and sdate and pdate > fye and sdate <= fye and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="AP-SURL-UNRECORDED",
                        audit_cycle="Purchases & AP",
                        assertions=["Completeness", "Cut-off"],
                        severity="CRITICAL",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="IAS 1 / ISA 330 (Search for Unrecorded Liabilities)",
                        summary=(
                            f"Potential unrecorded liability €{amt:,.2f} ({r.counterparty}): service delivered "
                            f"{sdate} (before FYE {fye}) but booked post-year-end on {pdate}."
                        ),
                        details={"posting_date": str(pdate), "service_date": str(sdate), "counterparty": r.counterparty},
                    )
                )
        return findings


# ── 3. Cash & Bank (ISA 505 / IAS 7) ───────────────────────────────────────────
class CashBankWindowDressingTest:
    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Cash & Bank":
                continue
            amt = abs(r.amount)
            pdate = _parse_date(r.posting_date)
            if amt < ctt:
                continue

            if r.amount < 0 and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="CASH-OVERDRAFT-CLASS",
                        audit_cycle="Cash & Bank",
                        assertions=["Classification", "Completeness"],
                        severity="HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="IAS 1 / IAS 7 (Bank Overdraft Classification)",
                        summary=(
                            f"Negative cash/bank balance (€{r.amount:,.2f}) on {r.account_code} {r.account_name} "
                            f"— reclassify bank overdraft to Current Liabilities unless right of offset exists."
                        ),
                        details={"amount": r.amount, "account_code": r.account_code, "counterparty": r.counterparty},
                    )
                )
            elif r.entry_type in {"MANUAL", "CASH_ADJ"} and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="CASH-MANUAL-ADJ",
                        audit_cycle="Cash & Bank",
                        assertions=["Existence/Occurrence", "Completeness"],
                        severity="HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="ISA 505 (Bank Confirmation & Cash Existence)",
                        summary=f"Material manual cash adjustment €{amt:,.2f} ({r.description}) — verify against independent bank reconciliation.",
                        details={"entry_type": r.entry_type, "posting_date": r.posting_date},
                    )
                )
            elif pdate and 0 <= (fye - pdate).days <= 3 and amt >= pm and amt % 1000 == 0:
                findings.append(
                    CycleFinding(
                        rule_id="CASH-YE-KITING",
                        audit_cycle="Cash & Bank",
                        assertions=["Cut-off", "Existence/Occurrence"],
                        severity="HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="ISA 505 / ISA 240 (Interbank Transfer Cut-off)",
                        summary=f"Round-sum year-end bank transfer €{amt:,.2f} on {pdate} — test bank transfer schedule for kiting / window dressing.",
                        details={"posting_date": str(pdate), "counterparty": r.counterparty},
                    )
                )
        return findings


# ── 4. Inventory & COGS (IAS 2) ────────────────────────────────────────────────
class InventoryNrvAndIntegrityTest:
    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Inventory & COGS":
                continue
            amt = abs(r.amount)
            if r.quantity is not None and r.quantity < 0:
                findings.append(
                    CycleFinding(
                        rule_id="INV-NEGATIVE-QTY",
                        audit_cycle="Inventory & COGS",
                        assertions=["Existence/Occurrence", "Accuracy"],
                        severity="HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=amt >= pm,
                        compliance_ref="IAS 2 / ISA 501 (Inventory Existence)",
                        summary=f"Negative inventory quantity ({r.quantity}) on {r.doc_number} ({r.description}) — indicates cut-off or receiving error.",
                        details={"quantity": r.quantity, "account_code": r.account_code},
                    )
                )
            if r.unit_cost is not None and r.nrv is not None and r.nrv < r.unit_cost:
                qty = abs(r.quantity) if r.quantity else 1.0
                writedown = round((r.unit_cost - r.nrv) * qty, 2)
                if writedown >= ctt:
                    findings.append(
                        CycleFinding(
                            rule_id="INV-NRV-WRITEDOWN",
                            audit_cycle="Inventory & COGS",
                            assertions=["Valuation"],
                            severity="CRITICAL" if writedown >= pm else "MEDIUM",
                            doc_number=r.doc_number,
                            amount=writedown,
                            material=writedown >= pm,
                            compliance_ref="IAS 2.9 (Lower of Cost and NRV)",
                            summary=(
                                f"Inventory NRV (€{r.nrv:,.2f}) below unit cost (€{r.unit_cost:,.2f}) on {qty:,.0f} units "
                                f"— required IAS 2 write-down of €{writedown:,.2f}."
                            ),
                            details={"unit_cost": r.unit_cost, "nrv": r.nrv, "quantity": qty, "required_writedown": writedown},
                        )
                    )
        return findings


# ── 5. Fixed & Intangible Assets (IAS 16 / IAS 38 / IAS 36) ───────────────────
class FixedAndIntangibleAssetsTest:
    REPAIR_KEYWORDS = ("repair", "maintenance", "cleaning", "routine service", "consumable", "paint")
    RESEARCH_KEYWORDS = ("research", "feasibility study", "training", "internal brand", "startup cost", "advertising")

    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Fixed & Intangible Assets":
                continue
            amt = abs(r.amount)
            desc = f"{r.account_name} {r.description}".lower()

            # IAS 16: Tangible PPE routine repairs improperly capitalized
            if r.account_code.startswith("16") and any(k in desc for k in self.REPAIR_KEYWORDS) and amt >= ctt:
                findings.append(
                    CycleFinding(
                        rule_id="FA-REPAIR-CAPITALIZED",
                        audit_cycle="Fixed & Intangible Assets",
                        assertions=["Classification", "Valuation"],
                        severity="HIGH" if amt >= pm else "MEDIUM",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=amt >= pm,
                        compliance_ref="IAS 16.12 (Tangible PPE — Day-to-Day Servicing Expensed)",
                        summary=(
                            f"Routine repair/maintenance '{r.description}' (€{amt:,.2f}) capitalized to Tangible PPE "
                            f"({r.account_code}) instead of expensed in P&L."
                        ),
                        details={"account_code": r.account_code, "description": r.description},
                    )
                )

            # IAS 38.54: Intangible Assets — Research phase / training / internal brand capitalized
            if r.account_code.startswith(("17", "18")) and any(k in desc for k in self.RESEARCH_KEYWORDS) and amt >= ctt:
                findings.append(
                    CycleFinding(
                        rule_id="INTANG-RESEARCH-CAP",
                        audit_cycle="Fixed & Intangible Assets",
                        assertions=["Classification", "Existence/Occurrence"],
                        severity="CRITICAL" if amt >= pm else "HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=amt >= pm,
                        compliance_ref="IAS 38.54 (Intangible Assets — Research Expensed)",
                        summary=(
                            f"Research / non-capitalizable cost '{r.description}' (€{amt:,.2f}) capitalized to "
                            f"Intangible Assets ({r.account_code}) — must be expensed under IAS 38.54."
                        ),
                        details={"account_code": r.account_code, "description": r.description},
                    )
                )

            # IAS 36.10: Intangible / Goodwill / PPE Impairment (Carrying Amount > Recoverable Amount `nrv`)
            if r.account_code.startswith(("16", "17", "18")) and r.nrv is not None and r.nrv < amt:
                impairment = round(amt - r.nrv, 2)
                if impairment >= ctt:
                    findings.append(
                        CycleFinding(
                            rule_id="INTANG-IMPAIRMENT",
                            audit_cycle="Fixed & Intangible Assets",
                            assertions=["Valuation"],
                            severity="CRITICAL" if impairment >= pm else "HIGH",
                            doc_number=r.doc_number,
                            amount=impairment,
                            material=impairment >= pm,
                            compliance_ref="IAS 36.10 / IAS 36.59 (Impairment of Goodwill & Non-Current Assets)",
                            summary=(
                                f"Carrying amount €{amt:,.2f} on {r.account_code} {r.account_name} exceeds recoverable "
                                f"amount €{r.nrv:,.2f} — required IAS 36 impairment loss of €{impairment:,.2f}."
                            ),
                            details={"carrying_amount": amt, "recoverable_amount": r.nrv, "impairment_loss": impairment},
                        )
                    )
        return findings


# ── 6. Leases (IFRS 16) ───────────────────────────────────────────────────────
class LeasesIfrs16Test:
    LEASE_KEYWORDS = ("lease", "office rent", "warehouse rent", "fleet rental", "equipment rental")

    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Leases (IFRS 16)":
                continue
            amt = abs(r.amount)
            desc = f"{r.account_name} {r.description}".lower()
            is_expensed = r.account_code.startswith(("6", "5"))
            if is_expensed and r.lease_term_months is not None and r.lease_term_months > 12 and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="IFRS16-OFF-BALANCE-LEASE",
                        audit_cycle="Leases (IFRS 16)",
                        assertions=["Completeness", "Classification"],
                        severity="HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="IFRS 16.22 (ROU Asset & Lease Liability Recognition)",
                        summary=(
                            f"Long-term lease ({r.lease_term_months} months, €{amt:,.2f} with {r.counterparty}) expensed "
                            f"directly to P&L ({r.account_code}) — capitalize as ROU Asset & Lease Liability under IFRS 16."
                        ),
                        details={"lease_term_months": r.lease_term_months, "account_code": r.account_code, "counterparty": r.counterparty},
                    )
                )
            elif is_expensed and any(k in desc for k in self.LEASE_KEYWORDS) and r.lease_term_months is None and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="IFRS16-TERM-UNVERIFIED",
                        audit_cycle="Leases (IFRS 16)",
                        assertions=["Completeness", "Classification"],
                        severity="MEDIUM",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="IFRS 16.5 (Short-Term Exemption Verification)",
                        summary=f"Material lease expense €{amt:,.2f} ({r.counterparty}) lacks lease term metadata — verify <=12-month IFRS 16 exemption.",
                        details={"account_code": r.account_code, "counterparty": r.counterparty},
                    )
                )
        return findings


# ── 7. Payroll & Employee Benefits (ISA 240 / IAS 19) ─────────────────────────
class PayrollAndBenefitsTest:
    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        iban_to_employees: Dict[str, List[CycleTransaction]] = {}
        for r in rows:
            if r.audit_cycle != "Payroll & Employee Benefits":
                continue
            if r.bank_account:
                iban_to_employees.setdefault(r.bank_account.upper(), []).append(r)

            # IAS 19: Post-year-end bonus/leave paid in Jan for prior-year service without accrual
            pdate = _parse_date(r.posting_date)
            sdate = _parse_date(r.service_date)
            amt = abs(r.amount)
            if pdate and sdate and pdate > fye and sdate <= fye and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="IAS19-UNACCRUED-BONUS",
                        audit_cycle="Payroll & Employee Benefits",
                        assertions=["Completeness", "Cut-off"],
                        severity="HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="IAS 19.19 (Profit-Sharing & Bonus Accruals)",
                        summary=(
                            f"Employee bonus/benefit €{amt:,.2f} ({r.description}) for {sdate} service period "
                            f"was booked post-year-end on {pdate} — verify year-end IAS 19 accrual completeness."
                        ),
                        details={"posting_date": str(pdate), "service_date": str(sdate)},
                    )
                )

        for iban, txns in iban_to_employees.items():
            distinct_people = sorted({t.counterparty for t in txns if t.counterparty})
            if len(distinct_people) > 1:
                total_amt = round(sum(abs(t.amount) for t in txns), 2)
                findings.append(
                    CycleFinding(
                        rule_id="PAY-DUPLICATE-IBAN",
                        audit_cycle="Payroll & Employee Benefits",
                        assertions=["Existence/Occurrence", "Accuracy"],
                        severity="CRITICAL",
                        doc_number=", ".join(t.doc_number for t in txns[:3]),
                        amount=total_amt,
                        material=total_amt >= pm,
                        compliance_ref="ISA 240 (Payroll Ghost Employee / Diversion)",
                        summary=(
                            f"Bank account {iban} is shared by {len(distinct_people)} employees "
                            f"({', '.join(distinct_people)}) totaling €{total_amt:,.2f} — inspect for ghost employee fraud."
                        ),
                        details={"bank_account": iban, "employees": distinct_people, "total_amount": total_amt},
                    )
                )
        return findings


# ── 8. Provisions & Contingencies (IAS 37) ────────────────────────────────────
class ProvisionsIas37Test:
    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Provisions & Contingencies":
                continue
            amt = abs(r.amount)
            pdate = _parse_date(r.posting_date)
            desc = r.description.lower()
            if amt < ctt:
                continue

            # Cookie-jar reserve release near year-end (negative provision movement / reversal)
            if (r.amount < 0 or "reversal" in desc or "release" in desc) and amt >= pm:
                is_ye = pdate is not None and 0 <= (fye - pdate).days <= 15
                findings.append(
                    CycleFinding(
                        rule_id="IAS37-COOKIE-JAR-REVERSAL",
                        audit_cycle="Provisions & Contingencies",
                        assertions=["Valuation", "Existence/Occurrence"],
                        severity="CRITICAL" if is_ye else "HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="IAS 37.59 / ISA 240 (Provision Reversal / Cookie-Jar Reserve)",
                        summary=(
                            f"Material provision release/reversal €{amt:,.2f} ({r.description}) posted {r.posting_date} "
                            f"— verify objective settlement evidence to rule out earnings smoothing."
                        ),
                        details={"posting_date": r.posting_date, "description": r.description},
                    )
                )
        return findings


# ── 9. Income Taxes (IAS 12) ──────────────────────────────────────────────────
class IncomeTaxesIas12Test:
    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Income Taxes (IAS 12)":
                continue
            amt = abs(r.amount)
            desc = f"{r.account_name} {r.description}".lower()
            if amt < ctt:
                continue

            # IAS 12.81(c): Effective Tax Rate (ETR) Reconciliation Anomaly (> 5pp deviation from statutory rate)
            if r.tax_base_pbt is not None and r.tax_base_pbt > 0 and r.statutory_tax_rate is not None:
                etr = round((r.amount / r.tax_base_pbt) * 100.0, 2)
                expected_tax = round(r.tax_base_pbt * (r.statutory_tax_rate / 100.0), 2)
                tax_gap = round(abs(expected_tax - r.amount), 2)
                if abs(etr - r.statutory_tax_rate) >= 5.0 and tax_gap >= pm:
                    findings.append(
                        CycleFinding(
                            rule_id="IAS12-ETR-VARIANCE",
                            audit_cycle="Income Taxes (IAS 12)",
                            assertions=["Accuracy", "Completeness"],
                            severity="HIGH",
                            doc_number=r.doc_number,
                            amount=tax_gap,
                            material=True,
                            compliance_ref="IAS 12.81(c) (Effective Tax Rate Reconciliation)",
                            summary=(
                                f"Effective Tax Rate ({etr:.1f}%) deviates sharply from statutory rate "
                                f"({r.statutory_tax_rate:.1f}%) on PBT €{r.tax_base_pbt:,.2f} (tax variance €{tax_gap:,.2f})."
                            ),
                            details={"etr_pct": etr, "statutory_rate_pct": r.statutory_tax_rate, "expected_tax": expected_tax, "booked_tax": r.amount},
                        )
                    )

            # IAS 12.34: Deferred Tax Asset (DTA) recoverability risk when loss carryforward / no taxable profit
            if ("deferred tax asset" in desc or "dta" in desc) and ("loss" in desc or (r.tax_base_pbt is not None and r.tax_base_pbt <= 0)) and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="IAS12-DTA-RECOVERABILITY",
                        audit_cycle="Income Taxes (IAS 12)",
                        assertions=["Valuation", "Existence/Occurrence"],
                        severity="HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="IAS 12.34 (Deferred Tax Asset Recoverability)",
                        summary=(
                            f"Material Deferred Tax Asset €{amt:,.2f} recognized on tax losses without convincing "
                            f"future taxable profit evidence — test IAS 12.34 recoverability."
                        ),
                        details={"account_code": r.account_code, "description": r.description},
                    )
                )
        return findings


# ── 10. Equity, Loans & Finance Costs (IAS 1 / IAS 24 / IAS 23) ───────────────
class EquityAndFinancingTest:
    RELATED_PARTY_KEYWORDS = ("related party", "shareholder", "director", "affiliate", "parent company", "intercompany loan")

    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Equity, Loans & Finance Costs":
                continue
            amt = abs(r.amount)
            if amt < ctt:
                continue
            ddate = _parse_date(r.due_date)
            desc = f"{r.account_name} {r.description} {r.counterparty}".lower()

            if r.account_code.startswith(("25", "26")) and ddate and amt >= pm:
                days_to_maturity = (ddate - fye).days
                if 0 <= days_to_maturity <= 365:
                    findings.append(
                        CycleFinding(
                            rule_id="LOAN-CURRENT-RECLASS",
                            audit_cycle="Equity, Loans & Finance Costs",
                            assertions=["Classification", "Completeness"],
                            severity="HIGH",
                            doc_number=r.doc_number,
                            amount=amt,
                            material=True,
                            compliance_ref="IAS 1.69 (Current vs Non-Current Debt Classification)",
                            summary=(
                                f"Long-term loan €{amt:,.2f} ({r.counterparty}) matures on {ddate} "
                                f"({days_to_maturity} days after FYE {fye}) — reclassify to Current Liabilities."
                            ),
                            details={"due_date": str(ddate), "days_to_maturity": days_to_maturity, "counterparty": r.counterparty},
                        )
                    )

            if any(k in desc for k in self.RELATED_PARTY_KEYWORDS) and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="LOAN-RELATED-PARTY",
                        audit_cycle="Equity, Loans & Finance Costs",
                        assertions=["Classification", "Existence/Occurrence"],
                        severity="CRITICAL",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="IAS 24 (Related Party Disclosures & Financing)",
                        summary=(
                            f"Material related-party financing €{amt:,.2f} ({r.counterparty}: '{r.description}') "
                            f"— verify board authorization, arm's-length interest, and IAS 24 footnote disclosure."
                        ),
                        details={"counterparty": r.counterparty, "description": r.description},
                    )
                )

            if r.account_code.startswith(("30", "31", "32", "33", "34", "35")) and r.entry_type == "MANUAL" and amt >= pm and not r.po_ref:
                findings.append(
                    CycleFinding(
                        rule_id="EQ-UNAPPROVED-MOVEMENT",
                        audit_cycle="Equity, Loans & Finance Costs",
                        assertions=["Existence/Occurrence", "Classification"],
                        severity="HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="IAS 1.106 (Statement of Changes in Equity)",
                        summary=(
                            f"Material manual equity/retained-earnings movement €{amt:,.2f} on {r.account_code} "
                            f"without board resolution reference — verify it does not bypass P&L."
                        ),
                        details={"account_code": r.account_code, "description": r.description},
                    )
                )

            # IAS 23: Improper capitalization of general borrowing costs to non-qualifying assets
            if r.account_code.startswith("75") and ("capitalized" in desc or "non-qualifying" in desc) and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="IAS23-BORROWING-CAP",
                        audit_cycle="Equity, Loans & Finance Costs",
                        assertions=["Classification", "Valuation"],
                        severity="HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="IAS 23.8 (Borrowing Costs Capitalization)",
                        summary=f"Borrowing cost €{amt:,.2f} capitalized ('{r.description}') — verify qualifying asset eligibility under IAS 23.",
                        details={"account_code": r.account_code, "description": r.description},
                    )
                )
        return findings


# ── 11. FX & Multi-Currency Revaluation (IAS 21) ──────────────────────────────
class FxRevaluationIas21Test:
    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            # Check IAS 21 closing rate on ANY foreign-currency monetary item OR explicit FX cycle entries
            amt = abs(r.amount)
            is_fx_cycle = r.audit_cycle == "FX & Revaluation (IAS 21)"
            if r.currency != "EUR" and r.booked_rate and r.closing_rate and r.booked_rate > 0:
                fc_amount = amt / r.booked_rate
                revalued_eur = fc_amount * r.closing_rate
                unbooked_fx = round(abs(revalued_eur - amt), 2)
                if unbooked_fx >= ctt:
                    findings.append(
                        CycleFinding(
                            rule_id="FX-CLOSING-RATE",
                            audit_cycle="FX & Revaluation (IAS 21)",
                            assertions=["Valuation", "Accuracy"],
                            severity="CRITICAL" if unbooked_fx >= pm else "MEDIUM",
                            doc_number=r.doc_number,
                            amount=unbooked_fx,
                            material=unbooked_fx >= pm,
                            compliance_ref="IAS 21.23 (Year-End Closing Rate Revaluation)",
                            summary=(
                                f"Foreign-currency item ({r.currency}, booked @ {r.booked_rate} vs FYE closing rate "
                                f"{r.closing_rate}) has unbooked IAS 21 FX revaluation variance of €{unbooked_fx:,.2f}."
                            ),
                            details={
                                "currency": r.currency,
                                "booked_rate": r.booked_rate,
                                "closing_rate": r.closing_rate,
                                "booked_eur": amt,
                                "revalued_eur": round(revalued_eur, 2),
                                "unbooked_fx": unbooked_fx,
                            },
                        )
                    )

            if is_fx_cycle and r.entry_type in {"MANUAL", "FX_ADJ"} and amt >= pm:
                desc = r.description.lower()
                if "oci" in desc or "equity" in desc or "override" in desc:
                    findings.append(
                        CycleFinding(
                            rule_id="FX-MANUAL-OCI-MISCLASS",
                            audit_cycle="FX & Revaluation (IAS 21)",
                            assertions=["Classification", "Accuracy"],
                            severity="CRITICAL",
                            doc_number=r.doc_number,
                            amount=amt,
                            material=True,
                            compliance_ref="IAS 21.28 (FX Differences Recognized in P&L)",
                            summary=(
                                f"Material manual FX adjustment €{amt:,.2f} ('{r.description}') routed to OCI/Equity "
                                f"or overridden — monetary FX differences must flow through P&L under IAS 21.28."
                            ),
                            details={"entry_type": r.entry_type, "description": r.description},
                        )
                    )
        return findings


# ── 12. P&L Integrity, Cash Flow Statement (IAS 7) & GL Closing (ISA 240) ─────
class PnlCashFlowAndClosingTest:
    NON_CASH_KEYWORDS = ("depreciation", "amortization", "impairment", "debt-to-equity", "share-based", "non-cash")
    INVESTING_FINANCING_IN_CFO = ("capex", "ppe purchase", "machinery purchase", "loan proceeds", "dividend paid", "share issue")

    def evaluate(self, rows: Sequence[CycleTransaction], *, fye: date, pm: float, ctt: float) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        cfo_total = 0.0
        has_cfo = False

        for r in rows:
            if r.audit_cycle != "P&L, Cash Flow & GL Closing":
                continue
            amt = abs(r.amount)
            pdate = _parse_date(r.posting_date)
            desc = f"{r.account_name} {r.description}".lower()
            if amt < ctt:
                continue

            # 1. IAS 7 Cash Flow Statement Classification & Non-Cash Checks
            if r.cf_section == "CFO":
                cfo_total += r.amount
                has_cfo = True
                if any(k in desc for k in self.INVESTING_FINANCING_IN_CFO) and amt >= pm:
                    findings.append(
                        CycleFinding(
                            rule_id="IAS7-CF-MISCLASS",
                            audit_cycle="P&L, Cash Flow & GL Closing",
                            assertions=["Classification", "Accuracy"],
                            severity="CRITICAL",
                            doc_number=r.doc_number,
                            amount=amt,
                            material=True,
                            compliance_ref="IAS 7.10–17 (Cash Flow Activity Classification)",
                            summary=(
                                f"Investing/Financing cash flow '{r.description}' (€{amt:,.2f}) was misclassified into "
                                f"Operating Cash Flow (CFO) — distorts operating cash generation."
                            ),
                            details={"cf_section": r.cf_section, "description": r.description},
                        )
                    )
            if r.cf_section in {"CFO", "CFI", "CFF"} and any(k in desc for k in self.NON_CASH_KEYWORDS) and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="IAS7-NONCASH-IN-CF",
                        audit_cycle="P&L, Cash Flow & GL Closing",
                        assertions=["Existence/Occurrence", "Classification"],
                        severity="HIGH",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=True,
                        compliance_ref="IAS 7.43 (Exclusion of Non-Cash Transactions)",
                        summary=(
                            f"Non-cash transaction '{r.description}' (€{amt:,.2f}) included inside Cash Flow section "
                            f"{r.cf_section} — must be excluded from Cash Flows and disclosed separately."
                        ),
                        details={"cf_section": r.cf_section, "description": r.description},
                    )
                )

            # 2. ISA 240.32 Top-Side / Post-Close Manual GL Closing Entries
            if not r.cf_section:
                is_post_close = pdate is not None and pdate > fye
                is_suspense = "suspense" in desc or "top-side" in desc or "override" in desc
                if (is_post_close or is_suspense or r.entry_type == "CLOSING") and amt >= pm:
                    findings.append(
                        CycleFinding(
                            rule_id="GL-TOPSIDE-CLOSING",
                            audit_cycle="P&L, Cash Flow & GL Closing",
                            assertions=["Existence/Occurrence", "Accuracy", "Classification"],
                            severity="CRITICAL" if (is_post_close or is_suspense) else "HIGH",
                            doc_number=r.doc_number,
                            amount=amt,
                            material=True,
                            compliance_ref="ISA 240.32 (Management Override / Top-Side Entries)",
                            summary=(
                                f"Material GL Closing / top-side entry €{amt:,.2f} on {r.account_code} {r.account_name} "
                                f"(posted {r.posting_date}): '{r.description}'."
                            ),
                            details={"posting_date": r.posting_date, "account_code": r.account_code, "post_close": is_post_close},
                        )
                    )

        # 3. Quality of Earnings Check: Negative Operating Cash Flow despite Positive Reported Net Income / PBT
        pbt_samples = [r.tax_base_pbt for r in rows if r.tax_base_pbt is not None and r.tax_base_pbt > 0]
        if has_cfo and pbt_samples and cfo_total < 0 and abs(cfo_total) >= pm:
            reported_pbt = max(pbt_samples)
            findings.append(
                CycleFinding(
                    rule_id="IAS7-QOE-CFO-DIVERGENCE",
                    audit_cycle="P&L, Cash Flow & GL Closing",
                    assertions=["Valuation", "Existence/Occurrence"],
                    severity="HIGH",
                    doc_number="CF-SUMMARY",
                    amount=round(abs(cfo_total), 2),
                    material=True,
                    compliance_ref="IAS 7 / ISA 520 (Quality of Earnings — CFO vs Net Profit)",
                    summary=(
                        f"Operating Cash Flow is negative (€{cfo_total:,.2f}) while reported pre-tax profit is "
                        f"positive (€{reported_pbt:,.2f}) — high risk of aggressive revenue accruals or working capital distress."
                    ),
                    details={"cfo_total": round(cfo_total, 2), "reported_pbt": reported_pbt},
                )
            )

        return findings


class CycleAssertionAuditEngine:
    """Orchestrates all 12 Full-IFRS Audit Cycle substantive tests and builds the 12x6 Assertion Matrix."""

    def __init__(self, tests: Optional[Sequence[CycleSubstantiveTest]] = None) -> None:
        self._tests: List[CycleSubstantiveTest] = list(
            tests
            if tests is not None
            else [
                RevenueCutOffAndAgingTest(),
                PurchasesThreeWayMatchAndSurlTest(),
                CashBankWindowDressingTest(),
                InventoryNrvAndIntegrityTest(),
                FixedAndIntangibleAssetsTest(),
                LeasesIfrs16Test(),
                PayrollAndBenefitsTest(),
                ProvisionsIas37Test(),
                IncomeTaxesIas12Test(),
                EquityAndFinancingTest(),
                FxRevaluationIas21Test(),
                PnlCashFlowAndClosingTest(),
            ]
        )

    def analyze(
        self,
        rows: Sequence[CycleTransaction],
        *,
        performance_materiality: float = 10_000.0,
        clearly_trivial: float = 500.0,
        fiscal_year_end: str = "2026-12-31",
        selected_cycles: Optional[Sequence[str]] = None,
    ) -> CycleAuditReport:
        fye = _parse_date(fiscal_year_end)
        if fye is None:
            raise AuditInputError(f"Invalid fiscal year end '{fiscal_year_end}'. Use YYYY-MM-DD.")
        pm = max(float(performance_materiality), 1.0)
        ctt = max(float(clearly_trivial), 0.0)

        active_cycles = [c for c in AUDIT_CYCLES if c in set(selected_cycles)] if selected_cycles else list(AUDIT_CYCLES)
        active_set = set(active_cycles)

        raw_findings: List[CycleFinding] = []
        for test in self._tests:
            raw_findings.extend(test.evaluate(rows, fye=fye, pm=pm, ctt=ctt))

        findings: List[CycleFinding] = []
        trivial_filtered = 0
        for f in raw_findings:
            if f.audit_cycle not in active_set:
                continue
            if f.amount < ctt and f.severity != "CRITICAL":
                trivial_filtered += 1
            else:
                findings.append(f)

        sev_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        findings.sort(key=lambda x: (sev_rank.get(x.severity, 9), -x.amount))

        matrix: List[CycleMatrixRow] = []
        for cyc in active_cycles:
            cyc_rows = [r for r in rows if r.audit_cycle == cyc]
            cyc_findings = [f for f in findings if f.audit_cycle == cyc]
            mat_findings = [f for f in cyc_findings if f.material]

            assertion_status: Dict[str, str] = {}
            for a in AUDIT_ASSERTIONS:
                if not cyc_rows and not cyc_findings:
                    assertion_status[a] = "N/A"
                    continue
                hit = [f for f in cyc_findings if a in f.assertions]
                if any(f.severity == "CRITICAL" or f.material for f in hit):
                    assertion_status[a] = "FAIL"
                elif hit:
                    assertion_status[a] = "WARNING"
                else:
                    assertion_status[a] = "PASS"

            if not cyc_rows and not cyc_findings:
                status = "NOT_TESTED"
            elif any(f.severity == "CRITICAL" or f.material for f in cyc_findings):
                status = "FAIL"
            elif cyc_findings:
                status = "WARNING"
            else:
                status = "PASS"

            matrix.append(
                CycleMatrixRow(
                    audit_cycle=cyc,
                    fs_scope=CYCLE_FS_SCOPE.get(cyc, "BS + P&L"),
                    entries_tested=len(cyc_rows),
                    total_exposure=round(sum(abs(r.amount) for r in cyc_rows), 2),
                    findings_count=len(cyc_findings),
                    material_findings_count=len(mat_findings),
                    status=status,
                    assertion_status=assertion_status,
                )
            )

        return CycleAuditReport(
            records_analyzed=len(rows),
            fiscal_year_end=str(fye),
            performance_materiality=round(pm, 2),
            clearly_trivial=round(ctt, 2),
            trivial_filtered_count=trivial_filtered,
            findings_count=len(findings),
            material_findings_count=sum(1 for f in findings if f.material),
            critical_count=sum(1 for f in findings if f.severity == "CRITICAL"),
            high_count=sum(1 for f in findings if f.severity == "HIGH"),
            matrix=matrix,
            findings=findings,
        )
