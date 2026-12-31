"""Signs like an approver's browser does. Each person keeps one key for the whole test run."""

from __future__ import annotations

import base64
import json

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, mldsa
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from app.adapters.demo_identity import DEFAULT_ACTORS
from app.domain.signing import approval_message, enrolment_message, revocation_message


class BrowserKey:
    """The two private keys that a browser creates together."""

    def __init__(self) -> None:
        self.classical = ec.generate_private_key(ec.SECP384R1())
        self.post_quantum = mldsa.MLDSA65PrivateKey.generate()

    def sign(self, message: bytes) -> str:
        return ecdsa_signature(self.classical, message) + self.post_quantum.sign(message).hex()


KEYS = {who.removeprefix("token-"): BrowserKey() for who in DEFAULT_ACTORS}


def auth(who: str) -> dict:
    return {"Authorization": f"Bearer token-{who}"}


def ecdsa_signature(key, message: bytes) -> str:
    size, digest = (48, hashes.SHA384()) if key.curve.name == "secp384r1" else (32, hashes.SHA256())
    r, s = decode_dss_signature(key.sign(message, ec.ECDSA(digest)))
    return (r.to_bytes(size, "big") + s.to_bytes(size, "big")).hex()


def public_key(key) -> str:
    if isinstance(key, BrowserKey):
        return f"{public_key(key.classical)}.{public_key(key.post_quantum)}"
    return base64.b64encode(key.public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)).decode()


def enrol(tc, who, key=None, **extra):
    key = key or KEYS[who]
    public = public_key(key)
    proof = key.sign(enrolment_message(DEFAULT_ACTORS[f"token-{who}"].id, public))
    return tc.post("/api/signing-keys", headers=auth(who), json={"public_key": public, "proof": proof, **extra})


def newest_entry(tc):
    """What an approver's browser has checked: {"log_seq", "log_hash"} of the newest log entry."""
    payloads = tc.get("/api/audit/payloads", headers=auth("auditor")).json()
    return {"log_seq": json.loads(payloads[-1]["payload"])["seq_id"], "log_hash": payloads[-1]["entry_hash"]}


def sign(tc, expense_id, who, key=None, digest=None, seen=None):
    """Registers the person's own key when needed; `key` signs with another one instead."""
    enrol(tc, who)
    if digest is None:
        expenses = tc.get("/api/expenses", headers=auth("auditor")).json()
        digest = next(e["digest_hash"] for e in expenses if e["id"] == expense_id)
    actor = DEFAULT_ACTORS[f"token-{who}"]
    seen = seen or newest_entry(tc)
    signature = (key or KEYS[who]).sign(approval_message(expense_id, digest, actor.id, actor.role.value, **seen))
    return tc.post(f"/api/expenses/{expense_id}/sign", headers=auth(who), json={"signature": signature, **seen})


def revoke(tc, key_id, who, key=None):
    """Registers the person's own key when needed; `key` signs with another one instead."""
    enrol(tc, who)
    signature = (key or KEYS[who]).sign(revocation_message(key_id, DEFAULT_ACTORS[f"token-{who}"].id))
    return tc.post(f"/api/signing-keys/{key_id}/revoke", headers=auth(who), json={"signature": signature})
