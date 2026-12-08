"""Financial Statement Audit Cycles & Assertions Substantive Testing Engine (ISA 330 / IFRS).

Pure Python domain module — zero framework dependencies, 100% deterministic & Zero-LLM.
Maps General Ledger / sub-ledger transactions into 7 Financial Statement Audit Cycles,
executes materiality-aware substantive tests per cycle, and builds a 7x6 Audit Assertions
Coverage Matrix (Existence/Occurrence, Completeness, Accuracy, Cut-off, Valuation, Classification).
"""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Dict, List, Optional, Protocol, Sequence


AUDIT_CYCLES: List[str] = [
    "Revenue & AR",
    "Purchases & AP",
    "Cash & Bank",
    "Inventory",
    "Fixed Assets",
    "Payroll & OpEx",
    "Equity & Financing",
    "GL Closing",
]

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
    amount: float
    entry_type: str                 # AUTO, MANUAL, CLOSING, CREDIT_MEMO, PAYROLL, CASH_ADJ
    counterparty: str               # Customer, Vendor, Employee, Bank
    description: str
    due_date: str = ""              # For AR/AP Aging
    service_date: str = ""          # For Cut-off & SURL (Search for Unrecorded Liabilities)
    po_ref: str = ""                # For 3-Way Match
    grn_ref: str = ""               # For 3-Way Match
    po_amount: Optional[float] = None
    grn_amount: Optional[float] = None
    bank_account: str = ""          # For Payroll duplicate IBAN / ghost employee test
    unit_cost: Optional[float] = None
    nrv: Optional[float] = None     # For IAS 2 Inventory NRV valuation test
    quantity: Optional[float] = None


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
    """Maps standard 4-digit IFRS / SAP Chart of Accounts codes into 7 Audit Cycles."""

    @staticmethod
    def resolve(account_code: str, explicit_cycle: str = "", entry_type: str = "") -> str:
        et = (entry_type or "").strip().upper()
        if et == "CLOSING":
            return "GL Closing"
        cleaned = (explicit_cycle or "").strip()
        if cleaned in AUDIT_CYCLES:
            return cleaned
        code = (account_code or "").strip()
        if code.startswith(("10", "11")):
            return "Cash & Bank"
        if code.startswith(("12", "4")):
            return "Revenue & AR"
        if code.startswith(("14", "50")):
            return "Inventory"
        if code.startswith(("16", "17", "68")):
            return "Fixed Assets"
        if code.startswith(("20", "21", "51")):
            return "Purchases & AP"
        if code.startswith(("61", "62", "63", "64", "65", "66", "67")):
            return "Payroll & OpEx"
        if code.startswith(("25", "26", "30", "31", "32", "33", "34", "35")):
            return "Equity & Financing"
        return "GL Closing"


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
        return float(s)
    except ValueError:
        return None


def parse_cycle_transactions_csv(csv_text: str) -> List[CycleTransaction]:
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    rows: List[CycleTransaction] = []
    for r in reader:
        if not r.get("doc_number"):
            continue
        acc = (r.get("account_code") or "").strip()
        et = (r.get("entry_type") or "AUTO").strip().upper()
        cyc = CoACycleMapper.resolve(acc, r.get("audit_cycle", ""), et)
        rows.append(
            CycleTransaction(
                doc_number=r["doc_number"].strip(),
                posting_date=(r.get("posting_date") or "").strip(),
                account_code=acc,
                account_name=(r.get("account_name") or "").strip(),
                audit_cycle=cyc,
                amount=float(r.get("amount") or 0.0),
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


class RevenueCutOffAndAgingTest:
    """Revenue & AR: IFRS 15 Year-End Cut-Off, Post-YE Credit Memos & IFRS 9 AR Aging Valuation."""

    def evaluate(
        self,
        rows: Sequence[CycleTransaction],
        *,
        fye: date,
        pm: float,
        ctt: float,
    ) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Revenue & AR":
                continue
            amt = abs(r.amount)
            pdate = _parse_date(r.posting_date)
            sdate = _parse_date(r.service_date)
            ddate = _parse_date(r.due_date)

            # 1. Year-end Cut-off window: last 5 days of FY, manual or delivery after FYE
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
                                summary=(
                                    f"Material manual revenue entry €{amt:,.2f} posted {days_to_fye} day(s) "
                                    f"before year-end ({pdate}) for {r.counterparty}."
                                ),
                                details={"posting_date": str(pdate), "counterparty": r.counterparty},
                            )
                        )

                # 2. Large post-year-end Credit Memo reversal (channel stuffing indicator)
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

            # 3. IFRS 9 AR Aging (> 90 days past due as of FYE)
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


class PurchasesThreeWayMatchAndSurlTest:
    """Purchases & AP: 3-Way Match (PO-GRN-Invoice) & Search for Unrecorded Liabilities (SURL)."""

    def evaluate(
        self,
        rows: Sequence[CycleTransaction],
        *,
        fye: date,
        pm: float,
        ctt: float,
    ) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Purchases & AP":
                continue
            amt = abs(r.amount)
            pdate = _parse_date(r.posting_date)
            sdate = _parse_date(r.service_date)

            # 1. 3-Way Match: Missing PO or GRN on material invoice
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

            # 2. 3-Way Match: Price / Quantity Variance between Invoice, PO, and GRN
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

            # 3. Search for Unrecorded Liabilities (SURL): Posted post-FYE for pre-FYE service/delivery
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


class CashBankWindowDressingTest:
    """Cash & Bank: Year-end Kiting / Window Dressing & Unreferenced Manual Cash Adjustments."""

    def evaluate(
        self,
        rows: Sequence[CycleTransaction],
        *,
        fye: date,
        pm: float,
        ctt: float,
    ) -> List[CycleFinding]:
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
                        summary=(
                            f"Material manual cash adjustment €{amt:,.2f} ({r.description}) — verify against "
                            f"independent bank statement & reconciliation."
                        ),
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
                        summary=(
                            f"Round-sum year-end bank transfer €{amt:,.2f} on {pdate} — test bank transfer schedule "
                            f"for kiting / window dressing."
                        ),
                        details={"posting_date": str(pdate), "counterparty": r.counterparty},
                    )
                )
        return findings


class InventoryNrvAndIntegrityTest:
    """Inventory: IAS 2 Net Realizable Value (NRV < Cost) & Negative Stock / Manual Write-up."""

    def evaluate(
        self,
        rows: Sequence[CycleTransaction],
        *,
        fye: date,
        pm: float,
        ctt: float,
    ) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Inventory":
                continue
            amt = abs(r.amount)
            if r.quantity is not None and r.quantity < 0:
                findings.append(
                    CycleFinding(
                        rule_id="INV-NEGATIVE-QTY",
                        audit_cycle="Inventory",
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
                            audit_cycle="Inventory",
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


class FixedAssetsCapExClassificationTest:
    """Fixed Assets: IAS 16 Repair/Maintenance Expensing vs Capitalization Classification."""

    REPAIR_KEYWORDS = ("repair", "maintenance", "cleaning", "routine service", "consumable", "paint")

    def evaluate(
        self,
        rows: Sequence[CycleTransaction],
        *,
        fye: date,
        pm: float,
        ctt: float,
    ) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Fixed Assets":
                continue
            amt = abs(r.amount)
            desc = r.description.lower()
            if r.account_code.startswith(("16", "17")) and any(k in desc for k in self.REPAIR_KEYWORDS) and amt >= ctt:
                findings.append(
                    CycleFinding(
                        rule_id="FA-REPAIR-CAPITALIZED",
                        audit_cycle="Fixed Assets",
                        assertions=["Classification", "Valuation"],
                        severity="HIGH" if amt >= pm else "MEDIUM",
                        doc_number=r.doc_number,
                        amount=amt,
                        material=amt >= pm,
                        compliance_ref="IAS 16.12 (Day-to-Day Servicing Expensed)",
                        summary=(
                            f"Routine repair/maintenance '{r.description}' (€{amt:,.2f}) was capitalized to Fixed Assets "
                            f"({r.account_code}) instead of expensed in P&L."
                        ),
                        details={"account_code": r.account_code, "description": r.description},
                    )
                )
        return findings


class PayrollGhostAndDuplicateBankTest:
    """Payroll & OpEx: Duplicate Bank Account / IBAN across Employees (Ghost Employee Fraud)."""

    def evaluate(
        self,
        rows: Sequence[CycleTransaction],
        *,
        fye: date,
        pm: float,
        ctt: float,
    ) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        iban_to_employees: Dict[str, List[CycleTransaction]] = {}
        for r in rows:
            if r.audit_cycle != "Payroll & OpEx":
                continue
            if r.bank_account:
                iban_to_employees.setdefault(r.bank_account.upper(), []).append(r)

        for iban, txns in iban_to_employees.items():
            distinct_people = sorted({t.counterparty for t in txns if t.counterparty})
            if len(distinct_people) > 1:
                total_amt = round(sum(abs(t.amount) for t in txns), 2)
                findings.append(
                    CycleFinding(
                        rule_id="PAY-DUPLICATE-IBAN",
                        audit_cycle="Payroll & OpEx",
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


class EquityAndFinancingTest:
    """Equity & Financing: IAS 1 Current/Non-Current Loan Reclassification, IAS 24 Related-Party Loans & Direct Equity Movements."""

    RELATED_PARTY_KEYWORDS = ("related party", "shareholder", "director", "affiliate", "parent company", "intercompany loan")

    def evaluate(
        self,
        rows: Sequence[CycleTransaction],
        *,
        fye: date,
        pm: float,
        ctt: float,
    ) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "Equity & Financing":
                continue
            amt = abs(r.amount)
            if amt < ctt:
                continue
            ddate = _parse_date(r.due_date)
            desc = f"{r.account_name} {r.description} {r.counterparty}".lower()

            # 1. IAS 1.69: Long-term loan maturing within 12 months of FYE must be reclassified to Current Liabilities
            if r.account_code.startswith(("25", "26")) and ddate and amt >= pm:
                days_to_maturity = (ddate - fye).days
                if 0 <= days_to_maturity <= 365:
                    findings.append(
                        CycleFinding(
                            rule_id="LOAN-CURRENT-RECLASS",
                            audit_cycle="Equity & Financing",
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

            # 2. IAS 24: Material Related-Party / Shareholder Loan Disclosure & Arm's-Length Check
            if any(k in desc for k in self.RELATED_PARTY_KEYWORDS) and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="LOAN-RELATED-PARTY",
                        audit_cycle="Equity & Financing",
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

            # 3. IAS 1.106: Direct-to-Equity manual adjustment / dividend without board resolution reference
            if r.account_code.startswith(("30", "31", "32", "33", "34", "35")) and r.entry_type == "MANUAL" and amt >= pm and not r.po_ref:
                findings.append(
                    CycleFinding(
                        rule_id="EQ-UNAPPROVED-MOVEMENT",
                        audit_cycle="Equity & Financing",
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
        return findings


class GlClosingTopSideEntryTest:
    """GL Closing: Post-Close Top-Side Manual Journal Entries & Suspense Accounts (ISA 240)."""

    def evaluate(
        self,
        rows: Sequence[CycleTransaction],
        *,
        fye: date,
        pm: float,
        ctt: float,
    ) -> List[CycleFinding]:
        findings: List[CycleFinding] = []
        for r in rows:
            if r.audit_cycle != "GL Closing":
                continue
            amt = abs(r.amount)
            pdate = _parse_date(r.posting_date)
            if amt < ctt:
                continue
            is_post_close = pdate is not None and pdate > fye
            is_suspense = "suspense" in r.account_name.lower() or "top-side" in r.description.lower() or "override" in r.description.lower()
            if (is_post_close or is_suspense or r.entry_type == "CLOSING") and amt >= pm:
                findings.append(
                    CycleFinding(
                        rule_id="GL-TOPSIDE-CLOSING",
                        audit_cycle="GL Closing",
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
        return findings


class CycleAssertionAuditEngine:
    """Orchestrates all 7 Audit Cycle substantive tests and builds the 7x6 Assertion Matrix."""

    def __init__(self, tests: Optional[Sequence[CycleSubstantiveTest]] = None) -> None:
        self._tests: List[CycleSubstantiveTest] = list(
            tests
            if tests is not None
            else [
                RevenueCutOffAndAgingTest(),
                PurchasesThreeWayMatchAndSurlTest(),
                CashBankWindowDressingTest(),
                InventoryNrvAndIntegrityTest(),
                FixedAssetsCapExClassificationTest(),
                PayrollGhostAndDuplicateBankTest(),
                EquityAndFinancingTest(),
                GlClosingTopSideEntryTest(),
            ]
        )

    def analyze(
        self,
        rows: Sequence[CycleTransaction],
        *,
        performance_materiality: float = 10_000.0,
        clearly_trivial: float = 500.0,
        fiscal_year_end: str = "2026-12-31",
    ) -> CycleAuditReport:
        fye = _parse_date(fiscal_year_end) or date(2026, 12, 31)
        pm = max(float(performance_materiality), 1.0)
        ctt = max(float(clearly_trivial), 0.0)

        raw_findings: List[CycleFinding] = []
        for test in self._tests:
            raw_findings.extend(test.evaluate(rows, fye=fye, pm=pm, ctt=ctt))

        # Filter trivial findings (< CTT) unless CRITICAL fraud (e.g. duplicate payroll IBAN)
        findings: List[CycleFinding] = []
        trivial_filtered = 0
        for f in raw_findings:
            if f.amount < ctt and f.severity != "CRITICAL":
                trivial_filtered += 1
            else:
                findings.append(f)

        sev_rank = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
        findings.sort(key=lambda x: (sev_rank.get(x.severity, 9), -x.amount))

        # Build 7x6 Audit Assertions Coverage Matrix
        matrix: List[CycleMatrixRow] = []
        for cyc in AUDIT_CYCLES:
            cyc_rows = [r for r in rows if r.audit_cycle == cyc]
            cyc_findings = [f for f in findings if f.audit_cycle == cyc]
            mat_findings = [f for f in cyc_findings if f.material]

            assertion_status: Dict[str, str] = {}
            for a in AUDIT_ASSERTIONS:
                if not cyc_rows:
                    assertion_status[a] = "N/A"
                    continue
                hit = [f for f in cyc_findings if a in f.assertions]
                if any(f.severity == "CRITICAL" or f.material for f in hit):
                    assertion_status[a] = "FAIL"
                elif hit:
                    assertion_status[a] = "WARNING"
                else:
                    assertion_status[a] = "PASS"

            if not cyc_rows:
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
