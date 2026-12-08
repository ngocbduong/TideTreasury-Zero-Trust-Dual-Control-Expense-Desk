"""Authentication, Quorum Enclave, and Evidence Export Ports (DIP)."""

from __future__ import annotations

from typing import Optional, Protocol, Sequence, Tuple

from app.domain.models import Actor, AuditEntry, Expense, SignatureRecord


class IdentityVerifierPort(Protocol):
    """Resolves a verified Actor from bearer token / request credentials (never trusts client actor)."""

    def verify_actor(self, token: str) -> Actor: ...


class QuorumEnclavePort(Protocol):
    """Cryptographic signing & emergent release token generation (Fail-Closed on outage)."""

    def sign_digest(self, digest_hash: str, actor: Actor) -> SignatureRecord: ...
    def issue_release_token(self, digest_hash: str, signatures: Sequence[SignatureRecord]) -> str: ...


class EvidenceExporterPort(Protocol):
    """Exports Big-4-ready audit evidence packs."""

    content_type: str
    file_extension: str

    def export(
        self,
        expenses: Sequence[Expense],
        entries: Sequence[AuditEntry],
        integrity_valid: bool,
        root_hash: str,
    ) -> Tuple[str, bytes]: ...
