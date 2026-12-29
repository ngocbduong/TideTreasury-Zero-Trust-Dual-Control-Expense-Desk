"""Signs like an approver's browser does. Each person keeps one key for the whole test run."""

from __future__ import annotations

import base64

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from app.adapters.auth_tidecloak import DEFAULT_ACTORS
from app.domain.signing import approval_message, enrolment_message

KEYS = {who.removeprefix("token-"): ec.generate_private_key(ec.SECP256R1()) for who in DEFAULT_ACTORS}


def auth(who: str) -> dict:
    return {"Authorization": f"Bearer token-{who}"}


def raw_signature(key, message: bytes) -> str:
    r, s = decode_dss_signature(key.sign(message, ec.ECDSA(hashes.SHA256())))
    return (r.to_bytes(32, "big") + s.to_bytes(32, "big")).hex()


def public_key(key) -> str:
    return base64.b64encode(key.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)).decode()


def enrol(tc, who, key=None):
    key = key or KEYS[who]
    public = public_key(key)
    proof = raw_signature(key, enrolment_message(DEFAULT_ACTORS[f"token-{who}"].id, public))
    return tc.post("/api/signing-keys", headers=auth(who), json={"public_key": public, "proof": proof})


def sign(tc, expense_id, who, key=None, digest=None):
    """Registers the person's own key when needed; `key` signs with another one instead."""
    enrol(tc, who)
    if digest is None:
        expenses = tc.get("/api/expenses", headers=auth("auditor")).json()
        digest = next(e["digest_hash"] for e in expenses if e["id"] == expense_id)
    actor = DEFAULT_ACTORS[f"token-{who}"]
    signature = raw_signature(key or KEYS[who], approval_message(expense_id, digest, actor.id, actor.role.value))
    return tc.post(f"/api/expenses/{expense_id}/sign", headers=auth(who), json={"signature": signature})
