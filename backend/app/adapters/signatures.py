"""Checks ECDSA P-256 signatures made by approvers' browsers. The server cannot create them."""

from __future__ import annotations

import base64
import binascii
import time

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.serialization import load_der_public_key

from app.ports.services import InvalidPublicKeyError


class SignatureServiceUnavailableError(RuntimeError):
    """Signatures cannot be checked right now, so nothing is approved."""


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


class EcdsaSignatureVerifier:
    def __init__(self, breaker: CircuitBreaker | None = None) -> None:
        self.breaker = breaker or CircuitBreaker()
        self.simulate_outage = False  # for the fail-closed test

    def verify(self, public_key: str, message: bytes, signature_hex: str) -> bool:
        self.breaker.guard()
        if self.simulate_outage:
            self.breaker.record_failure()
            raise SignatureServiceUnavailableError("Signatures cannot be checked. Nothing was approved.")
        key = self._load(public_key)
        self.breaker.record_success()
        try:
            raw = bytes.fromhex(signature_hex)
        except ValueError:
            return False
        if len(raw) != 64:  # Web Crypto returns r and s, 32 bytes each
            return False
        der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
        try:
            key.verify(der, message, ec.ECDSA(hashes.SHA256()))
        except InvalidSignature:
            return False
        return True

    @staticmethod
    def _load(public_key: str) -> ec.EllipticCurvePublicKey:
        try:
            key = load_der_public_key(base64.b64decode(public_key, validate=True))
        except (ValueError, binascii.Error, UnsupportedAlgorithm) as exc:
            raise InvalidPublicKeyError("The public key cannot be read.") from exc
        if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
            raise InvalidPublicKeyError("Only ECDSA P-256 keys are accepted.")
        return key
