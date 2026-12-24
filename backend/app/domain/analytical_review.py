"""Planning & Preliminary Analytical Review Domain Engine (ISA 315 / ISA 320 / ISA 520).

Pure Python, zero external framework dependencies, 100% deterministic & explainable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence

from .csv_input import AuditInputError, parse_amount, read_csv_rows


@dataclass(frozen=True)
class TrialBalanceRow:
    account_code: str
    account_name: str
    category: str       # ASSET, LIABILITY, EQUITY, REVENUE, COGS, OPEX
    audit_cycle: str    # Cash & Bank, Revenue & AR, Purchases & AP, Inventory, Fixed Assets, Payroll & OpEx, Equity & Financing
    py_closing: float   # Prior Year closing balance (signed or positive natural balance)
    cy_opening: float   # Current Year opening balance (must equal py_closing)
    cy_debit: float     # Current Year total debit movement
    cy_credit: float    # Current Year total credit movement
    cy_closing: float   # Current Year closing balance


@dataclass(frozen=True)
class IntegrityCheckResult:
    balanced_debits_credits: bool
    total_cy_debit: float
    total_cy_credit: float
    debit_credit_diff: float
    rollforward_clean: bool
    rollforward_mismatches: List[Dict[str, object]]


@dataclass(frozen=True)
class MaterialityThresholds:
    benchmark: str          # "pbt", "revenue", "total_assets"
    benchmark_value: float
    benchmark_pct: float
    overall_materiality: float
    performance_materiality: float
    clearly_trivial: float


@dataclass(frozen=True)
class FluxVarianceItem:
    account_code: str
    account_name: str
    category: str
    audit_cycle: str
    py_closing: float
    cy_closing: float
    delta_amount: float
    delta_pct: Optional[float]
    significant: bool
    severity: str           # NORMAL, MEDIUM, HIGH
    reason: str


@dataclass(frozen=True)
class FinancialRatioComparison:
    ratio_name: str
    py_value: Optional[float]
    cy_value: Optional[float]
    delta: Optional[float]
    unit: str               # "%", "days", "x"
    flagged: bool
    audit_implication: str


@dataclass(frozen=True)
class ScopingRecommendation:
    audit_cycle: str
    risk_level: str         # HIGH, MEDIUM, LOW
    in_scope: bool
    target_assertions: List[str]
    drivers: List[str]


@dataclass(frozen=True)
class AnalyticalReviewReport:
    records_analyzed: int
    integrity: IntegrityCheckResult
    materiality: MaterialityThresholds
    flux_analysis: List[FluxVarianceItem]
    significant_variances_count: int
    ratios: List[FinancialRatioComparison]
    scoping: List[ScopingRecommendation]
    input_sha256: str = ""


CYCLE_ASSERTIONS: Dict[str, List[str]] = {
    "Revenue & AR": ["Occurrence", "Cut-off", "Accuracy", "Valuation (Allowance)"],
    "Purchases & AP": ["Completeness", "Cut-off", "Accuracy", "Obligations"],
    "Cash & Bank": ["Existence", "Completeness", "Rights & Obligations"],
    "Inventory": ["Existence", "Valuation (NRV/Obsolescence)", "Completeness"],
    "Fixed Assets": ["Existence", "Valuation (Depreciation/Impairment)", "Rights"],
    "Payroll & OpEx": ["Occurrence", "Completeness", "Accuracy", "Classification"],
    "Equity & Financing": ["Completeness", "Classification", "Presentation & Disclosure"],
}


def parse_trial_balance_csv(csv_text: str) -> List[TrialBalanceRow]:
    amount_columns = ["py_closing", "cy_opening", "cy_debit", "cy_credit", "cy_closing"]
    source = read_csv_rows(csv_text, ["account_code", "category", *amount_columns], key_column="account_code")
    rows: List[TrialBalanceRow] = []
    for r in source:
        code = r["account_code"].strip()
        rows.append(
            TrialBalanceRow(
                account_code=code,
                account_name=r.get("account_name", "").strip(),
                category=r.get("category", "OPEX").strip().upper(),
                audit_cycle=r.get("audit_cycle", "Payroll & OpEx").strip(),
                py_closing=parse_amount(r, "py_closing", code),
                cy_opening=parse_amount(r, "cy_opening", code),
                cy_debit=parse_amount(r, "cy_debit", code),
                cy_credit=parse_amount(r, "cy_credit", code),
                cy_closing=parse_amount(r, "cy_closing", code),
            )
        )
    return rows


class TrialBalanceIntegrityChecker:
    """Checks Debit == Credit balance and PY Closing == CY Opening roll-forward."""

    def check(self, rows: Sequence[TrialBalanceRow], tolerance: float = 0.01) -> IntegrityCheckResult:
        tot_dr = sum(r.cy_debit for r in rows)
        tot_cr = sum(r.cy_credit for r in rows)
        diff = round(tot_dr - tot_cr, 2)

        mismatches: List[Dict[str, object]] = []
        for r in rows:
            # Balance sheet accounts carry opening balances forward; P&L accounts reset to 0
            if r.category in {"ASSET", "LIABILITY", "EQUITY"}:
                if abs(r.cy_opening - r.py_closing) > tolerance:
                    mismatches.append({
                        "account_code": r.account_code,
                        "account_name": r.account_name,
                        "py_closing": round(r.py_closing, 2),
                        "cy_opening": round(r.cy_opening, 2),
                        "diff": round(r.cy_opening - r.py_closing, 2),
                    })

        return IntegrityCheckResult(
            balanced_debits_credits=abs(diff) <= tolerance,
            total_cy_debit=round(tot_dr, 2),
            total_cy_credit=round(tot_cr, 2),
            debit_credit_diff=diff,
            rollforward_clean=len(mismatches) == 0,
            rollforward_mismatches=mismatches,
        )


class MaterialityCalculator:
    """ISA 320 Materiality Calculator (Overall, Performance, Clearly Trivial)."""

    BENCHMARK_DEFAULTS = {
        "pbt": 0.05,          # 5% of Profit Before Tax
        "revenue": 0.01,      # 1% of Total Revenue
        "total_assets": 0.01, # 1% of Total Assets
    }

    def compute(
        self,
        rows: Sequence[TrialBalanceRow],
        *,
        benchmark: str = "revenue",
        benchmark_pct: Optional[float] = None,
        pm_ratio: float = 0.70,
        ctt_ratio: float = 0.05,
    ) -> MaterialityThresholds:
        b = benchmark.lower().strip()
        if b not in self.BENCHMARK_DEFAULTS:
            raise AuditInputError(
                f"Unknown materiality benchmark '{benchmark}'. Use: {', '.join(self.BENCHMARK_DEFAULTS)}."
            )
        pct = benchmark_pct if (benchmark_pct and benchmark_pct > 0) else self.BENCHMARK_DEFAULTS[b]

        revenue = sum(r.cy_closing for r in rows if r.category == "REVENUE")
        cogs = sum(r.cy_closing for r in rows if r.category == "COGS")
        opex = sum(r.cy_closing for r in rows if r.category == "OPEX")
        assets = sum(r.cy_closing for r in rows if r.category == "ASSET")
        pbt = max(revenue - cogs - opex, 0.0)

        val_map = {"pbt": pbt, "revenue": revenue, "total_assets": assets}
        base_val = val_map[b]
        if base_val <= 0:
            # Fallback to revenue or assets if PBT is negative/zero
            b = "revenue" if revenue > 0 else "total_assets"
            base_val = max(revenue, assets, 1.0)
            pct = self.BENCHMARK_DEFAULTS[b]

        om = round(base_val * pct, 2)
        pm = round(om * pm_ratio, 2)
        ctt = round(om * ctt_ratio, 2)
        return MaterialityThresholds(
            benchmark=b,
            benchmark_value=round(base_val, 2),
            benchmark_pct=round(pct * 100.0, 2),
            overall_materiality=om,
            performance_materiality=pm,
            clearly_trivial=ctt,
        )


class PreliminaryAnalyticalEngine:
    """ISA 315 & ISA 520: Horizontal Flux Analysis, Key Ratios, and Automated Audit Scoping."""

    def analyze(
        self,
        rows: Sequence[TrialBalanceRow],
        *,
        benchmark: str = "revenue",
        pct_threshold: float = 15.0,
    ) -> AnalyticalReviewReport:
        integrity = TrialBalanceIntegrityChecker().check(rows)
        materiality = MaterialityCalculator().compute(rows, benchmark=benchmark)
        pm = materiality.performance_materiality

        # 1. Horizontal Flux / Variance Analysis (CY vs PY)
        flux: List[FluxVarianceItem] = []
        cycle_drivers: Dict[str, List[str]] = {}
        cycle_high_risk: Dict[str, bool] = {}

        for r in rows:
            delta = round(r.cy_closing - r.py_closing, 2)
            if abs(r.py_closing) > 1e-6:
                delta_pct: Optional[float] = round((delta / abs(r.py_closing)) * 100.0, 2)
            else:
                delta_pct = None if abs(delta) < 1e-6 else 100.0

            is_material_move = abs(delta) >= pm
            is_pct_move = (delta_pct is not None) and (abs(delta_pct) >= pct_threshold)
            significant = is_material_move and is_pct_move

            if significant:
                severity = "HIGH" if abs(delta) >= materiality.overall_materiality else "MEDIUM"
                reason = (
                    f"Significant variance: {delta:+,.2f} ({delta_pct:+.1f}%) exceeds both "
                    f"Performance Materiality ({pm:,.2f}) and {pct_threshold:.0f}% threshold."
                )
                cycle_drivers.setdefault(r.audit_cycle, []).append(
                    f"{r.account_name} moved {delta:+,.0f} ({delta_pct:+.1f}%)"
                )
                if severity == "HIGH":
                    cycle_high_risk[r.audit_cycle] = True
            else:
                severity = "NORMAL"
                reason = "Within expected materiality / percentage variance thresholds."

            flux.append(
                FluxVarianceItem(
                    account_code=r.account_code,
                    account_name=r.account_name,
                    category=r.category,
                    audit_cycle=r.audit_cycle,
                    py_closing=round(r.py_closing, 2),
                    cy_closing=round(r.cy_closing, 2),
                    delta_amount=delta,
                    delta_pct=delta_pct,
                    significant=significant,
                    severity=severity,
                    reason=reason,
                )
            )

        # 2. Key Financial Ratios (PY vs CY)
        ratios = self._compute_ratios(rows, cycle_drivers, cycle_high_risk)

        # 3. Automated Audit Scoping (RoMM -> In-Scope Cycles & Assertions)
        all_cycles = sorted({r.audit_cycle for r in rows})
        scoping: List[ScopingRecommendation] = []
        for cyc in all_cycles:
            cyc_bal = sum(abs(r.cy_closing) for r in rows if r.audit_cycle == cyc)
            drivers = cycle_drivers.get(cyc, [])
            is_high = cycle_high_risk.get(cyc, False)
            in_scope = bool(drivers) or cyc_bal >= pm
            if is_high:
                risk = "HIGH"
            elif drivers or cyc_bal >= materiality.overall_materiality:
                risk = "MEDIUM"
            else:
                risk = "LOW"
            if not drivers and in_scope:
                drivers = [f"Cycle balance ({cyc_bal:,.0f}) exceeds Performance Materiality ({pm:,.0f})."]
            scoping.append(
                ScopingRecommendation(
                    audit_cycle=cyc,
                    risk_level=risk,
                    in_scope=in_scope,
                    target_assertions=CYCLE_ASSERTIONS.get(cyc, ["Existence", "Completeness", "Accuracy"]),
                    drivers=drivers,
                )
            )

        scoping.sort(key=lambda s: ({"HIGH": 0, "MEDIUM": 1, "LOW": 2}[s.risk_level], s.audit_cycle))

        return AnalyticalReviewReport(
            records_analyzed=len(rows),
            integrity=integrity,
            materiality=materiality,
            flux_analysis=flux,
            significant_variances_count=sum(1 for f in flux if f.significant),
            ratios=ratios,
            scoping=scoping,
        )

    def _compute_ratios(
        self,
        rows: Sequence[TrialBalanceRow],
        cycle_drivers: Dict[str, List[str]],
        cycle_high_risk: Dict[str, bool],
    ) -> List[FinancialRatioComparison]:
        def _sum(pred, attr: str) -> float:
            return sum(getattr(r, attr) for r in rows if pred(r))

        rev_py = _sum(lambda r: r.category == "REVENUE", "py_closing")
        rev_cy = _sum(lambda r: r.category == "REVENUE", "cy_closing")
        cogs_py = _sum(lambda r: r.category == "COGS", "py_closing")
        cogs_cy = _sum(lambda r: r.category == "COGS", "cy_closing")
        ar_py = _sum(lambda r: "receivable" in r.account_name.lower(), "py_closing")
        ar_cy = _sum(lambda r: "receivable" in r.account_name.lower(), "cy_closing")
        inv_py = _sum(lambda r: r.category == "ASSET" and r.audit_cycle == "Inventory", "py_closing")
        inv_cy = _sum(lambda r: r.category == "ASSET" and r.audit_cycle == "Inventory", "cy_closing")
        ap_py = _sum(lambda r: "payable" in r.account_name.lower(), "py_closing")
        ap_cy = _sum(lambda r: "payable" in r.account_name.lower(), "cy_closing")

        out: List[FinancialRatioComparison] = []

        # Gross Margin %
        gm_py = round(((rev_py - cogs_py) / rev_py) * 100.0, 2) if rev_py > 0 else None
        gm_cy = round(((rev_cy - cogs_cy) / rev_cy) * 100.0, 2) if rev_cy > 0 else None
        gm_d = round(gm_cy - gm_py, 2) if (gm_py is not None and gm_cy is not None) else None
        gm_flag = gm_d is not None and abs(gm_d) >= 5.0
        if gm_flag:
            cycle_drivers.setdefault("Revenue & AR", []).append(f"Gross Margin shifted by {gm_d:+.1f} pp")
            cycle_high_risk["Revenue & AR"] = True
        out.append(
            FinancialRatioComparison(
                ratio_name="Gross Margin",
                py_value=gm_py,
                cy_value=gm_cy,
                delta=gm_d,
                unit="%",
                flagged=gm_flag,
                audit_implication=(
                    "Material margin shift — test Revenue Occurrence/Cut-off and COGS Completeness."
                    if gm_flag else "Gross margin stable year-over-year."
                ),
            )
        )

        # DSO (Days Sales Outstanding)
        dso_py = round((ar_py / rev_py) * 365.0, 1) if rev_py > 0 else None
        dso_cy = round((ar_cy / rev_cy) * 365.0, 1) if rev_cy > 0 else None
        dso_d = round(dso_cy - dso_py, 1) if (dso_py is not None and dso_cy is not None) else None
        dso_flag = dso_d is not None and dso_d >= 10.0
        if dso_flag:
            cycle_drivers.setdefault("Revenue & AR", []).append(
                f"DSO jumped +{dso_d:.1f} days ({dso_py}d -> {dso_cy}d): potential premature revenue or uncollectible AR"
            )
            cycle_high_risk["Revenue & AR"] = True
        out.append(
            FinancialRatioComparison(
                ratio_name="Days Sales Outstanding (DSO)",
                py_value=dso_py,
                cy_value=dso_cy,
                delta=dso_d,
                unit="days",
                flagged=dso_flag,
                audit_implication=(
                    "AR growing faster than Revenue — inspect year-end Revenue Cut-off and AR Bad Debt Valuation."
                    if dso_flag else "Receivables collection pace consistent with prior year."
                ),
            )
        )

        # DIO (Days Inventory Outstanding)
        dio_py = round((inv_py / cogs_py) * 365.0, 1) if cogs_py > 0 else None
        dio_cy = round((inv_cy / cogs_cy) * 365.0, 1) if cogs_cy > 0 else None
        dio_d = round(dio_cy - dio_py, 1) if (dio_py is not None and dio_cy is not None) else None
        dio_flag = dio_d is not None and dio_d >= 15.0
        if dio_flag:
            cycle_drivers.setdefault("Inventory", []).append(
                f"DIO increased +{dio_d:.1f} days ({dio_py}d -> {dio_cy}d): potential obsolete stock / NRV risk"
            )
            cycle_high_risk["Inventory"] = True
        out.append(
            FinancialRatioComparison(
                ratio_name="Days Inventory Outstanding (DIO)",
                py_value=dio_py,
                cy_value=dio_cy,
                delta=dio_d,
                unit="days",
                flagged=dio_flag,
                audit_implication=(
                    "Inventory turnover slowed significantly — test Inventory Valuation (NRV / Obsolescence)."
                    if dio_flag else "Inventory turnover within expected range."
                ),
            )
        )

        # DPO (Days Payables Outstanding)
        dpo_py = round((ap_py / cogs_py) * 365.0, 1) if cogs_py > 0 else None
        dpo_cy = round((ap_cy / cogs_cy) * 365.0, 1) if cogs_cy > 0 else None
        dpo_d = round(dpo_cy - dpo_py, 1) if (dpo_py is not None and dpo_cy is not None) else None
        dpo_flag = dpo_d is not None and abs(dpo_d) >= 15.0
        if dpo_flag:
            cycle_drivers.setdefault("Purchases & AP", []).append(f"DPO shifted {dpo_d:+.1f} days")
        out.append(
            FinancialRatioComparison(
                ratio_name="Days Payables Outstanding (DPO)",
                py_value=dpo_py,
                cy_value=dpo_cy,
                delta=dpo_d,
                unit="days",
                flagged=dpo_flag,
                audit_implication=(
                    "Material payables timing shift — test Search for Unrecorded Liabilities (Completeness / Cut-off)."
                    if dpo_flag else "Payables payment cycle consistent with prior year."
                ),
            )
        )

        return out
