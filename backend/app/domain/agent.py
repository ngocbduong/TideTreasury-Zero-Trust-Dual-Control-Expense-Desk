"""Rules for the AI intake agent: what it may do, and how its reading of an invoice is checked.

Everything here is deterministic. The model proposes values; this module decides whether they
are within the mandate and whether the document supports them.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from .models import PolicyConfig, RiskFlag, UnsupportedCurrencyError
from .policies import PolicyDecision
from .vouching import DeterministicInvoiceParser, parse_amount


# ── Mandate ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class MandateLimits:
    """Limits for every run. Above them the employee uses the manual form."""

    max_invoice_usd: float = 25_000.0
    max_daily_usd: float = 50_000.0
    max_tool_calls: int = 12
    max_model_turns: int = 8
    max_seconds: int = 120
    currencies: FrozenSet[str] = frozenset({"USD", "EUR", "GBP", "CHF"})


@dataclass(frozen=True)
class AgentMandate:
    """What one person allowed the agent to do for one invoice."""

    principal_id: str
    limits: MandateLimits
    expires_at: datetime

    @classmethod
    def issue(cls, principal_id: str, limits: MandateLimits) -> "AgentMandate":
        return cls(principal_id, limits, datetime.now(timezone.utc) + timedelta(seconds=limits.max_seconds))


class AgentMandatePolicy:
    """Refuses instead of escalating: a refused draft costs a few minutes, a wrong one can cost money."""

    @staticmethod
    def evaluate(
        mandate: AgentMandate,
        amount: Optional[float],
        currency: Optional[str],
        drafted_today_usd: float,
        config: PolicyConfig,
        now: datetime,
    ) -> PolicyDecision:
        def deny(code: str, reason: str) -> PolicyDecision:
            return PolicyDecision(allowed=False, code=code, reason=reason, compliance_ref="Agent mandate")

        if now >= mandate.expires_at:
            return deny("MANDATE_EXPIRED", "The time allowed for this run is over.")
        if amount is None or currency is None:
            # Nothing to measure yet. The employee supplies the value and is accountable for it.
            return PolicyDecision(allowed=True, code="OK", reason="Amount left to the employee.")
        code = currency.strip().upper()
        if code not in mandate.limits.currencies:
            return deny("CURRENCY_NOT_ALLOWED", f"The agent may not draft in {code}.")
        try:
            usd = config.to_usd(amount, code)
        except UnsupportedCurrencyError as exc:
            return deny("CURRENCY_NOT_ALLOWED", str(exc))
        if usd > mandate.limits.max_invoice_usd:
            return deny(
                "INVOICE_LIMIT_EXCEEDED",
                f"${usd:,.2f} is above the agent limit of ${mandate.limits.max_invoice_usd:,.0f} per invoice. "
                "Use the manual form.",
            )
        if drafted_today_usd + usd > mandate.limits.max_daily_usd:
            return deny(
                "DAILY_LIMIT_EXCEEDED",
                f"Today's drafts would exceed the agent limit of ${mandate.limits.max_daily_usd:,.0f}. "
                "Use the manual form.",
            )
        return PolicyDecision(allowed=True, code="OK", reason="Within mandate.")


# ── Draft ────────────────────────────────────────────────────────────────────


class DraftStatus(str, Enum):
    OPEN = "OPEN"
    CONFIRMED = "CONFIRMED"
    DISCARDED = "DISCARDED"


class EvidenceStatus(str, Enum):
    VERIFIED = "VERIFIED"  # in the document, and nothing contradicts it
    UNVERIFIED = "UNVERIFIED"  # in the document, but the second reader could not find the field
    CONFLICT = "CONFLICT"  # the second reader found a different value
    NOT_IN_DOCUMENT = "NOT_IN_DOCUMENT"
    AMBIGUOUS = "AMBIGUOUS"  # the document gives more than one possible value
    DATA_MISMATCH = "DATA_MISMATCH"  # the page and the data inside an e-invoice disagree
    ACCOUNT_CHANGED = "ACCOUNT_CHANGED"  # differs from the account this payee was paid on before
    MISSING = "MISSING"


# Fields that move money or identify the debt. Category and purpose are free text and always shown as AI-written.
CHECKED_FIELDS: Tuple[str, ...] = ("payee", "iban_or_account", "amount", "currency", "invoice_ref")


@dataclass(frozen=True)
class FieldEvidence:
    field: str
    status: EvidenceStatus
    note: str
    line: Optional[int] = None  # 1-based line of the extracted text that contains the value
    other_value: Optional[str] = None

    @property
    def needs_review(self) -> bool:
        return self.status is not EvidenceStatus.VERIFIED


@dataclass
class ExpenseDraft:
    id: str
    run_id: str
    owner_id: str
    owner_name: str
    filename: str
    invoice_sha256: str
    invoice_text: str
    model: str
    values: Dict[str, Any]
    evidence: List[FieldEvidence]
    questions: List[str] = field(default_factory=list)
    status: DraftStatus = DraftStatus.OPEN
    expense_id: Optional[str] = None
    source: str = "AI"  # see DraftSource; drafts saved before e-invoices have no such field
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


@dataclass
class AgentRun:
    """Operational trace. Kept apart from the audit ledger because a trace must stay deletable."""

    id: str
    owner_id: str
    model: str
    prompt_version: str
    status: str = "RUNNING"  # RUNNING, DRAFTED, FAILED
    error: Optional[str] = None
    steps: List[Dict[str, Any]] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Optional[float] = 0.0  # None when the price of the model is unknown
    duration_ms: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


# ── Checking the model's reading against the document ────────────────────────

_IBAN_RE = re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){2,7}(?: ?[A-Z0-9]{1,3})?\b")
# Only labels that name the final sum: "Total net" and "Total VAT" may differ from it legitimately
_FINAL_TOTAL_RE = re.compile(
    # OCR often drops the spaces between words, so they are optional
    r"(?:grand\s*total|total\s*due|amount\s*due|invoice\s*total|balance\s*due|balance\s*to\s*pay"
    r"|gesamtbetrag(?!\s*der)|gesamtsumme|rechnungsbetrag|endbetrag|zahlbetrag|zu\s*zahlen"
    r"|total\s*ttc|(?:net|total|montant|solde|reste)\s*[àa]\s*payer|montant\s*(?:ttc|d[ûu])"
    # Letters state the total in a sentence
    r"|please\s*(?:transfer|pay|remit)|[üu]berweisen\s*sie|veuillez\s*(?:virer|r[ée]gler|payer|verser))"
    # Cents are required, so that the digits of an account after "please pay to" are not taken for a sum
    r"[^\d\n]{0,20}(\d{1,3}(?:[.,'\s]\d{3})+[.,]\d{2}|\d+[.,]\d{2})(?![.,]?\d)",  # not a date such as 24.01.2026
    re.IGNORECASE,
)
_IBAN_LENGTHS = {"AT": 20, "BE": 16, "CH": 21, "DE": 22, "DK": 18, "ES": 24, "FI": 18, "FR": 27, "GB": 22, "IE": 22,
                 "IT": 27, "LI": 21, "LU": 20, "MC": 27, "NL": 18, "NO": 15, "PL": 28, "PT": 25, "SE": 24}
_NUMBER_RE = re.compile(r"\d[\d.,'\s]*\d|\d")


def _squash(value: str) -> str:
    return re.sub(r"[\s\-]", "", value).upper()


def _words(value: str) -> str:
    return " ".join(re.findall(r"\w+", value.casefold()))


def _bare(value: str) -> str:
    """Letters and digits only, without accents: OCR loses spaces and umlauts, and may read a sharp s as beta."""
    decomposed = unicodedata.normalize("NFKD", value.replace("\u03b2", "\u00df").casefold())
    return "".join(c for c in decomposed if c.isalnum())


def iban_is_valid(iban: str) -> bool:
    digits = "".join(str(int(c, 36)) for c in iban[4:] + iban[:4])
    return int(digits) % 97 == 1


def find_accounts(text: str) -> List[str]:
    """Distinct IBAN-shaped accounts, in order of appearance."""
    found: List[str] = []
    for match in _IBAN_RE.finditer(text.upper()):
        groups = match.group(0).split(" ")
        candidate = "".join(groups)
        # A printed IBAN can be followed by another capitalised word; the checksum tells where it ends
        for end in range(len(groups), 0, -1):
            shorter = "".join(groups[:end])
            if len(shorter) >= 15 and iban_is_valid(shorter):
                candidate = shorter
                break
        by_length = candidate[:_IBAN_LENGTHS.get(candidate[:2], len(candidate))]
        if len(by_length) >= 15 and iban_is_valid(by_length):
            candidate = by_length
        # Shorter ones are other numbers, such as a French VAT ID
        if len(candidate) >= 15 and candidate not in found:
            found.append(candidate)
    # Accounts glued to the words around them, or wrapped onto the next line. Length and checksum tell where they end.
    lines = [_squash(line) for line in text.splitlines()]
    for glued in lines + [first + second for first, second in zip(lines, lines[1:])]:
        for start in re.finditer(r"(?=([A-Z]{2})\d{2})", glued):
            candidate = glued[start.start():start.start() + _IBAN_LENGTHS.get(start.group(1), 0)]
            if (
                len(candidate) == _IBAN_LENGTHS.get(start.group(1))
                and candidate.isascii()
                and candidate.isalnum()
                and iban_is_valid(candidate)
                and candidate not in found
            ):
                # The part before a line break looks like a shorter account of its own
                found = [known for known in found if not candidate.startswith(known)] + [candidate]
    return found


def find_final_totals(text: str) -> List[float]:
    """Distinct sums printed next to a final-total label."""
    amounts = (parse_amount(m.group(1)) for m in _FINAL_TOTAL_RE.finditer(text))
    return list(dict.fromkeys(a for a in amounts if a is not None))


def _line_of(text: str, field_name: str, value: Any) -> Optional[int]:
    for number, line in enumerate(text.splitlines(), start=1):
        if field_name == "amount":
            # Whole runs cover '1 234,50'; single words cover '2 1,000.00' (quantity, then price)
            printed = [m.group(0) for m in _NUMBER_RE.finditer(line)]
            printed += [word for run in printed for word in run.split()]
            numbers = (parse_amount(p.replace("'", "")) for p in printed)
            hit = any(n is not None and abs(n - value) < 0.005 for n in numbers)
        elif field_name == "payee":
            hit = bool(_words(value)) and (
                f" {_words(value)} " in f" {_words(line)} "
                or _bare(value) in {_bare(part) for part in re.split(r"[:|]|\s{2,}", line)}
            )
        elif field_name == "currency":
            symbol = {"EUR": "€", "USD": "$", "GBP": "£"}.get(value)
            hit = value in line.upper() or (symbol is not None and symbol in line)
        else:
            hit = _squash(value) in _squash(line)
        if hit:
            return number
    if field_name == "payee" and _words(value):  # a long name can continue on the next line
        lines = [_words(line) for line in text.splitlines()]
        for number, (first, second) in enumerate(zip(lines, lines[1:]), start=1):
            if f" {_words(value)} " in f" {first} {second} ":
                return number
    if field_name == "iban_or_account":
        lines = [_squash(line) for line in text.splitlines()]
        for number, (first, second) in enumerate(zip(lines, lines[1:]), start=1):
            if _squash(value) in first + second:
                return number
    return None


def contradicting_lines(values: Dict[str, Any], text: str) -> List[int]:
    """Lines that print another account or another final total than the submitted one."""
    accounts = [a for a in find_accounts(text) if a != _squash(values["iban_or_account"])]
    totals = [t for t in find_final_totals(text) if abs(t - values["amount"]) >= 0.005]
    lines = {_line_of(text, "iban_or_account", a) for a in accounts} | {_line_of(text, "amount", t) for t in totals}
    return sorted(line for line in lines if line)


class DraftReconciler:
    """Compares proposed values with the document, a second non-LLM reader, and past payments."""

    def __init__(self, parser: Optional[DeterministicInvoiceParser] = None) -> None:
        self._parser = parser or DeterministicInvoiceParser()

    def check(self, values: Dict[str, Any], text: str, known_accounts: FrozenSet[str]) -> List[FieldEvidence]:
        parsed = self._parser.parse(text)
        accounts = find_accounts(text)
        totals = find_final_totals(text)
        second_reading = {
            "iban_or_account": accounts[0] if accounts else None,
            "amount": totals[0] if len(totals) == 1 else parsed.total_amount,
            "currency": parsed.currency,
            "invoice_ref": parsed.invoice_number,
        }
        return [
            self._check_field(name, values.get(name), text, second_reading.get(name), accounts, known_accounts)
            for name in CHECKED_FIELDS
        ]

    @staticmethod
    def _check_field(
        name: str,
        value: Any,
        text: str,
        other: Any,
        accounts: List[str],
        known_accounts: FrozenSet[str],
    ) -> FieldEvidence:
        if value is None or value == "":
            # Shown, not filled in: a value that only one reader found has not been checked by anything
            seen = other
            if name == "iban_or_account":
                seen = ", ".join(accounts)
            elif name == "amount":
                seen = ", ".join(f"{t:,.2f}" for t in find_final_totals(text)) or other
            note = "The agent did not find this value." + (" The second reader found:" if seen else "")
            return FieldEvidence(name, EvidenceStatus.MISSING, note, other_value=str(seen) if seen else None)

        line = _line_of(text, name, value)
        if line is None:
            return FieldEvidence(name, EvidenceStatus.NOT_IN_DOCUMENT, "This value does not appear in the invoice.")

        if name == "payee":
            if find_accounts(value):
                return FieldEvidence(name, EvidenceStatus.CONFLICT, "This is an account number, not a company.", line)
            return FieldEvidence(name, EvidenceStatus.VERIFIED, "Found in the invoice.", line)

        if name == "iban_or_account":
            known = {_squash(a) for a in known_accounts}
            if known and _squash(value) not in known:
                return FieldEvidence(
                    name,
                    EvidenceStatus.ACCOUNT_CHANGED,
                    "Earlier payments to this payee used another account. Call the payee on a known number.",
                    line,
                    ", ".join(sorted(known_accounts)),
                )
            if len(accounts) > 1:
                others = [a for a in accounts if a != _squash(value)]
                return FieldEvidence(
                    name, EvidenceStatus.AMBIGUOUS, "The invoice names more than one account.", line, ", ".join(others)
                )

        if name == "amount":
            totals = find_final_totals(text)
            others = [t for t in totals if abs(t - value) >= 0.005]
            if others:
                several = len(totals) > 1
                return FieldEvidence(
                    name,
                    EvidenceStatus.AMBIGUOUS if several else EvidenceStatus.CONFLICT,
                    "The invoice prints more than one total." if several else "The invoice prints a different total.",
                    line,
                    ", ".join(f"{t:,.2f}" for t in others),
                )

        if other is None:
            return FieldEvidence(
                name, EvidenceStatus.UNVERIFIED, "Found in the invoice, but the second reader could not confirm it.", line
            )
        same = abs(other - value) < 0.005 if name == "amount" else _squash(str(other)) == _squash(str(value))
        if not same:
            return FieldEvidence(
                name, EvidenceStatus.CONFLICT, "The second reader found a different value.", line, str(other)
            )
        return FieldEvidence(name, EvidenceStatus.VERIFIED, "Confirmed by the rule-based check.", line)


# A plain CONFLICT is often the weaker second reader being wrong, so it informs without adding a signature
_SEVERITY = {
    EvidenceStatus.ACCOUNT_CHANGED: "HIGH",
    EvidenceStatus.DATA_MISMATCH: "HIGH",
    EvidenceStatus.NOT_IN_DOCUMENT: "HIGH",
    EvidenceStatus.CONFLICT: "MEDIUM",
    EvidenceStatus.AMBIGUOUS: "MEDIUM",
}


def flags_for_approvers(evidence: List[FieldEvidence]) -> Tuple[RiskFlag, ...]:
    """What the employee confirmed although the check still disagrees. HIGH adds a second signature."""
    return tuple(
        RiskFlag(
            rule_id=f"AI-DRAFT-{item.field.upper()}-{item.status.value}",
            severity=_SEVERITY.get(item.status, "LOW"),
            message=(
                f"Invoice check, {item.field.replace('_', ' ')}: {item.note}"
                + (f"{'' if item.note.endswith(':') else ' Other value:'} {item.other_value}." if item.other_value else "")
            ),
            compliance_ref="Human oversight of AI drafts",
        )
        for item in evidence
        if item.needs_review
    )
