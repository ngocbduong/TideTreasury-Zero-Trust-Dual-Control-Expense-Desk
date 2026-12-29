"""Registers and revokes approvers' public keys. No private key ever reaches the server."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Callable, List, NoReturn

from app.application.services import GovernanceViolationError
from app.domain.models import Actor
from app.domain.signing import SigningKey, enrolment_message, key_id_for
from app.ports.repositories import UnitOfWork
from app.ports.services import InvalidPublicKeyError, SignatureVerifierPort


class SigningKeyNotFoundError(LookupError):
    pass


class SigningKeyService:
    def __init__(self, uow_factory: Callable[[], UnitOfWork], verifier: SignatureVerifierPort) -> None:
        self._uow_factory = uow_factory
        self._verifier = verifier

    def list_keys(self) -> List[SigningKey]:
        with self._uow_factory() as uow:
            return uow.signing_keys.list_all()

    def enrol(self, actor: Actor, public_key: str, proof: str) -> SigningKey:
        try:
            key = SigningKey(key_id_for(public_key), actor.id, actor.name, public_key)
        except ValueError as exc:
            raise InvalidPublicKeyError("The public key cannot be read.") from exc
        with self._uow_factory() as uow:
            if not actor.is_committee:
                self._refuse(uow, actor, "NOT_COMMITTEE_MEMBER", "Only committee members register a signing key.")
            active = uow.signing_keys.active_for(actor.id)
            if active is not None:
                if active.id == key.id:
                    return active
                # Otherwise a stolen login would be enough to replace the key and sign
                self._refuse(
                    uow, actor, "KEY_ALREADY_REGISTERED",
                    f"{actor.name} already has a signing key. Another committee member must revoke it first.",
                )
            if any(k.id == key.id for k in uow.signing_keys.list_all()):
                self._refuse(uow, actor, "KEY_REUSED", "This key was revoked or belongs to someone else. Create a new one.")
            if not self._verifier.verify(public_key, enrolment_message(actor.id, public_key), proof):
                self._refuse(uow, actor, "SIGNATURE_INVALID", "The sender did not prove that they hold the private key.")
            uow.signing_keys.add(key)
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="SIGNING_KEY_REGISTERED",
                expense_id=None,
                details=f"{actor.name} registered signing key {key.id}.",
                metadata={"key_id": key.id, "public_key": public_key},
            )
            uow.commit()
            return key

    def revoke(self, key_id: str, actor: Actor) -> SigningKey:
        """Signatures made before the revocation stay valid."""
        with self._uow_factory() as uow:
            key = next((k for k in uow.signing_keys.list_all() if k.id == key_id and k.revoked_at is None), None)
            if key is None:
                raise SigningKeyNotFoundError(f"No active key {key_id}.")
            if not actor.is_committee or actor.id == key.actor_id:
                self._refuse(uow, actor, "KEY_REVOCATION_DENIED", "Another committee member must revoke this key.")
            revoked = replace(key, revoked_at=datetime.now(timezone.utc).isoformat(), revoked_by=actor.name)
            uow.signing_keys.mark_revoked(revoked)
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="SIGNING_KEY_REVOKED",
                expense_id=None,
                details=f"{actor.name} revoked signing key {key.id} of {key.actor_name}.",
                metadata={"key_id": key.id},
            )
            uow.commit()
            return revoked

    @staticmethod
    def _refuse(uow: UnitOfWork, actor: Actor, code: str, reason: str) -> NoReturn:
        uow.audit_ledger.append(
            actor_id=actor.id, actor_name=actor.name, action=f"BLOCKED_{code}", expense_id=None, details=reason, verified=False
        )
        uow.commit()
        raise GovernanceViolationError(code, reason, "ITGC-UAM")
