"""What approvers sign. The browser builds the same bytes in src/services/signing.js."""

from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

# Both signatures must be valid. P-384 is well tested, and ML-DSA-65 is meant to withstand quantum computers
ALGORITHM = "ECDSA-P384-SHA384+ML-DSA-65"


@dataclass(frozen=True)
class SigningKey:
    """Public half of an approver's key. The private half never leaves their browser."""

    id: str
    actor_id: str
    actor_name: str
    public_key: str  # base64 SPKI of the P-384 key, a dot, base64 SPKI of the ML-DSA-65 key
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    revoked_at: Optional[str] = None
    revoked_by: Optional[str] = None

    @property
    def is_outdated(self) -> bool:
        """A single P-256 key of an older version. It may only introduce its owner's new key."""
        return "." not in self.public_key


def key_id_for(public_key: str) -> str:
    parts = [base64.b64decode(part) for part in public_key.split(".")]
    return ("PQ-" if len(parts) > 1 else "P256-") + hashlib.sha256(b"".join(parts)).hexdigest()[:32]


def approval_message(
    expense_id: str,
    digest_hash: str,
    signer_id: str,
    signer_role: str,
    log_seq: Optional[int] = None,
    log_hash: Optional[str] = None,
) -> bytes:
    """Also names the newest log entry the approver's browser has checked, which makes every approver a witness of
    the log. Signatures without it (v1) were made with an older version; new ones are not accepted."""
    payment = f"{expense_id}\n{digest_hash}\n{signer_id}\n{signer_role}"
    if log_seq is None:
        return f"TideTreasury approval v1\n{payment}".encode()
    return f"TideTreasury approval v2\n{payment}\n{log_seq}\n{log_hash}".encode()


def revocation_message(key_id: str, revoker_id: str) -> bytes:
    """Signed by the person who revokes. Without it, two stolen logins could replace each other's keys."""
    return f"TideTreasury key revocation v1\n{key_id}\n{revoker_id}".encode()


def replacement_message(old_key_id: str, new_key_id: str) -> bytes:
    """Signed with an outdated key, to pass its owner's place on to a new one."""
    return f"TideTreasury key replacement v1\n{old_key_id}\n{new_key_id}".encode()


def enrolment_message(actor_id: str, public_key: str) -> bytes:
    """Signed when a key is registered, to prove that the sender holds the private key."""
    return f"TideTreasury key enrolment v1\n{actor_id}\n{public_key}".encode()
