"""Demo sign-in: fixed development tokens. See tidecloak_identity.py for real sign-in."""

from __future__ import annotations

from typing import Dict

from app.domain.models import Actor, Role
from app.ports.services import AuthenticationError

# Seeded actors matching TideTreasury's committee & operators
DEFAULT_ACTORS: Dict[str, Actor] = {
    "token-ceo": Actor("approver-ceo", "Evelyn Vance-Cross", Role.CEO, "Executive"),
    "token-cfo": Actor("approver-cfo", "Marcus Vance", Role.CFO, "Finance"),
    "token-cco": Actor("approver-cco", "Elena Rostova", Role.CCO, "Risk & Governance"),
    "token-auditor": Actor("approver-auditor", "David Kim", Role.AUDITOR, "Internal Audit"),
    "token-alice": Actor("requester-alice", "Alice Chen", Role.OPERATOR, "Treasury Desk"),
    "token-james": Actor("requester-james", "James Jackson", Role.OPERATOR, "Core Systems"),
    "token-rogue": Actor("admin-rogue", "Vulnerable IT SuperAdmin", Role.SYSADMIN, "IT Infra"),
}


class LocalIdentityVerifier:
    """Resolves the actor on the server; the client never says who it is."""

    mode = "demo"

    def __init__(self, directory: Dict[str, Actor] | None = None) -> None:
        self._directory = directory or DEFAULT_ACTORS

    def check_login(self, authorization: str) -> None:
        self._actor(authorization)

    def verify(self, authorization: str, proof: str, method: str, path: str) -> Actor:
        return self._actor(authorization)

    def _actor(self, authorization: str) -> Actor:
        clean = authorization.removeprefix("Bearer ").strip()
        actor = self._directory.get(clean)
        if actor is None:
            raise AuthenticationError("Invalid or missing bearer token.")
        return actor
