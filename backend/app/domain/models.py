"""Pure domain models for TideTreasury v2.0 (zero external framework dependencies)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, FrozenSet, List, Optional, Tuple


class ExpenseStatus(str, Enum):
    PENDING_REVIEW = "PENDING_REVIEW"
    FLAGGED_FOR_COMPLIANCE = "FLAGGED_FOR_COMPLIANCE"
    APPROVED_QUORUM = "APPROVED_QUORUM"
    DISBURSED = "DISBURSED"
    REJECTED = "REJECTED"
    BLOCKED = "BLOCKED"


class Priority(str, Enum):
    STANDARD = "STANDARD"
    EMERGENCY_VIP = "EMERGENCY_VIP"


class Role(str, Enum):
    CEO = "CEO"
    CFO = "CFO"
    CCO = "CCO"
    AUDITOR = "AUDITOR"
    OPERATOR = "OPERATOR"
    SYSADMIN = "SYSADMIN"
    AGENT = "AGENT"  # AI agent: prepares drafts, never submits or signs


# Far above any payment, and far below where a float loses cents or becomes infinite
MIN_AMOUNT = 0.01
MAX_AMOUNT = 1e13

COMMITTEE_ROLES: FrozenSet[Role] = frozenset({Role.CEO, Role.CFO, Role.CCO, Role.AUDITOR})


@dataclass(frozen=True)
class Actor:
    id: str
    name: str
    role: Role
    department: str = ""

    @property
    def is_committee(self) -> bool:
        return self.role in COMMITTEE_ROLES


@dataclass(frozen=True)
class SignatureRecord:
    signer_id: str
    signer_name: str
    signer_role: Role
    key_id: str
    signature_hex: str
    signed_at: str
    algorithm: str = "SIMULATED"  # rows written before real signatures; they never verify
    # The newest log entry that the signer's browser had checked. Part of what was signed
    log_seq: Optional[int] = None
    log_hash: Optional[str] = None


@dataclass(frozen=True)
class RiskFlag:
    rule_id: str
    severity: str  # LOW, MEDIUM, HIGH, CRITICAL
    message: str
    compliance_ref: str  # e.g. "DORA Art. 6", "ITGC-SoD", "SOX 404"


class UnsupportedCurrencyError(ValueError):
    """Raised when an amount cannot be compared with the USD thresholds (fail closed)."""


# Deliberately rounded up so that rate drift escalates approval instead of weakening it.
DEFAULT_USD_RATES: Dict[str, float] = {
    "USD": 1.0,
    "EUR": 1.25,
    "GBP": 1.45,
    "CHF": 1.35,
    "VND": 0.00005,
}


@dataclass(frozen=True)
class PolicyConfig:
    high_value_threshold_usd: float = 5_000.0
    vip_threshold_usd: float = 100_000.0
    usd_rates: Dict[str, float] = field(default_factory=lambda: dict(DEFAULT_USD_RATES))
    standard_quorum: int = 2
    vip_quorum: int = 3
    split_tx_window_hours: int = 24
    # Small requests one person may raise per window, across all accounts, before a second signature is needed
    requester_window_limit_usd: float = 10_000.0
    # Small requests to one account, by anyone, before a second signature is needed
    account_window_days: int = 30
    account_window_limit_usd: float = 10_000.0
    # SoD conflict pairs: an actor holding role A cannot also perform action/role B
    sod_conflict_roles: Tuple[Tuple[Role, Role], ...] = (
        (Role.OPERATOR, Role.AUDITOR),
        (Role.SYSADMIN, Role.CFO),
        (Role.SYSADMIN, Role.CEO),
    )

    def to_usd(self, amount: float, currency: str) -> float:
        code = currency.strip().upper()
        rate = self.usd_rates.get(code)
        if rate is None:
            raise UnsupportedCurrencyError(
                f"Currency '{code}' is not supported. Supported: {', '.join(sorted(self.usd_rates))}."
            )
        return amount * rate


@dataclass
class Expense:
    id: str
    payee: str
    iban_or_account: str
    amount: float
    currency: str
    category: str
    priority: Priority
    invoice_ref: str
    purpose: str
    requester_id: str
    requester_name: str
    digest_hash: str
    required_quorum: int
    status: ExpenseStatus = ExpenseStatus.PENDING_REVIEW
    signatures: List[SignatureRecord] = field(default_factory=list)
    risk_flags: List[RiskFlag] = field(default_factory=list)
    release_token: Optional[str] = None
    idempotency_key: Optional[str] = None
    prepared_by: Optional[str] = None  # model that drafted the request; requester_id is always a person
    invoice_sha256: Optional[str] = None
    rejected_by: Optional[str] = None
    rejection_reason: Optional[str] = None
    version: int = 1
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass(frozen=True)
class AuditEntry:
    seq_id: int
    timestamp: str
    actor_id: str
    actor_name: str
    action: str
    expense_id: Optional[str]
    details: str
    prev_hash: str
    entry_hash: str
    verified: bool = True
    metadata: Dict[str, Any] = field(default_factory=dict)
