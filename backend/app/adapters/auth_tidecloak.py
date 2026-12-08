"""Auth & Quorum Enclave Adapters with Fail-Closed Circuit Breaker (Resilience + Security)."""

from __future__ import annotations

import hashlib
import hmac
import time
from datetime import datetime, timezone
from typing import Dict, Sequence

from app.domain.models import Actor, Role, SignatureRecord


class EnclaveUnavailableError(RuntimeError):
    """Fail-Closed error raised when TideCloak Enclave is unreachable or circuit is open."""


class AuthenticationError(PermissionError):
    """Raised when a bearer token is missing, invalid, or unknown."""


class CircuitBreaker:
    """Resilience Pattern: opens after `failure_threshold` failures, fail-closed during cooldown."""

    def __init__(self, failure_threshold: int = 3, recovery_seconds: float = 30.0) -> None:
        self._threshold = failure_threshold
        self._recovery = recovery_seconds
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> str:
        if self._opened_at is None:
            return "CLOSED"
        if time.monotonic() - self._opened_at >= self._recovery:
            return "HALF_OPEN"
        return "OPEN"

    def guard(self) -> None:
        if self.state == "OPEN":
            raise EnclaveUnavailableError(
                "Fail-Closed: TideCloak Quorum Enclave circuit breaker is OPEN. Disbursements halted."
            )

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self._threshold:
            self._opened_at = time.monotonic()


# Seeded actors matching TideTreasury's committee & operators
DEFAULT_ACTORS: Dict[str, Actor] = {
    "token-ceo": Actor("approver-ceo", "Evelyn Vance-Cross", Role.CEO, "TIDE-KEY-ED25519-CEO-0001", "Executive"),
    "token-cfo": Actor("approver-cfo", "Marcus Vance", Role.CFO, "TIDE-KEY-ED25519-CFO-9041", "Finance"),
    "token-cco": Actor("approver-cco", "Elena Rostova", Role.CCO, "TIDE-KEY-ED25519-CCO-4412", "Risk & Governance"),
    "token-auditor": Actor("approver-auditor", "David Kim", Role.AUDITOR, "TIDE-KEY-ED25519-AUD-7783", "Internal Audit"),
    "token-alice": Actor("requester-alice", "Alice Chen", Role.OPERATOR, "TIDE-KEY-ED25519-OPS-1102", "Treasury Desk"),
    "token-james": Actor("requester-james", "James Jackson", Role.OPERATOR, "TIDE-KEY-ED25519-INFRA-5531", "Core Systems"),
    "token-rogue": Actor("admin-rogue", "Vulnerable IT SuperAdmin", Role.SYSADMIN, "SYSADMIN-LOCAL-ROOT-0001", "IT Infra"),
}


class LocalIdentityVerifier:
    """Server-side actor resolver (Liskov-substitutable with TideCloak OIDC JWT verifier)."""

    def __init__(self, directory: Dict[str, Actor] | None = None) -> None:
        self._directory = directory or DEFAULT_ACTORS

    def verify_actor(self, token: str) -> Actor:
        clean = (token or "").removeprefix("Bearer ").strip()
        actor = self._directory.get(clean)
        if actor is None:
            raise AuthenticationError("Invalid or missing bearer token.")
        return actor


class LocalQuorumEnclave:
    """HMAC-SHA256 threshold signature simulator protected by a Fail-Closed Circuit Breaker."""

    def __init__(self, secret: str = "tidetreasury-enclave-dev-secret", breaker: CircuitBreaker | None = None) -> None:
        self._secret = secret.encode("utf-8")
        self.breaker = breaker or CircuitBreaker()
        self.simulate_outage = False

    def sign_digest(self, digest_hash: str, actor: Actor) -> SignatureRecord:
        self.breaker.guard()
        if self.simulate_outage:
            self.breaker.record_failure()
            raise EnclaveUnavailableError("Fail-Closed: TideCloak Enclave unreachable during signing.")

        msg = f"{digest_hash}:{actor.id}:{actor.key_id}".encode("utf-8")
        sig_hex = hmac.new(self._secret, msg, hashlib.sha256).hexdigest()
        self.breaker.record_success()
        return SignatureRecord(
            signer_id=actor.id,
            signer_name=actor.name,
            signer_role=actor.role,
            key_id=actor.key_id,
            signature_hex=sig_hex,
            signed_at=datetime.now(timezone.utc).isoformat(),
        )

    def issue_release_token(self, digest_hash: str, signatures: Sequence[SignatureRecord]) -> str:
        self.breaker.guard()
        combined = digest_hash + "|" + "|".join(s.signature_hex for s in signatures)
        return "TIDE-REL-" + hmac.new(self._secret, combined.encode("utf-8"), hashlib.sha256).hexdigest()[:32].upper()
