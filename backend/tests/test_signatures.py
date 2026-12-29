"""Signatures are real: the server holds public keys only and refuses everything else."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.adapters.auth_tidecloak import DEFAULT_ACTORS
from app.adapters.http_api import create_app
from app.domain.ledger import compute_expense_digest
from app.domain.models import Expense, Priority
from app.domain.signing import approval_message
from signing import KEYS, auth, enrol, public_key, raw_signature, sign


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "sign.db"


@pytest.fixture()
def tc(db):
    return TestClient(create_app(db))


def _submit(tc, amount=50_000, ref="S-1", who="alice"):
    body = {"payee": "Vendor", "iban_or_account": "ACCT-1", "amount": amount, "invoice_ref": ref}
    return tc.post("/api/expenses", headers=auth(who), json=body).json()["id"]


def _code(resp):
    return resp.status_code, resp.json()["detail"]["code"]


def _edit(db, sql, *args):
    with sqlite3.connect(db) as conn:
        conn.execute(sql, args)


def test_a_stolen_login_without_the_key_cannot_sign_or_replace_the_key(tc):
    exp = _submit(tc)
    attacker = ec.generate_private_key(ec.SECP256R1())
    assert _code(sign(tc, exp, "cfo", key=attacker)) == (403, "SIGNATURE_INVALID")
    assert _code(tc.post(f"/api/expenses/{exp}/sign", headers=auth("cfo"))) == (403, "SIGNATURE_REQUIRED")
    assert _code(enrol(tc, "cfo", key=attacker)) == (403, "KEY_ALREADY_REGISTERED")
    logged = [e["action"] for e in tc.get("/api/audit/ledger", headers=auth("auditor")).json()]
    assert {"BLOCKED_SIGNATURE_INVALID", "BLOCKED_KEY_ALREADY_REGISTERED"} <= set(logged)


def test_a_signature_is_bound_to_one_payment_one_person_and_one_role(tc):
    first, second = _submit(tc, ref="S-1"), _submit(tc, ref="S-2")
    enrol(tc, "cfo")
    digests = {e["id"]: e["digest_hash"] for e in tc.get("/api/expenses", headers=auth("cfo")).json()}
    for message in (
        approval_message(first, digests[first], "approver-cfo", "CFO"),
        approval_message(second, digests[second], "approver-cco", "CFO"),
        approval_message(second, digests[second], "approver-cfo", "CEO"),
    ):
        body = {"signature": raw_signature(KEYS["cfo"], message)}
        assert _code(tc.post(f"/api/expenses/{second}/sign", headers=auth("cfo"), json=body)) == (403, "SIGNATURE_INVALID")


def test_payment_changed_in_the_database_after_signing_is_not_released(tc, db):
    exp = _submit(tc)
    assert sign(tc, exp, "cfo").status_code == 200
    _edit(db, "UPDATE expenses SET iban_or_account = 'ATTACKER' WHERE id = ?", exp)
    assert _code(sign(tc, exp, "cco")) == (403, "RECORD_CHANGED")

    # Fixing the digest as well leaves the CFO's signature on the old one
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        row = dict(conn.execute("SELECT * FROM expenses WHERE id = ?", (exp,)).fetchone())
    fields = {k: row[k] for k in ("id", "payee", "iban_or_account", "amount", "currency", "category", "invoice_ref",
                                  "purpose", "requester_id", "requester_name", "required_quorum")}
    digest = compute_expense_digest(Expense(**fields, priority=Priority(row["priority"]), digest_hash=""))
    _edit(db, "UPDATE expenses SET digest_hash = ? WHERE id = ?", digest, exp)
    assert _code(sign(tc, exp, "cco")) == (403, "RECORD_CHANGED")


@pytest.mark.parametrize("change", [{"signer_role": "CFO"}, {"signature_hex": "00" * 64}, {"key_id": "P256-none"}])
def test_stored_signature_that_was_edited_stops_the_release(tc, db, change):
    exp = _submit(tc)
    assert sign(tc, exp, "cco").status_code == 200
    with sqlite3.connect(db) as conn:
        [stored] = json.loads(conn.execute("SELECT signatures_json FROM expenses WHERE id = ?", (exp,)).fetchone()[0])
    _edit(db, "UPDATE expenses SET signatures_json = ? WHERE id = ?", json.dumps([{**stored, **change}]), exp)
    signer = "auditor" if "signer_role" in change else "cfo"
    assert _code(sign(tc, exp, signer)) == (403, "RECORD_CHANGED")


def test_only_another_committee_member_revokes_a_key_and_it_never_returns(tc):
    exp = _submit(tc)
    assert sign(tc, exp, "cfo").status_code == 200
    key_id = enrol(tc, "cfo").json()["id"]
    for who in ("cfo", "alice", "rogue"):
        assert _code(tc.post(f"/api/signing-keys/{key_id}/revoke", headers=auth(who))) == (403, "KEY_REVOCATION_DENIED")
    assert tc.post(f"/api/signing-keys/{key_id}/revoke", headers=auth("cco")).status_code == 200
    assert _code(enrol(tc, "cfo")) == (403, "KEY_REUSED")
    assert enrol(tc, "cfo", key=ec.generate_private_key(ec.SECP256R1())).status_code == 201
    # What was signed before the revocation still counts
    assert sign(tc, exp, "cco").json()["status"] == "DISBURSED"


def test_enrolment_needs_a_committee_member_a_valid_key_and_proof(tc):
    assert _code(enrol(tc, "alice")) == (403, "NOT_COMMITTEE_MEMBER")
    body = {"public_key": public_key(KEYS["cfo"]), "proof": "00" * 64}
    assert _code(tc.post("/api/signing-keys", headers=auth("cfo"), json=body)) == (403, "SIGNATURE_INVALID")
    other_curve = public_key(ec.generate_private_key(ec.SECP384R1()))
    for bad in (other_curve, "A" * 100, "!" * 100):
        resp = tc.post("/api/signing-keys", headers=auth("cfo"), json={"public_key": bad, "proof": "00" * 64})
        assert resp.status_code == 422
    assert tc.get("/api/signing-keys", headers=auth("cfo")).json() == []
    enrol(tc, "cfo")
    assert _code(enrol(tc, "cco", key=KEYS["cfo"])) == (403, "KEY_REUSED")


def test_browser_and_server_share_the_same_bytes():
    """src/services/signing.test.js checks the browser side of the same file."""
    vectors = json.loads((Path(__file__).parent / "signing_vectors.json").read_text(encoding="utf-8"))
    for v in vectors:
        e = v["expense"]
        expense = Expense(**{**e, "priority": Priority(e["priority"])}, requester_name="", digest_hash="", required_quorum=1)
        assert compute_expense_digest(expense) == v["digest"]
        assert approval_message(e["id"], v["digest"], "approver-cfo", "CFO").decode() == v["message"]


def test_ledger_payloads_hash_to_the_stored_chain(tc):
    import hashlib

    sign(tc, _submit(tc), "cfo")
    assert tc.get("/api/audit/payloads", headers=auth("alice")).status_code == 403
    rows = tc.get("/api/audit/payloads", headers=auth("auditor")).json()
    assert len(rows) == 3
    for row in rows:
        assert row["entry_hash"] == "v2:" + hashlib.sha256(row["payload"].encode()).hexdigest()
