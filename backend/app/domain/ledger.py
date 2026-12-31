"""Tamper-evident SHA-256 hash-chained audit ledger domain logic."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from typing import Any, Dict, List, Optional, Sequence

from .models import AuditEntry, Expense, ExpenseStatus
from .signing import SigningKey

GENESIS_HASH = "GENESIS_BLOCK_TIDETREASURY_V2"
# v2 hashes also cover actor_name and verified; unprefixed hashes are entries written before that.
HASH_V2_PREFIX = "v2:"


def compute_expense_digest(expense: Expense) -> str:
    """SHA-256 of everything an approver reads. Signatures cover this value.

    v2 added category, priority, purpose, prepared_by and invoice_sha256. Requests stored
    earlier keep the digest their signers signed; it is never recomputed for them.
    """
    canonical = json.dumps(
        {
            "digest_version": 2,
            "payee": expense.payee,
            "iban_or_account": expense.iban_or_account,
            "amount": expense.amount,
            "currency": expense.currency,
            "invoice_ref": expense.invoice_ref,
            "requester_id": expense.requester_id,
            "category": expense.category,
            "priority": expense.priority.value,
            "purpose": expense.purpose,
            "prepared_by": expense.prepared_by,
            "invoice_sha256": expense.invoice_sha256,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_entry_hash(
    *,
    seq_id: int,
    timestamp: str,
    actor_id: str,
    action: str,
    expense_id: Optional[str],
    details: str,
    prev_hash: str,
    actor_name: str,
    verified: bool,
    metadata: Optional[Dict[str, Any]] = None,
    legacy: bool = False,
) -> str:
    """Compute chained SHA-256 hash binding this entry to `prev_hash`."""
    payload = _payload(
        seq_id=seq_id, timestamp=timestamp, actor_id=actor_id, action=action, expense_id=expense_id, details=details,
        prev_hash=prev_hash, actor_name=actor_name, verified=verified, metadata=metadata, legacy=legacy,
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return digest if legacy else HASH_V2_PREFIX + digest


def entry_payload(entry: AuditEntry) -> str:
    """The text that was hashed for a stored entry."""
    return _payload(
        seq_id=entry.seq_id, timestamp=entry.timestamp, actor_id=entry.actor_id, action=entry.action,
        expense_id=entry.expense_id, details=entry.details, prev_hash=entry.prev_hash, actor_name=entry.actor_name,
        verified=entry.verified, metadata=entry.metadata, legacy=not entry.entry_hash.startswith(HASH_V2_PREFIX),
    )


def _payload(
    *, seq_id: int, timestamp: str, actor_id: str, action: str, expense_id: Optional[str], details: str,
    prev_hash: str, actor_name: str, verified: bool, metadata: Optional[Dict[str, Any]], legacy: bool,
) -> str:
    fields: Dict[str, Any] = {
        "seq_id": seq_id,
        "timestamp": timestamp,
        "actor_id": actor_id,
        "action": action,
        "expense_id": expense_id,
        "details": details,
        "prev_hash": prev_hash,
        "metadata": metadata or {},
    }
    if not legacy:
        fields["actor_name"] = actor_name
        fields["verified"] = verified
    return json.dumps(fields, sort_keys=True, separators=(",", ":"))


def approval_terms(expense: Expense) -> Dict[str, Any]:
    """What decides how a request is approved but is not part of its digest. Logged when it is submitted."""
    flags = [[f.rule_id, f.severity, f.message, f.compliance_ref] for f in expense.risk_flags]
    return {
        "digest_hash": expense.digest_hash,
        "required_quorum": expense.required_quorum,
        "warnings_sha256": hashlib.sha256(json.dumps(flags).encode()).hexdigest(),
    }


_FINAL_STATUS = {
    "REJECT_DISBURSEMENT": ExpenseStatus.REJECTED,
    "QUORUM_REACHED_DISBURSED": ExpenseStatus.DISBURSED,
}
_TERMS_ACTIONS = {"PROPOSE_DISBURSEMENT", "WARNINGS_ADDED"}


def by_expense(entries: Sequence[AuditEntry]) -> Dict[Optional[str], List[AuditEntry]]:
    grouped: Dict[Optional[str], List[AuditEntry]] = {}
    for entry in entries:
        grouped.setdefault(entry.expense_id, []).append(entry)
    return grouped


def difference_from_log(expense: Expense, own_entries: Sequence[AuditEntry]) -> Optional[str]:
    """Why the stored request is not the one in the log, or None. Someone who can edit the row can recompute its
    digest, but the log still says what was submitted and decided. Whether the log itself is whole: `verify_chain`."""
    logged_status = next((_FINAL_STATUS[e.action] for e in own_entries if e.action in _FINAL_STATUS), None)
    is_final = expense.status in {ExpenseStatus.DISBURSED, ExpenseStatus.REJECTED, ExpenseStatus.BLOCKED}
    if logged_status and expense.status is not logged_status:
        return f"The audit log says that {expense.id} was already {'paid' if logged_status is ExpenseStatus.DISBURSED else 'rejected'}."
    if is_final and not logged_status:
        return f"The audit log does not contain a decision on {expense.id}, although its status says so."

    logged = next((e.metadata for e in reversed(own_entries) if e.action in _TERMS_ACTIONS), {})
    if logged_status and "warnings_sha256" not in logged:
        return None  # decided by an older version, which logged less
    current = approval_terms(expense)
    if (
        compute_expense_digest(expense) != expense.digest_hash
        # A stricter quorum than logged is fine: the policy may have changed since
        or current["required_quorum"] < logged.get("required_quorum", float("inf"))
        or any(current[name] != logged.get(name) for name in ("digest_hash", "warnings_sha256"))
    ):
        return f"{expense.id} differs from what was submitted." + ("" if is_final else " Reject it and submit it again.")
    return None


def with_logged_payments(expenses: Sequence[Expense], entries: Sequence[AuditEntry]) -> List[Expense]:
    """For the fraud rules: a payment that only the database calls paid does not make its account a known one."""
    log = by_expense(entries)
    return [
        replace(e, status=ExpenseStatus.PENDING_REVIEW)
        if e.status is ExpenseStatus.DISBURSED and difference_from_log(e, log.get(e.id, ()))
        else e
        for e in expenses
    ]


def key_is_logged(key: SigningKey, entries: Sequence[AuditEntry]) -> bool:
    """Whether its owner registered exactly this key and nobody revoked it since."""
    about = [e for e in entries if e.metadata.get("key_id") == key.id]
    return not any(e.action == "SIGNING_KEY_REVOKED" for e in about) and any(
        e.action == "SIGNING_KEY_REGISTERED" and e.actor_id == key.actor_id and e.metadata.get("public_key") == key.public_key
        for e in about
    )


@dataclass(frozen=True)
class ChainVerificationResult:
    valid: bool
    total_entries: int
    broken_seq_id: Optional[int] = None
    reason: Optional[str] = None
    root_hash: str = GENESIS_HASH


@dataclass(frozen=True)
class LedgerAnchor:
    """The newest log entry as noted outside the database. A shortened chain is still a valid chain, so only
    something that is not deleted with it can show that entries are missing."""

    seq_id: int  # 0: nothing was logged yet, -1: the note itself is missing or unreadable
    entry_hash: str = ""


def verify_log(entries: Sequence[AuditEntry], anchor: LedgerAnchor) -> ChainVerificationResult:
    """The chain, and that it still contains the entry noted outside the database."""
    result = verify_chain(entries)
    if not result.valid or anchor.seq_id == 0:
        return result
    if anchor.seq_id < 0:
        reason = "The anchor file, which notes the newest entry outside the database, is missing or unreadable."
    elif any(e.seq_id == anchor.seq_id and e.entry_hash == anchor.entry_hash for e in entries):
        return result
    else:
        reason = f"Entry {anchor.seq_id}, as noted outside the database, is missing or different. Entries were deleted or replaced."
    return replace(result, valid=False, broken_seq_id=max(anchor.seq_id, 0) or None, reason=reason)


def verify_chain(entries: Sequence[AuditEntry]) -> ChainVerificationResult:
    """Independently verify full cryptographic integrity of the audit ledger (Cryptographic Integrity Check)."""
    if not entries:
        return ChainVerificationResult(valid=True, total_entries=0, root_hash=GENESIS_HASH)

    ordered = sorted(entries, key=lambda e: e.seq_id)
    expected_prev = GENESIS_HASH
    seen_v2 = False
    for idx, entry in enumerate(ordered, start=1):
        if entry.seq_id != idx:
            return ChainVerificationResult(
                valid=False,
                total_entries=len(ordered),
                broken_seq_id=entry.seq_id,
                reason=f"Sequence gap or deletion detected: expected seq_id={idx}, got {entry.seq_id}",
                root_hash=expected_prev,
            )
        if entry.prev_hash != expected_prev:
            return ChainVerificationResult(
                valid=False,
                total_entries=len(ordered),
                broken_seq_id=entry.seq_id,
                reason=f"Broken prev_hash link at seq_id={entry.seq_id}",
                root_hash=expected_prev,
            )
        is_v2 = entry.entry_hash.startswith(HASH_V2_PREFIX)
        if seen_v2 and not is_v2:
            return ChainVerificationResult(
                valid=False,
                total_entries=len(ordered),
                broken_seq_id=entry.seq_id,
                reason=f"Hash format downgrade detected at seq_id={entry.seq_id}",
                root_hash=expected_prev,
            )
        seen_v2 = is_v2
        recomputed = compute_entry_hash(
            seq_id=entry.seq_id,
            timestamp=entry.timestamp,
            actor_id=entry.actor_id,
            action=entry.action,
            expense_id=entry.expense_id,
            details=entry.details,
            prev_hash=entry.prev_hash,
            actor_name=entry.actor_name,
            verified=entry.verified,
            metadata=entry.metadata,
            legacy=not is_v2,
        )
        if entry.entry_hash != recomputed:
            return ChainVerificationResult(
                valid=False,
                total_entries=len(ordered),
                broken_seq_id=entry.seq_id,
                reason=f"Tampered payload detected at seq_id={entry.seq_id} (hash mismatch)",
                root_hash=expected_prev,
            )
        expected_prev = entry.entry_hash

    return ChainVerificationResult(valid=True, total_entries=len(ordered), root_hash=expected_prev)
