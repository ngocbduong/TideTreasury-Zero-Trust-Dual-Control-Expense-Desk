"""Signatures are real: the server holds public keys only and refuses everything else."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.domain.ledger import GENESIS_HASH, compute_entry_hash, compute_expense_digest
from app.domain.models import Expense, Priority
from app.domain.signing import approval_message
from app.main import create_app
from signing import KEYS, auth, enrol, newest_entry, public_key, raw_signature, revoke, sign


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
    seen = newest_entry(tc)
    earlier = {"log_seq": 1, "log_hash": "v2:" + "0" * 64}
    for message in (
        approval_message(first, digests[first], "approver-cfo", "CFO", **seen),
        approval_message(second, digests[second], "approver-cco", "CFO", **seen),
        approval_message(second, digests[second], "approver-cfo", "CEO", **seen),
        approval_message(second, digests[second], "approver-cfo", "CFO", **earlier),
        approval_message(second, digests[second], "approver-cfo", "CFO"),  # as signed by an older version
    ):
        body = {"signature": raw_signature(KEYS["cfo"], message), **seen}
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
    assert revoke(tc, key_id, "cco").status_code == 200
    assert _code(enrol(tc, "cfo")) == (403, "KEY_REUSED")
    assert enrol(tc, "cfo", key=ec.generate_private_key(ec.SECP256R1())).status_code == 201
    # What the revoked key signed no longer counts while the payment is open
    assert sign(tc, exp, "cco").json()["status"] == "PENDING_REVIEW"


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
        seen = approval_message(e["id"], v["digest"], "approver-cfo", "CFO", v["log_seq"], v["log_hash"])
        assert seen.decode() == v["message_v2"]


def test_ledger_payloads_hash_to_the_stored_chain(tc):
    import hashlib

    sign(tc, _submit(tc), "cfo")
    assert tc.get("/api/audit/payloads", headers=auth("alice")).status_code == 403
    rows = tc.get("/api/audit/payloads", headers=auth("auditor")).json()
    assert len(rows) == 3
    for row in rows:
        assert row["entry_hash"] == "v2:" + hashlib.sha256(row["payload"].encode()).hexdigest()


def _rewrite_log(db, keep):
    """A database administrator deletes entries, builds a new valid chain and also adjusts the anchor file."""
    with sqlite3.connect(db) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("DROP TRIGGER trg_audit_ledger_no_delete")
        rows = [dict(r) for r in conn.execute("SELECT * FROM audit_ledger ORDER BY seq_id") if keep(r)]
        conn.execute("DELETE FROM audit_ledger")
        prev = GENESIS_HASH
        for seq, row in enumerate(rows, start=1):
            row.update(seq_id=seq, prev_hash=prev)
            prev = compute_entry_hash(
                metadata=json.loads(row["metadata_json"]), verified=bool(row["verified"]),
                **{k: row[k] for k in ("seq_id", "timestamp", "actor_id", "actor_name", "action", "expense_id", "details", "prev_hash")},
            )
            row["entry_hash"] = prev
            conn.execute(f"INSERT INTO audit_ledger ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))
    db.with_name(db.name + ".anchor").write_bytes(f"\n{len(rows)} {prev}\n".encode())


def test_a_rewritten_log_and_anchor_contradict_what_the_approvers_signed(tc, db):
    paid = _submit(tc, amount=100, ref="P-1")
    assert sign(tc, paid, "cfo").json()["status"] == "DISBURSED"
    later = _submit(tc, ref="P-2")
    assert sign(tc, later, "cfo").status_code == 200
    # The first payment disappears from the log, so that it can be paid again
    _rewrite_log(db, lambda row: row["action"] != "QUORUM_REACHED_DISBURSED")
    _edit(db, "UPDATE expenses SET status = 'PENDING_REVIEW', signatures_json = '[]', release_token = NULL WHERE id = ?", paid)
    assert _code(sign(tc, paid, "cfo")) == (403, "RECORD_CHANGED")
    report = tc.get("/api/audit/verify", headers=auth("auditor")).json()
    assert not report["valid"] and "Marcus Vance saw when signing" in report["reason"]

    # Adjusting what the approver is said to have seen breaks the signature
    seen = newest_entry(tc)
    with sqlite3.connect(db) as conn:
        [stored] = json.loads(conn.execute("SELECT signatures_json FROM expenses WHERE id = ?", (later,)).fetchone()[0])
    _edit(db, "UPDATE expenses SET signatures_json = ? WHERE id = ?", json.dumps([{**stored, **seen}]), later)
    report = tc.get("/api/audit/verify", headers=auth("auditor")).json()
    assert not report["valid"] and "does not verify" in report["reason"]


def test_a_browser_that_saw_another_log_cannot_sign(tc, db):
    exp = _submit(tc)
    seen = newest_entry(tc)
    _submit(tc, ref="S-2")
    assert sign(tc, exp, "cfo", seen=seen).status_code == 200  # others may write in the meantime
    for other in ({**seen, "log_seq": 99}, {**seen, "log_hash": "v2:" + "0" * 64}):
        assert _code(sign(tc, exp, "cco", seen=other)) == (403, "RECORD_CHANGED")


def test_a_browser_can_read_the_log_from_where_it_stopped(tc):
    for i in range(4):
        _submit(tc, ref=f"S-{i}")
    since = [json.loads(p["payload"])["seq_id"] for p in tc.get("/api/audit/payloads?since=3", headers=auth("cfo")).json()]
    assert since == [3, 4]
    assert tc.get("/api/audit/payloads?since=5", headers=auth("cfo")).json() == []
