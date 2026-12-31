"""Registers and revokes approvers' public keys. No private key ever reaches the server."""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Callable, List, NoReturn, Optional

from app.application.refusals import RefusalLog
from app.application.services import GovernanceViolationError
from app.domain.ledger import key_is_logged
from app.domain.models import Actor, ExpenseStatus
from app.domain.signing import SigningKey, enrolment_message, key_id_for, replacement_message, revocation_message
from app.ports.repositories import UnitOfWork
from app.ports.services import InvalidPublicKeyError, SignatureVerifierPort

_WAITING = {ExpenseStatus.PENDING_REVIEW, ExpenseStatus.FLAGGED_FOR_COMPLIANCE}


class SigningKeyNotFoundError(LookupError):
    pass


class SigningKeyService:
    def __init__(self, uow_factory: Callable[[], UnitOfWork], verifier: SignatureVerifierPort, refusals: RefusalLog) -> None:
        self._uow_factory = uow_factory
        self._refusals = refusals
        self._verifier = verifier

    def list_keys(self) -> List[SigningKey]:
        with self._uow_factory() as uow:
            return uow.signing_keys.list_all()

    def enrol(self, actor: Actor, public_key: str, proof: str, replacement: Optional[str] = None) -> SigningKey:
        try:
            key = SigningKey(key_id_for(public_key), actor.id, actor.name, public_key)
        except ValueError as exc:
            raise InvalidPublicKeyError("The public key cannot be read.") from exc
        if key.is_outdated:
            raise InvalidPublicKeyError("P-256 keys are no longer accepted. Reload the page to get the current version.")
        with self._uow_factory() as uow:
            if not actor.is_committee:
                self._refuse(uow, actor, "NOT_COMMITTEE_MEMBER", "Only committee members register a signing key.")
            active = uow.signing_keys.active_for(actor.id)
            if active is not None:
                if active.id == key.id:
                    return active
                # Otherwise a stolen login would be enough to replace the key and sign
                if not self._introduces(uow, active, key, replacement):
                    self._refuse(
                        uow, actor, "KEY_ALREADY_REGISTERED",
                        f"{actor.name} already has a signing key. Another committee member must revoke it first.",
                    )
            if any(k.id == key.id for k in uow.signing_keys.list_all()):
                self._refuse(uow, actor, "KEY_REUSED", "This key was revoked or belongs to someone else. Create a new one.")
            if not self._verifier.verify(public_key, enrolment_message(actor.id, public_key), proof):
                self._refuse(uow, actor, "SIGNATURE_INVALID", "The sender did not prove that they hold the private key.")
            if active is not None:
                self._retire(uow, active, actor, f"{actor.name} replaced signing key {active.id} with {key.id}.", active, replacement)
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

    def _introduces(self, uow: UnitOfWork, old: SigningKey, new: SigningKey, replacement: Optional[str]) -> bool:
        """An outdated key can pass its place on. Needing colleagues for it would block everyone: they are outdated too."""
        return (
            old.is_outdated
            and replacement is not None
            and key_is_logged(old, uow.audit_ledger.list_all())
            and self._verifier.verify(old.public_key, replacement_message(old.id, new.id), replacement)
        )

    def revoke(self, key_id: str, actor: Actor, signature: Optional[str]) -> SigningKey:
        """Its signatures on unpaid requests are removed: whoever took the key may have made them."""
        with self._uow_factory() as uow:
            key = next((k for k in uow.signing_keys.list_all() if k.id == key_id and k.revoked_at is None), None)
            if key is None:
                raise SigningKeyNotFoundError(f"No active key {key_id}.")
            if not actor.is_committee or actor.id == key.actor_id:
                self._refuse(uow, actor, "KEY_REVOCATION_DENIED", "Another committee member must revoke this key.")
            # Replacing a key must be as hard as signing with one, or thieves would replace it
            own = uow.signing_keys.active_for(actor.id)
            if own is None or not signature:
                self._refuse(uow, actor, "SIGNATURE_REQUIRED", f"{actor.name} must sign the revocation with a registered key.")
            if own.is_outdated:
                self._refuse(uow, actor, "KEY_OUTDATED", f"{actor.name} must replace their P-256 key first.")
            if not key_is_logged(own, uow.audit_ledger.list_all()):
                self._refuse(uow, actor, "RECORD_CHANGED", f"The signing key of {actor.name} is not the one in the audit log.")
            if not self._verifier.verify(own.public_key, revocation_message(key.id, actor.id), signature):
                self._refuse(uow, actor, "SIGNATURE_INVALID", f"This revocation was not signed with the key of {actor.name}.")
            details = f"{actor.name} revoked signing key {key.id} of {key.actor_name}."
            revoked = self._retire(uow, key, actor, details, own, signature)
            uow.commit()
            return revoked

    def _retire(
        self, uow: UnitOfWork, key: SigningKey, actor: Actor, details: str, signed_with: SigningKey, signature: Optional[str]
    ) -> SigningKey:
        revoked = replace(key, revoked_at=datetime.now(timezone.utc).isoformat(), revoked_by=actor.name)
        uow.signing_keys.mark_revoked(revoked)
        uow.audit_ledger.append(
            actor_id=actor.id,
            actor_name=actor.name,
            action="SIGNING_KEY_REVOKED",
            expense_id=None,
            details=details,
            metadata={"key_id": key.id, "signed_with": signed_with.id, "signature": signature},
        )
        self._withdraw_signatures(uow, key, actor)
        return revoked

    @staticmethod
    def _withdraw_signatures(uow: UnitOfWork, key: SigningKey, actor: Actor) -> None:
        for expense in uow.expenses_read.list_all():
            kept = [s for s in expense.signatures if s.key_id != key.id]
            if expense.status not in _WAITING or len(kept) == len(expense.signatures):
                continue
            expense.signatures = kept
            expense.version += 1
            uow.expenses_write.save(expense)
            uow.audit_ledger.append(
                actor_id=actor.id,
                actor_name=actor.name,
                action="SIGNATURE_WITHDRAWN",
                expense_id=expense.id,
                details=f"The signature of {key.actor_name} on {expense.id} no longer counts: the key was revoked or replaced.",
                metadata={"revoked_key_id": key.id},
            )

    def _refuse(self, uow: UnitOfWork, actor: Actor, code: str, reason: str) -> NoReturn:
        self._refusals.record(uow, actor, code, reason)
        raise GovernanceViolationError(code, reason, "ITGC-UAM")
