"""TideCloak sign-in, with a made-up realm key: only a fresh proof by the token's own holder is accepted."""

from __future__ import annotations

import base64
import hashlib
import json
import time
import uuid

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient

from app.adapters.tidecloak_identity import jwk_thumbprint
from app.main import create_app

ORIGIN = "http://localhost:5174"
REALM = ed25519.Ed25519PrivateKey.generate()
HOLDER = ec.generate_private_key(ec.SECP256R1())


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _realm_jwk(key=REALM):
    x = _b64(key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
    return {"kid": "realm-1", "kty": "OKP", "crv": "Ed25519", "alg": "EdDSA", "use": "sig", "x": x}


def _holder_jwk(key):
    n = key.public_key().public_numbers()
    return {"kty": "EC", "crv": "P-256", "x": _b64(n.x.to_bytes(32, "big")), "y": _b64(n.y.to_bytes(32, "big"))}


def _token(*roles, signer=REALM, holder=HOLDER, algorithm="EdDSA", **changes):
    now = int(time.time())
    claims = {
        "iss": "http://localhost:8080/realms/tidetreasury", "azp": "tidetreasury-app", "typ": "DPoP",
        "iat": now, "exp": now + 300, "realm_access": {"roles": ["appUser", *roles]},
        "cnf": {"jkt": jwk_thumbprint(_holder_jwk(holder))}, **changes,
    }
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, signer, algorithm=algorithm, headers={"kid": "realm-1"})


def _headers(token, method="GET", path="/api/me", holder=HOLDER, scheme="DPoP", **changes):
    payload = {
        "jti": str(uuid.uuid4()), "htm": method, "htu": ORIGIN + path, "iat": int(time.time()),
        "ath": _b64(hashlib.sha256(token.encode()).digest()), **changes,
    }
    proof = jwt.encode(payload, holder, algorithm="ES256", headers={"typ": "dpop+jwt", "jwk": _holder_jwk(holder)})
    return {"Authorization": f"{scheme} {token}", "DPoP": proof}


@pytest.fixture()
def adapter(tmp_path):
    path = tmp_path / "tidecloak.json"
    config = {"realm": "tidetreasury", "auth-server-url": "http://localhost:8080/", "resource": "tidetreasury-app"}
    path.write_text(json.dumps({**config, "jwk": {"keys": [_realm_jwk()]}}), encoding="utf-8")
    return path


@pytest.fixture()
def tc(tmp_path, adapter, monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "tidecloak")
    monkeypatch.setenv("TIDECLOAK_ADAPTER", str(adapter))
    monkeypatch.setenv("APP_ORIGIN", ORIGIN)
    return TestClient(create_app(tmp_path / "tide.db"))


def _status(tc, headers):
    return tc.get("/api/me", headers=headers).status_code


def test_role_in_the_signed_token_decides_who_you_are(tc):
    me = tc.get("/api/me", headers=_headers(_token("approver-cfo")))
    assert me.json() == {"id": "approver-cfo", "name": "Marcus Vance", "role": "CFO"}
    assert tc.get("/api/health").json()["auth_mode"] == "tidecloak"


def test_query_string_is_not_part_of_the_proof(tc):
    path = "/api/policy/quorum"
    headers = _headers(_token("approver-cfo"), path=path)
    assert tc.get(path, params={"amount": 6000}, headers=headers).status_code == 200


def test_demo_tokens_stop_working(tc):
    assert _status(tc, {"Authorization": "Bearer token-cfo"}) == 401
    assert _status(tc, {"Authorization": "DPoP token-cfo"}) == 401
    assert _status(tc, {}) == 401


def test_stolen_token_is_useless_without_the_holders_key(tc):
    token = _token("approver-cfo")
    thief = ec.generate_private_key(ec.SECP256R1())
    assert _status(tc, {"Authorization": f"Bearer {token}"}) == 401
    assert _status(tc, {"Authorization": f"DPoP {token}"}) == 401
    assert _status(tc, _headers(token, holder=thief)) == 401
    assert _status(tc, _headers(token, scheme="Bearer")) == 401


@pytest.mark.parametrize(
    "change",
    [
        {"htm": "POST"},
        {"htu": ORIGIN + "/api/expenses"},
        {"htu": "http://evil.example/api/me"},
        {"iat": int(time.time()) - 600},
        {"ath": "x"},
    ],
    ids=["method", "path", "origin", "old", "token"],
)
def test_proof_for_something_else_is_refused(tc, change):
    assert _status(tc, _headers(_token("approver-cfo"), **change)) == 401


def test_proof_works_once(tc):
    headers = _headers(_token("approver-cfo"))
    assert [_status(tc, headers), _status(tc, headers)] == [200, 401]


@pytest.mark.parametrize(
    "change",
    [
        {"signer": ed25519.Ed25519PrivateKey.generate()},
        {"signer": "x" * 32, "algorithm": "HS256"},
        {"signer": None, "algorithm": "none"},
        {"iss": "http://localhost:8080/realms/other"},
        {"azp": "another-app"},
        {"typ": "ID"},
        {"exp": int(time.time()) - 120},
        {"exp": None},
        {"cnf": None},
        {"cnf": "text"},
    ],
    ids=["key", "hs256", "none", "issuer", "client", "id-token", "expired", "no-expiry", "unbound", "bad-cnf"],
)
def test_token_that_is_not_ours_is_refused(tc, change):
    assert _status(tc, _headers(_token("approver-cfo", **change))) == 401


@pytest.mark.parametrize("roles", [(), ("approver-cfo", "approver-cco")], ids=["none", "two"])
def test_exactly_one_seat_is_needed(tc, roles):
    resp = tc.get("/api/me", headers=_headers(_token(*roles)))
    assert resp.status_code == 401
    assert "exactly one" in resp.json()["detail"]


@pytest.mark.parametrize("value", [None, "", " "], ids=["unset", "empty", "blank"])
def test_demo_sign_in_has_to_be_asked_for(tmp_path, monkeypatch, value):
    if value is None:
        monkeypatch.delenv("AUTH_MODE")
    else:
        monkeypatch.setenv("AUTH_MODE", value)
    with pytest.raises(ValueError, match="AUTH_MODE=demo"):
        create_app(tmp_path / "x.db")


def test_bad_configuration_stops_the_start(tmp_path, adapter, monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "tidecloack")
    with pytest.raises(ValueError, match="AUTH_MODE"):
        create_app(tmp_path / "x.db")
    monkeypatch.setenv("AUTH_MODE", "tidecloak")
    monkeypatch.setenv("TIDECLOAK_ADAPTER", str(adapter))
    adapter.write_text(json.dumps({"realm": "r", "auth-server-url": "u", "resource": "c"}), encoding="utf-8")
    with pytest.raises(ValueError, match="no realm key"):
        create_app(tmp_path / "x.db")
