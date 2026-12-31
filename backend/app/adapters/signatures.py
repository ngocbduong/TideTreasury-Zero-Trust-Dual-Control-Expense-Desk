"""Checks the signatures made by approvers' browsers: ECDSA P-384 and ML-DSA-65 (FIPS 204, post-quantum) together.

The server cannot create them.
"""

from __future__ import annotations

import base64
import binascii
import time
from typing import Optional, Tuple

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, mldsa
from cryptography.hazmat.primitives.asymmetric.types import PublicKeyTypes
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_der_public_key

from app.ports.services import InvalidPublicKeyError, SignatureServiceUnavailableError


class CircuitBreaker:
    """Opens after `failure_threshold` failures and refuses calls during the cooldown."""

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
            raise SignatureServiceUnavailableError("Signature checking is paused after repeated failures. Nothing was approved.")

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self._threshold:
            self._opened_at = time.monotonic()


P384_LENGTH = 96  # Web Crypto returns r and s, 48 bytes each
Halves = Tuple[ec.EllipticCurvePublicKey, Optional[mldsa.MLDSA65PublicKey]]


class HybridSignatureVerifier:
    """A signature counts only if both halves are valid, so a break of one algorithm is not enough to forge one.

    Single P-256 keys of older versions are still checked, for payments that were signed with them. The services
    accept no new signature from them.
    """

    def __init__(self, breaker: CircuitBreaker | None = None) -> None:
        self.breaker = breaker or CircuitBreaker()
        self.simulate_outage = False  # for the fail-closed test
        try:
            mldsa.MLDSA65PrivateKey.generate()
        except UnsupportedAlgorithm as exc:
            raise RuntimeError("The installed 'cryptography' package has no ML-DSA. Run: pip install -r requirements.txt") from exc

    def verify(self, public_key: str, message: bytes, signature_hex: str) -> bool:
        self.breaker.guard()
        if self.simulate_outage:
            self.breaker.record_failure()
            raise SignatureServiceUnavailableError("Signatures cannot be checked. Nothing was approved.")
        classical, post_quantum = self._load(public_key)
        self.breaker.record_success()
        try:
            raw = bytes.fromhex(signature_hex)
        except ValueError:
            return False
        if post_quantum is None:
            return self._ecdsa(classical, message, raw)
        return self._ecdsa(classical, message, raw[:P384_LENGTH]) and self._ml_dsa(post_quantum, message, raw[P384_LENGTH:])

    @staticmethod
    def _ecdsa(key: ec.EllipticCurvePublicKey, message: bytes, raw: bytes) -> bool:
        size = key.curve.key_size // 8
        if len(raw) != 2 * size:
            return False
        der = encode_dss_signature(int.from_bytes(raw[:size], "big"), int.from_bytes(raw[size:], "big"))
        digest = hashes.SHA384() if isinstance(key.curve, ec.SECP384R1) else hashes.SHA256()
        try:
            key.verify(der, message, ec.ECDSA(digest))
        except InvalidSignature:
            return False
        return True

    @staticmethod
    def _ml_dsa(key: mldsa.MLDSA65PublicKey, message: bytes, raw: bytes) -> bool:
        try:
            key.verify(raw, message)
        except (InvalidSignature, ValueError):
            return False
        return True

    @classmethod
    def _load(cls, public_key: str) -> Halves:
        parts = [cls._load_one(part) for part in public_key.split(".")]
        match parts:
            case [ec.EllipticCurvePublicKey(curve=ec.SECP256R1()) as old]:
                return old, None
            case [ec.EllipticCurvePublicKey(curve=ec.SECP384R1()) as classical, mldsa.MLDSA65PublicKey() as post_quantum]:
                return classical, post_quantum
        raise InvalidPublicKeyError("Only an ECDSA P-384 key together with an ML-DSA-65 key is accepted.")

    @staticmethod
    def _load_one(text: str) -> PublicKeyTypes:
        try:
            key = load_der_public_key(base64.b64decode(text, validate=True))
        except (ValueError, binascii.Error, UnsupportedAlgorithm) as exc:
            raise InvalidPublicKeyError("The public key cannot be read.") from exc
        # One spelling per key. Otherwise a revoked key could come back under another id
        if base64.b64encode(key.public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)).decode() != text:
            raise InvalidPublicKeyError("The public key is not in its standard form.")
        return key
