"""Strategy Pattern + Registry: Extensible Audit Data Analytics & Fraud Screening Rules."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import FrozenSet, List, Optional, Protocol, Sequence

from .models import Expense, ExpenseStatus, PolicyConfig, Priority, RiskFlag, UnsupportedCurrencyError
from .text import match_key, name_key, reference_key

# Money that will never leave cannot be part of a split or a duplicate payment
_NEVER_PAID = {ExpenseStatus.REJECTED, ExpenseStatus.BLOCKED}


class FraudRule(Protocol):
    rule_id: str

    def evaluate(
        self,
        candidate: Expense,
        recent_expenses: Sequence[Expense],
        config: PolicyConfig,
    ) -> List[RiskFlag]: ...


class SplitTransactionRule:
    """Detects smurfing / split transactions to the same account within 24h summing >= threshold."""

    rule_id = "FRAUD-SPLIT-TX"

    def evaluate(
        self,
        candidate: Expense,
        recent_expenses: Sequence[Expense],
        config: PolicyConfig,
    ) -> List[RiskFlag]:
        candidate_usd = config.to_usd(candidate.amount, candidate.currency)
        if candidate_usd >= config.high_value_threshold_usd:
            return []
        try:
            cand_dt = datetime.fromisoformat(candidate.created_at)
        except ValueError:
            cand_dt = datetime.now(timezone.utc)
        cutoff = cand_dt - timedelta(hours=config.split_tx_window_hours)

        same_account_sum = candidate_usd
        matched_ids: List[str] = []
        for prev in recent_expenses:
            if prev.id == candidate.id or prev.status in _NEVER_PAID:
                continue
            if match_key(prev.iban_or_account) != match_key(candidate.iban_or_account):
                continue
            try:
                prev_dt = datetime.fromisoformat(prev.created_at)
            except ValueError:
                continue
            if prev_dt >= cutoff:
                try:
                    same_account_sum += config.to_usd(prev.amount, prev.currency)
                except UnsupportedCurrencyError:
                    # Records predating the currency allow-list: assume the worst and escalate
                    same_account_sum += config.high_value_threshold_usd
                matched_ids.append(prev.id)

        if matched_ids and same_account_sum >= config.high_value_threshold_usd:
            return [
                RiskFlag(
                    rule_id=self.rule_id,
                    severity="HIGH",
                    message=(
                        f"Potential split-transaction smurfing: {len(matched_ids)+1} payouts to "
                        f"{candidate.iban_or_account} within {config.split_tx_window_hours}h total "
                        f"${same_account_sum:,.2f} (>= ${config.high_value_threshold_usd:,.0f} threshold)."
                    ),
                    compliance_ref="Audit Data Analytics / Anti-Threshold Bypass",
                )
            ]
        return []


class RequesterCumulativeRule:
    """Detects one requester spreading small requests over several accounts to stay below the threshold.

    Requests at or above the threshold are left out: they already need two signatures, and counting
    them would flag every small request made on the same day.
    """

    rule_id = "FRAUD-REQUESTER-CUMULATIVE"

    def evaluate(
        self,
        candidate: Expense,
        recent_expenses: Sequence[Expense],
        config: PolicyConfig,
    ) -> List[RiskFlag]:
        total = config.to_usd(candidate.amount, candidate.currency)
        if total >= config.high_value_threshold_usd:
            return []
        cutoff = datetime.fromisoformat(candidate.created_at) - timedelta(hours=config.split_tx_window_hours)

        count = 1
        for prev in recent_expenses:
            if prev.id == candidate.id or prev.requester_id != candidate.requester_id or prev.status in _NEVER_PAID:
                continue
            try:
                if datetime.fromisoformat(prev.created_at) < cutoff:
                    continue
                prev_usd = config.to_usd(prev.amount, prev.currency)
            except ValueError:  # unreadable date, or a currency that predates the allow-list
                continue
            if prev_usd < config.high_value_threshold_usd:
                total += prev_usd
                count += 1

        if count == 1 or total < config.requester_window_limit_usd:
            return []
        return [
            RiskFlag(
                rule_id=self.rule_id,
                severity="HIGH",
                message=(
                    f"{candidate.requester_name} raised {count} small requests within "
                    f"{config.split_tx_window_hours}h, total ${total:,.2f} "
                    f"(limit ${config.requester_window_limit_usd:,.0f}). A second signature is required."
                ),
                compliance_ref="Audit Data Analytics / Anti-Threshold Bypass",
            )
        ]


class AccountMonthRule:
    """Detects small payments to one account that stay below the threshold every day but add up over a month.

    Like RequesterCumulativeRule, it leaves out requests that already need two signatures.
    """

    rule_id = "FRAUD-ACCOUNT-MONTH"

    def evaluate(
        self,
        candidate: Expense,
        recent_expenses: Sequence[Expense],
        config: PolicyConfig,
    ) -> List[RiskFlag]:
        total = config.to_usd(candidate.amount, candidate.currency)
        if total >= config.high_value_threshold_usd:
            return []
        account = match_key(candidate.iban_or_account)
        cutoff = datetime.fromisoformat(candidate.created_at) - timedelta(days=config.account_window_days)

        count = 1
        for prev in recent_expenses:
            if prev.id == candidate.id or prev.status in _NEVER_PAID or match_key(prev.iban_or_account) != account:
                continue
            try:
                if datetime.fromisoformat(prev.created_at) < cutoff:
                    continue
                prev_usd = config.to_usd(prev.amount, prev.currency)
            except ValueError:  # unreadable date, or a currency that predates the allow-list
                continue
            if prev_usd < config.high_value_threshold_usd:
                total += prev_usd
                count += 1

        if count == 1 or total < config.account_window_limit_usd:
            return []
        return [
            RiskFlag(
                rule_id=self.rule_id,
                severity="HIGH",
                message=(
                    f"{count} small requests to {candidate.iban_or_account} within {config.account_window_days} days, "
                    f"total ${total:,.2f} (limit ${config.account_window_limit_usd:,.0f}). A second signature is required."
                ),
                compliance_ref="Audit Data Analytics / Anti-Threshold Bypass",
            )
        ]


class DuplicateInvoiceRule:
    """Detects duplicate invoice references across non-rejected disbursements."""

    rule_id = "FRAUD-DUP-INVOICE"

    def evaluate(
        self,
        candidate: Expense,
        recent_expenses: Sequence[Expense],
        config: PolicyConfig,
    ) -> List[RiskFlag]:
        inv = reference_key(candidate.invoice_ref)
        if not inv:
            return []
        dups = [
            e.id for e in recent_expenses
            if e.id != candidate.id and e.status not in _NEVER_PAID and reference_key(e.invoice_ref) == inv
        ]
        if dups:
            return [
                RiskFlag(
                    rule_id=self.rule_id,
                    severity="CRITICAL",
                    message=f"Duplicate invoice reference '{candidate.invoice_ref}' already exists in {dups}.",
                    compliance_ref="SOX 404 / Duplicate Payment Control",
                )
            ]
        return []


def paid_accounts(payee: Optional[str], expenses: Sequence[Expense]) -> FrozenSet[str]:
    """Accounts this payee was really paid on: humans already approved them, so no separate list to protect."""
    name = name_key(payee or "")
    if not name:
        return frozenset()
    return frozenset(
        e.iban_or_account for e in expenses if e.status is ExpenseStatus.DISBURSED and name_key(e.payee) == name
    )


class ChangedAccountRule:
    """A known payee with a new bank account: the usual sign of a faked "we changed banks" letter."""

    rule_id = "FRAUD-ACCOUNT-CHANGED"

    def evaluate(
        self,
        candidate: Expense,
        recent_expenses: Sequence[Expense],
        config: PolicyConfig,
    ) -> List[RiskFlag]:
        known = paid_accounts(candidate.payee, recent_expenses)
        if not known or match_key(candidate.iban_or_account) in {match_key(a) for a in known}:
            return []
        return [
            RiskFlag(
                rule_id=self.rule_id,
                severity="HIGH",
                message=(
                    "Earlier payments to this payee used another account. Call the payee on a known number. "
                    f"Known: {', '.join(sorted(known))}."
                ),
                compliance_ref="Payment fraud / Changed bank details",
            )
        ]


class OffHoursUrgentRule:
    """Flags EMERGENCY_VIP requests submitted outside standard business hours (UTC 07:00-19:00)."""

    rule_id = "FRAUD-OFF-HOURS-URGENT"

    def evaluate(
        self,
        candidate: Expense,
        recent_expenses: Sequence[Expense],
        config: PolicyConfig,
    ) -> List[RiskFlag]:
        if candidate.priority != Priority.EMERGENCY_VIP:
            return []
        try:
            dt = datetime.fromisoformat(candidate.created_at)
        except ValueError:
            dt = datetime.now(timezone.utc)
        if dt.weekday() >= 5 or dt.hour < 7 or dt.hour >= 19:
            return [
                RiskFlag(
                    rule_id=self.rule_id,
                    severity="MEDIUM",
                    message="Urgent VIP disbursement submitted outside normal business hours (social-engineering indicator).",
                    compliance_ref="DORA ICT Risk / Urgency Vulnerability",
                )
            ]
        return []


class FraudScreeningEngine:
    """Open/Closed registry executing all configured FraudRule strategies."""

    def __init__(self, rules: Sequence[FraudRule] | None = None) -> None:
        self._rules: List[FraudRule] = list(
            rules if rules is not None else [
                SplitTransactionRule(),
                RequesterCumulativeRule(),
                DuplicateInvoiceRule(),
                ChangedAccountRule(),
                AccountMonthRule(),
                OffHoursUrgentRule(),
            ]
        )

    def register(self, rule: FraudRule) -> None:
        self._rules.append(rule)

    def screen(
        self,
        candidate: Expense,
        recent_expenses: Sequence[Expense],
        config: PolicyConfig,
    ) -> List[RiskFlag]:
        flags: List[RiskFlag] = []
        for rule in self._rules:
            flags.extend(rule.evaluate(candidate, recent_expenses, config))
        return flags
