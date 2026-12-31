"""Checks the audit log against everything that is kept apart from it."""

from __future__ import annotations

from dataclasses import replace
from typing import Optional

from app.domain.ledger import ChainVerificationResult, verify_log
from app.domain.models import Expense, SignatureRecord
from app.domain.signing import approval_message
from app.ports.repositories import UnitOfWork
from app.ports.services import SignatureVerifierPort


def signed_message(expense: Expense, signature: SignatureRecord) -> bytes:
    return approval_message(
        expense.id, expense.digest_hash, signature.signer_id, signature.signer_role.value, signature.log_seq, signature.log_hash
    )


def check_log(uow: UnitOfWork, verifier: Optional[SignatureVerifierPort] = None) -> ChainVerificationResult:
    """The hash chain, the note outside the database, and what each approver saw when they signed.

    Whoever rewrites the log can also write the note, but cannot sign for the approvers. With a `verifier`, the
    signatures are checked too, so that nobody can adjust what an approver is said to have seen.
    """
    entries = uow.audit_ledger.list_all()
    result = verify_log(entries, uow.audit_ledger.anchor())
    if not result.valid:
        return result
    hashes = {e.seq_id: e.entry_hash for e in entries}
    keys = {k.id: k for k in uow.signing_keys.list_all()} if verifier else {}
    for expense in uow.expenses_read.list_all():
        for signature in expense.signatures:
            if signature.log_seq is None:
                continue  # signed with an older version
            if hashes.get(signature.log_seq) != signature.log_hash:
                reason = (
                    f"Entry {signature.log_seq}, which {signature.signer_name} saw when signing {expense.id}, "
                    "is missing or different."
                )
                return replace(result, valid=False, broken_seq_id=signature.log_seq, reason=reason)
            if verifier is None:
                continue
            key = keys.get(signature.key_id)
            if key is None or not verifier.verify(key.public_key, signed_message(expense, signature), signature.signature_hex):
                reason = f"The signature of {signature.signer_name} on {expense.id} does not verify, so it proves nothing about the log."
                return replace(result, valid=False, broken_seq_id=signature.log_seq, reason=reason)
    return result
