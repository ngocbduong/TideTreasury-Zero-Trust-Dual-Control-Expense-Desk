"""Control gaps that must be closed before an AI agent may prepare expense requests."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from signing import sign


@pytest.fixture()
def tc(tmp_path):
    return TestClient(create_app(db_path=tmp_path / "readiness.db"))


def _auth(who: str) -> dict:
    return {"Authorization": f"Bearer token-{who}"}


def _submit(tc, who="alice", key=None, **overrides):
    body = {
        "payee": "Vendor", "iban_or_account": "IBAN-1", "amount": 100, "currency": "USD",
        "category": "Operations", "priority": "STANDARD", "invoice_ref": "INV-1", "purpose": "Office supplies",
        **overrides,
    }
    headers = {**_auth(who), **({"Idempotency-Key": key} if key else {})}
    return tc.post("/api/expenses", headers=headers, json=body)


def _reject(tc, expense_id, who="cfo", reason="Wrong supplier"):
    return tc.post(f"/api/expenses/{expense_id}/reject", headers=_auth(who), json={"reason": reason})


# 1. Idempotency-Key is bound to the requester and the content


@pytest.mark.parametrize(
    "second", [{"who": "james"}, {"amount": 9_999}, {"purpose": "Something else"}],
    ids=["other-requester", "other-amount", "other-purpose"],
)
def test_reused_idempotency_key_with_a_different_request_is_a_conflict(tc, second):
    assert _submit(tc, key="K").status_code == 201
    assert _submit(tc, key="K", **second).status_code == 409


# 2. Splitting across accounts


def test_split_across_accounts_by_one_requester_is_flagged_and_escalated(tc):
    last = [_submit(tc, amount=4_900, iban_or_account=f"IBAN-{i}", invoice_ref=f"INV-{i}").json() for i in range(4)][-1]
    assert last["risk_flags"]
    assert last["required_quorum"] >= 2


# 3. The signed digest covers everything the approver reads


@pytest.mark.parametrize(
    "change", [{"purpose": "Yacht"}, {"category": "M&A"}, {"priority": "EMERGENCY_VIP"}],
    ids=["purpose", "category", "priority"],
)
def test_digest_changes_with_each_field_the_approver_reads(tc, change):
    assert _submit(tc).json()["digest_hash"] != _submit(tc, **change).json()["digest_hash"]


# 4. Who sees which requests


def test_an_employee_sees_only_own_requests(tc):
    _submit(tc, iban_or_account="IBAN-OF-ALICE")
    own = _submit(tc, who="james", invoice_ref="INV-2", iban_or_account="IBAN-OF-JAMES").json()["id"]
    listed = tc.get("/api/expenses", headers=_auth("james"))
    assert [e["id"] for e in listed.json()] == [own]
    assert "IBAN-OF-ALICE" not in listed.text


@pytest.mark.parametrize("who", ["ceo", "cfo", "cco", "auditor"])
def test_the_committee_sees_every_request(tc, who):
    ids = {_submit(tc).json()["id"], _submit(tc, who="james", invoice_ref="INV-2").json()["id"]}
    assert {e["id"] for e in tc.get("/api/expenses", headers=_auth(who)).json()} == ids


def _messages(expense):
    return {f["rule_id"]: f["message"] for f in expense["risk_flags"]}


@pytest.mark.parametrize(
    "rule, secret, change",
    [
        ("FRAUD-DUP-INVOICE", "EXP-", {"iban_or_account": "IBAN-2"}),
        ("FRAUD-SPLIT-TX", "$5,007.00", {"invoice_ref": "INV-2", "amount": 7}),
    ],
    ids=["duplicate", "split"],
)
def test_a_warning_gives_a_colleagues_details_to_the_committee_only(tc, rule, secret, change):
    _submit(tc, amount=4_990)
    _submit(tc, amount=10, invoice_ref="INV-3")
    mine = _submit(tc, who="james", **change).json()
    again = tc.get("/api/expenses", headers=_auth("james")).json()[0]
    for view in (mine, again):
        assert _messages(view)[rule]  # still told that something needs a check
        assert secret not in _messages(view)[rule]
    full = next(e for e in tc.get("/api/expenses", headers=_auth("cfo")).json() if e["id"] == mine["id"])
    assert secret in _messages(full)[rule]


def test_an_employee_still_reads_warnings_about_their_own_behaviour(tc):
    for n in range(1, 4):
        last = _submit(tc, amount=4_000, invoice_ref=f"INV-{n}", iban_or_account=f"IBAN-{n}").json()
    assert "Alice Chen raised 3 small requests" in _messages(last)["FRAUD-REQUESTER-CUMULATIVE"]


def test_sysadmin_sees_only_own_requests(tc):
    _submit(tc)
    own = _submit(tc, who="rogue", invoice_ref="INV-2").json()["id"]
    assert [e["id"] for e in tc.get("/api/expenses", headers=_auth("rogue")).json()] == [own]


def test_sysadmin_never_receives_a_release_token(tc):
    own = _submit(tc, who="rogue").json()["id"]
    signed = sign(tc, own, "cfo").json()
    assert signed["release_token"]
    assert signed["release_token"] not in tc.get("/api/expenses", headers=_auth("rogue")).text


# 5. Rejection


def test_rejection_is_final_and_logged_with_its_reason(tc):
    exp_id = _submit(tc).json()["id"]
    resp = _reject(tc, exp_id, reason="Wrong supplier")
    assert resp.status_code == 200
    assert resp.json()["status"] == "REJECTED"
    assert sign(tc, exp_id, "cco").status_code == 403
    ledger = tc.get("/api/audit/ledger", headers=_auth("auditor")).text
    assert "Wrong supplier" in ledger


def test_rejection_requires_a_reason(tc):
    assert _reject(tc, _submit(tc).json()["id"], reason=" ").status_code == 422


@pytest.mark.parametrize("who", ["alice", "rogue"])
def test_only_committee_members_may_reject(tc, who):
    assert _reject(tc, _submit(tc).json()["id"], who=who).status_code == 403


def test_invoice_of_a_rejected_request_can_be_resubmitted(tc):
    assert _reject(tc, _submit(tc).json()["id"]).status_code == 200
    assert "FRAUD-DUP-INVOICE" not in [f["rule_id"] for f in _submit(tc).json()["risk_flags"]]
