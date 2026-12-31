"""Sign-in with TideCloak: checks the access token and the DPoP proof on every request.

The token is checked with the realm's public key from the adapter file, so TideCloak is not called.
The proof shows that the sender holds the key the token was issued to: a stolen token is useless alone.
"""

from __future__ import annotations

import base64
import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any, Dict

import jwt

from app.adapters.demo_identity import DEFAULT_ACTORS
from app.domain.models import Actor
from app.ports.services import AuthenticationError

PROOF_MAX_AGE_SECONDS = 120
CLOCK_SKEW_SECONDS = 30

_INVALID = (jwt.PyJWTError, KeyError, TypeError, ValueError, AttributeError)
_SIGN_IN_AGAIN = "The sign-in is not valid. Sign in again."

# One realm role per seat, named after the actor id. Roles are in the signed token; names are not proof.
SEATS: Dict[str, Actor] = {actor.id: actor for actor in DEFAULT_ACTORS.values()}


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def jwk_thumbprint(jwk: Dict[str, Any]) -> str:
    """RFC 7638."""
    members = ("crv", "kty", "x", "y") if jwk.get("kty") == "EC" else ("crv", "kty", "x")
    canonical = json.dumps({m: jwk[m] for m in members}, separators=(",", ":"), sort_keys=True)
    return _b64url(hashlib.sha256(canonical.encode()).digest())


class TideCloakIdentityVerifier:
    mode = "tidecloak"

    def __init__(self, adapter_file: str | Path, app_origin: str) -> None:
        config = json.loads(Path(adapter_file).read_text(encoding="utf-8"))
        keys = (config.get("jwk") or {}).get("keys") or []
        if not keys:
            raise ValueError(f"{adapter_file} has no realm key (jwk). Export it again from TideCloak.")
        self._keys = {k["kid"]: jwt.PyJWK.from_dict(k, algorithm="EdDSA") for k in keys}
        self._issuer = f"{config['auth-server-url'].rstrip('/')}/realms/{config['realm']}"
        self._client = config["resource"]
        # Configured, not read from request headers, which the sender controls
        self._origin = app_origin.rstrip("/")
        self._used_proofs: Dict[str, float] = {}
        self._lock = threading.Lock()

    def verify(self, authorization: str, proof: str, method: str, path: str) -> Actor:
        claims = self._claims(authorization)
        try:
            self._check_proof(proof, authorization.partition(" ")[2], claims, method, path)
        except _INVALID as exc:
            raise AuthenticationError(_SIGN_IN_AGAIN) from exc
        return self._actor(claims)

    def check_login(self, authorization: str) -> None:
        self._claims(authorization)  # the proof works only once, so it is left for `verify`

    def _claims(self, authorization: str) -> Dict[str, Any]:
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() != "dpop" or not token:
            raise AuthenticationError("Sign in with TideCloak. A DPoP-bound token is required.")
        try:
            return self._check_token(token)
        except _INVALID as exc:
            raise AuthenticationError(_SIGN_IN_AGAIN) from exc

    def _check_token(self, token: str) -> Dict[str, Any]:
        claims = jwt.decode(
            token,
            self._keys[jwt.get_unverified_header(token)["kid"]].key,
            algorithms=["EdDSA"],
            issuer=self._issuer,
            leeway=CLOCK_SKEW_SECONDS,
            # Keycloak names the client in `azp`; `aud` lists the APIs
            options={"require": ["exp", "iat", "iss", "azp"], "verify_aud": False},
        )
        # ID tokens and refresh tokens carry the same signature
        if claims["azp"] != self._client or claims.get("typ") not in ("Bearer", "DPoP"):
            raise ValueError("not an access token for this app")
        return claims

    def _check_proof(self, proof: str, token: str, claims: Dict[str, Any], method: str, path: str) -> None:
        header = jwt.get_unverified_header(proof)
        jwk = header["jwk"]
        if header.get("typ") != "dpop+jwt" or header["alg"] not in ("ES256", "EdDSA") or "d" in jwk:
            raise ValueError("not a DPoP proof")
        payload = jwt.decode(
            proof,
            jwt.PyJWK.from_dict(jwk, algorithm=header["alg"]).key,
            algorithms=[header["alg"]],
            options={"require": ["iat", "jti"], "verify_aud": False, "verify_iat": False},
        )
        expected = {
            "htm": method,
            "htu": self._origin + path,
            "ath": _b64url(hashlib.sha256(token.encode()).digest()),
        }
        if jwk_thumbprint(jwk) != claims["cnf"]["jkt"] or any(payload.get(k) != v for k, v in expected.items()):
            raise ValueError("proof is for another key, token or request")
        now = time.time()
        if abs(now - payload["iat"]) > PROOF_MAX_AGE_SECONDS:
            raise ValueError("proof is too old")
        self._use_once(str(payload["jti"]), now)

    def _use_once(self, proof_id: str, now: float) -> None:
        # In memory: enough for one process, not for several
        with self._lock:
            self._used_proofs = {k: t for k, t in self._used_proofs.items() if t > now}
            if proof_id in self._used_proofs:
                raise ValueError("proof was used before")
            self._used_proofs[proof_id] = now + 2 * PROOF_MAX_AGE_SECONDS

    @staticmethod
    def _actor(claims: Dict[str, Any]) -> Actor:
        roles = (claims.get("realm_access") or {}).get("roles") or []
        seats = [SEATS[r] for r in roles if r in SEATS]
        if len(seats) != 1:  # two seats would let one person sign twice
            raise AuthenticationError("This TideCloak account must have exactly one TideTreasury role.")
        return seats[0]
