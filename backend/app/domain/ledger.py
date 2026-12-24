"""Tamper-evident SHA-256 hash-chained audit ledger domain logic."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

from .models import AuditEntry

GENESIS_HASH = "GENESIS_BLOCK_TIDETREASURY_V2"
# v2 hashes also cover actor_name and verified; unprefixed hashes are entries written before that.
HASH_V2_PREFIX = "v2:"


def compute_expense_digest(
    *,
    payee: str,
    iban_or_account: str,
    amount: float,
    currency: str,
    invoice_ref: str,
    requester_id: str,
) -> str:
    """Deterministic SHA-256 digest of immutable financial disbursement fields."""
    canonical = json.dumps(
        {
            "payee": payee.strip(),
            "iban_or_account": iban_or_account.strip().upper(),
            "amount": round(float(amount), 2),
            "currency": currency.strip().upper(),
            "invoice_ref": invoice_ref.strip(),
            "requester_id": requester_id.strip(),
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
    payload = json.dumps(fields, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return digest if legacy else HASH_V2_PREFIX + digest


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
