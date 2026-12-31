"""Ways around the controls that a security review found. Each one worked before it was closed."""

from __future__ import annotations

import json
import sqlite3

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.main import create_app
from signing import auth, enrol, public_key, revoke, sign

IBAN = "DE89370400440532013000"


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "edge.db"


@pytest.fixture()
def tc(db):
    return TestClient(create_app(db), raise_server_exceptions=False)


def _submit(tc, who="alice", **changes):
    body = {"payee": "ACME GmbH", "iban_or_account": IBAN, "amount": 100, "invoice_ref": "INV-1", **changes}
    return tc.post("/api/expenses", headers=auth(who), json=body)


def _rules(resp):
    return [f["rule_id"] for f in resp.json()["risk_flags"]]


def _edit(db, sql, *args):
    with sqlite3.connect(db) as conn:
        conn.execute(sql, args)


def _code(resp):
    return resp.status_code, resp.json()["detail"]["code"]


# 1. One request must not break the list for everyone


@pytest.mark.parametrize("amount", [1.7e308, 1e16, 0.001, 0.004])
def test_an_amount_that_is_no_payment_is_refused(tc, amount):
    assert _submit(tc, amount=amount, currency="EUR").status_code == 422
    assert tc.get("/api/expenses", headers=auth("cfo")).json() == []


def test_the_threshold_applies_to_the_rounded_amount(tc):
    exp = _submit(tc, amount=4_999.999).json()
    assert (exp["amount"], exp["required_quorum"]) == (5_000.0, 2)


# 2. Spelling a value differently does not hide it


@pytest.mark.parametrize("ref", ["INV- 1", "inv 1", "#INV-1", "INV\u20111", "\u0406NV-1", "\uff29NV-1"])
def test_duplicate_invoice_is_found_in_another_spelling(tc, ref):
    _submit(tc)
    assert "FRAUD-DUP-INVOICE" in _rules(_submit(tc, invoice_ref=ref, iban_or_account="IBAN-2"))


@pytest.mark.parametrize("account", ["DE89 3704 0044 0532 0130 00", "de89-370400440532013000", "DE89.370400440532013000"])
def test_split_payment_is_found_in_another_spelling(tc, account):
    _submit(tc, who="james", amount=4_900)
    second = _submit(tc, amount=4_900, invoice_ref="INV-2", iban_or_account=account)
    assert "FRAUD-SPLIT-TX" in _rules(second)
    assert second.json()["required_quorum"] == 2


# 3. A changed bank account is noticed on the manual form too


def test_manual_request_to_a_new_account_of_a_known_payee_needs_a_second_signature(tc):
    assert sign(tc, _submit(tc, who="james").json()["id"], "cfo").json()["status"] == "DISBURSED"
    changed = _submit(tc, payee="Acme  GMBH.", iban_or_account="GB33BUKB20201555555555", invoice_ref="INV-2")
    assert "FRAUD-ACCOUNT-CHANGED" in _rules(changed)
    assert changed.json()["required_quorum"] == 2
    assert IBAN not in changed.text  # the old account comes from a colleague's payment
    assert IBAN in json.dumps(tc.get("/api/expenses", headers=auth("cfo")).json()[0]["risk_flags"])

    same = _submit(tc, iban_or_account="DE89 3704 0044 0532 0130 00", invoice_ref="INV-3")
    assert "FRAUD-ACCOUNT-CHANGED" not in _rules(same)


# 4. A database administrator cannot weaken a request


def _flagged(tc):
    _submit(tc, invoice_ref="INV-0", iban_or_account="IBAN-0")
    exp = _submit(tc, invoice_ref="INV-0").json()
    assert exp["required_quorum"] == 2
    return exp["id"]


@pytest.mark.parametrize("change", ["required_quorum = 1", "risk_flags_json = '[]'"], ids=["quorum", "warnings"])
def test_a_lowered_quorum_or_removed_warning_stops_the_release(tc, db, change):
    exp = _flagged(tc)
    _edit(db, f"UPDATE expenses SET {change} WHERE id = ?", exp)
    assert _code(sign(tc, exp, "cfo")) == (403, "RECORD_CHANGED")


def test_a_rejected_request_cannot_be_reopened(tc, db):
    exp = _submit(tc).json()["id"]
    tc.post(f"/api/expenses/{exp}/reject", headers=auth("cco"), json={"reason": "fraud"})
    _edit(db, "UPDATE expenses SET status = 'PENDING_REVIEW', rejected_by = NULL, rejection_reason = NULL")
    assert _code(sign(tc, exp, "cfo")) == (403, "RECORD_CHANGED")


def test_a_paid_request_cannot_be_paid_again(tc, db):
    exp = _submit(tc).json()["id"]
    assert sign(tc, exp, "cfo").json()["status"] == "DISBURSED"
    _edit(db, "UPDATE expenses SET status = 'PENDING_REVIEW', signatures_json = '[]', release_token = NULL")
    assert _code(sign(tc, exp, "cfo")) == (403, "RECORD_CHANGED")


def test_account_and_digest_changed_before_the_first_signature_are_noticed(tc, db):
    exp = _submit(tc).json()["id"]
    other = _submit(tc, iban_or_account="ATTACKER", invoice_ref="INV-1").json()
    _edit(db, "UPDATE expenses SET iban_or_account = 'ATTACKER', digest_hash = ? WHERE id = ?", other["digest_hash"], exp)
    assert _code(sign(tc, exp, "cfo")) == (403, "RECORD_CHANGED")


def test_a_request_written_straight_into_the_database_is_not_released(tc, db):
    exp = _submit(tc).json()["id"]
    _edit(db, "UPDATE expenses SET id = 'EXP-FORGED' WHERE id = ?", exp)
    assert _code(sign(tc, "EXP-FORGED", "cfo")) == (403, "RECORD_CHANGED")


def test_a_key_swapped_in_the_database_is_not_trusted(tc, db):
    exp = _submit(tc).json()["id"]
    enrol(tc, "cfo")
    attacker = ec.generate_private_key(ec.SECP256R1())
    _edit(db, "UPDATE signing_keys SET public_key = ?", public_key(attacker))
    assert _code(sign(tc, exp, "cfo", key=attacker)) == (403, "RECORD_CHANGED")


def test_a_log_that_was_edited_stops_every_release(tc, db):
    exp = _submit(tc).json()["id"]
    _edit(db, "DROP TRIGGER trg_audit_ledger_no_update")
    _edit(db, "UPDATE audit_ledger SET details = 'x' WHERE seq_id = 1")
    assert _code(sign(tc, exp, "cfo")) == (403, "RECORD_CHANGED")


# 5. What the approver reads is what is stored


@pytest.mark.parametrize(
    "change",
    [
        {"payee": "Good GmbH\u202e dtL livE"},
        {"payee": "Good GmbH\nRequired quorum: 1/4"},
        {"payee": "Good\u200b GmbH"},
        {"payee": "   "},
        {"payee": "\u3164\u3164"},
        {"invoice_ref": "---"},
        {"iban_or_account": "    "},
        {"iban_or_account": "D\u040589370400440532013000"},
        {"purpose": "ok\u202eko"},
        {"category": "a\nb"},
    ],
)
def test_hidden_or_empty_text_is_refused(tc, change):
    assert _submit(tc, **change).status_code == 422


def test_names_in_other_scripts_and_a_purpose_with_lines_are_accepted(tc):
    resp = _submit(tc, payee="  C\u00f4ng ty \u0110\u1ea1i D\u01b0\u01a1ng ", purpose="line 1\nline 2")
    assert resp.status_code == 201
    assert resp.json()["payee"] == "C\u00f4ng ty \u0110\u1ea1i D\u01b0\u01a1ng"


# 6. Nothing large is read for a stranger


@pytest.mark.parametrize("token", [None, "Bearer wrong"])
def test_a_stranger_is_refused_before_the_body_is_read(tc, token):
    sent = []

    def body():
        for _ in range(50):
            sent.append(1)
            yield b"x" * 1_000_000

    headers = {"content-type": "application/json", **({"Authorization": token} if token else {})}
    # The test client collects a body before sending, so the refusal must not depend on what it says
    assert tc.post("/api/expenses", headers=headers, content=body()).status_code == 401
    assert tc.post("/api/upload/scanner/sap-sod", headers=headers, content=b"x").status_code == 401


def test_a_body_over_the_limit_is_refused(tc):
    big = b"x" * 13_000_000
    assert tc.post("/api/expenses", headers=auth("alice"), content=big).status_code == 413
    # Without a length the bytes are counted while they arrive
    assert tc.post("/api/expenses", headers=auth("alice"), content=iter([big])).status_code == 413


# 7. Another site's name must not reach the app


def test_only_known_host_names_are_answered(tc, tmp_path, monkeypatch):
    assert tc.get("/api/health", headers={"Host": "evil.example"}).status_code == 400
    assert tc.get("/api/health", headers={"Host": "localhost:8000"}).status_code == 200
    monkeypatch.setenv("ALLOWED_HOSTS", "")
    monkeypatch.setenv("APP_ORIGIN", "https://pay.example.com")
    own = TestClient(create_app(tmp_path / "own.db"))
    assert own.get("/api/health", headers={"Host": "pay.example.com"}).status_code == 200


# Smaller ones


def test_broken_input_gets_a_reason_instead_of_a_server_error(tc):
    raw = b'{"payee":"a\\ud800b","iban_or_account":"IBAN-1","amount":5,"invoice_ref":"q"}'
    resp = tc.post("/api/expenses", headers={**auth("alice"), "content-type": "application/json"}, content=raw)
    assert resp.status_code == 422
    form = {"expected_doc_number": "1", "expected_amount": "1"}
    broken = {"file": ("evil.pdf", b"%PDF-1.4 broken")}
    assert tc.post("/api/vouching/verify", headers=auth("auditor"), files=broken, data=form).status_code == 422


def test_health_does_not_check_the_whole_log_on_every_call(tc, monkeypatch):
    service = tc.app.state.container.audit_svc
    calls = []
    check = service.verify_integrity
    monkeypatch.setattr(service, "verify_integrity", lambda: calls.append(1) or check())
    for _ in range(5):
        assert tc.get("/api/health").json()["ledger_valid"] is True
    assert len(calls) == 1


def test_revoking_a_key_removes_its_signatures_from_unpaid_requests(tc):
    paid = _submit(tc, invoice_ref="P-1", iban_or_account="IBAN-P").json()["id"]
    assert sign(tc, paid, "cfo").json()["status"] == "DISBURSED"
    open_ = _submit(tc, amount=50_000, payee="Other Ltd").json()["id"]
    sign(tc, open_, "cfo")
    key = enrol(tc, "cfo").json()["id"]
    assert revoke(tc, key, "cco").status_code == 200

    after = {e["id"]: e for e in tc.get("/api/expenses", headers=auth("cfo")).json()}
    assert after[open_]["signatures"] == [] and len(after[paid]["signatures"]) == 1
    assert sign(tc, open_, "cco").json()["status"] != "DISBURSED"
    assert "SIGNATURE_WITHDRAWN" in [e["action"] for e in tc.get("/api/audit/ledger", headers=auth("auditor")).json()]
