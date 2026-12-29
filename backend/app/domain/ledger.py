"""Tamper-evident SHA-256 hash-chained audit ledger domain logic."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from .models import AuditEntry, Expense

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


@dataclass(frozen=True)
class ChainVerificationResult:
    valid: bool
    total_entries: int
    broken_seq_id: Optional[int] = None
    reason: Optional[str] = None
    root_hash: str = GENESIS_HASH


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
