"""The second round of the review: ten more ways around the controls, each one proven before it was closed."""

from __future__ import annotations

import csv
import io
import sqlite3

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient

from app.adapters.http import examples
from app.domain.signing import revocation_message
from app.main import create_app
from signing import KEYS, auth, enrol, raw_signature, revoke, sign

IBAN = "DE89370400440532013000"
EVIL = "GB33BUKB20201555555555"


@pytest.fixture()
def db(tmp_path):
    return tmp_path / "edge.db"


@pytest.fixture()
def tc(db):
    return TestClient(create_app(db), raise_server_exceptions=False)


def _submit(tc, who="alice", **changes):
    body = {"payee": "ACME GmbH", "iban_or_account": IBAN, "amount": 100, "invoice_ref": "INV-1", **changes}
    return tc.post("/api/expenses", headers=auth(who), json=body)


def _pay(tc, **changes):
    paid = sign(tc, _submit(tc, **changes).json()["id"], "cfo")
    assert paid.json()["status"] == "DISBURSED"
    return paid.json()


def _rules(resp):
    return [f["rule_id"] for f in resp.json()["risk_flags"]]


def _edit(db, *statements):
    with sqlite3.connect(db) as conn:
        for statement in statements:
            conn.execute(statement)


def _code(resp):
    return resp.status_code, resp.json()["detail"]["code"]


def _actions(tc):
    return [e["action"] for e in tc.get("/api/audit/ledger", headers=auth("auditor")).json()]


# 1. Replacing a key needs a key, not only a login


def test_two_stolen_logins_cannot_replace_each_others_keys(tc):
    exp = _submit(tc, amount=50_000).json()["id"]
    cfo, cco = (enrol(tc, who).json()["id"] for who in ("cfo", "cco"))
    thief = ec.generate_private_key(ec.SECP256R1())
    assert _code(tc.post(f"/api/signing-keys/{cfo}/revoke", headers=auth("cco"))) == (403, "SIGNATURE_REQUIRED")
    assert _code(revoke(tc, cfo, "cco", key=thief)) == (403, "SIGNATURE_INVALID")
    assert _code(revoke(tc, cco, "cfo", key=thief)) == (403, "SIGNATURE_INVALID")
    assert _code(enrol(tc, "cfo", key=thief)) == (403, "KEY_ALREADY_REGISTERED")
    assert _code(sign(tc, exp, "cfo", key=thief)) == (403, "SIGNATURE_INVALID")
    assert revoke(tc, cfo, "cco").status_code == 200


def test_a_revocation_signature_is_good_for_one_key_only(tc):
    cfo, _ = (enrol(tc, who).json()["id"] for who in ("cfo", "cco"))
    other = raw_signature(KEYS["cco"], revocation_message("P256-other", "approver-cco"))
    resp = tc.post(f"/api/signing-keys/{cfo}/revoke", headers=auth("cco"), json={"signature": other})
    assert _code(resp) == (403, "SIGNATURE_INVALID")


# 2. A shortened log is noticed


def test_deleting_the_newest_log_entries_does_not_allow_a_second_payment(tc, db):
    exp = _pay(tc)["id"]
    _edit(
        db,
        "DROP TRIGGER trg_audit_ledger_no_delete",
        "DELETE FROM audit_ledger WHERE action = 'QUORUM_REACHED_DISBURSED'",
        "UPDATE expenses SET status = 'PENDING_REVIEW', signatures_json = '[]', release_token = NULL",
    )
    assert _code(sign(tc, exp, "cfo")) == (403, "RECORD_CHANGED")
    # Later entries fill the gap again, but the entry recorded outside the database stays different
    for i in range(3):
        _submit(tc, invoice_ref=f"NEXT-{i}")
    report = tc.get("/api/audit/verify", headers=auth("auditor")).json()
    assert not report["valid"] and "outside the database" in report["reason"]


def test_an_emptied_log_and_a_removed_anchor_are_noticed(tc, db):
    exp = _submit(tc).json()["id"]
    anchor = db.with_name("edge.db.anchor")
    saved = anchor.read_bytes()
    anchor.unlink()
    assert _code(sign(tc, exp, "cfo")) == (403, "RECORD_CHANGED")
    anchor.write_bytes(saved)
    _edit(db, "DROP TRIGGER trg_audit_ledger_no_delete", "DELETE FROM audit_ledger")
    assert not tc.get("/api/audit/verify", headers=auth("auditor")).json()["valid"]


def test_the_anchor_survives_a_restart_and_a_half_written_line(tc, db):
    exp = _submit(tc).json()["id"]
    with open(db.with_name("edge.db.anchor"), "ab") as file:
        file.write(b"99 v2:ab")  # the computer stopped while writing
    again = TestClient(create_app(db))
    assert sign(again, exp, "cfo").json()["status"] == "DISBURSED"
    assert again.get("/api/audit/verify", headers=auth("auditor")).json()["valid"]


def test_an_older_database_gets_an_anchor_and_says_so_in_the_log(tc, db):
    _submit(tc)
    db.with_name("edge.db.anchor").unlink()
    again = TestClient(create_app(db))
    assert _actions(again)[-1] == "LEDGER_ANCHOR_CREATED"
    assert again.get("/api/audit/verify", headers=auth("auditor")).json()["valid"]


# 3. One number must not break the audit trail


@pytest.mark.parametrize("value", ["inf", "nan", "-inf", "1e308"])
def test_a_number_without_end_is_refused_and_the_audit_trail_stays_readable(tc, value):
    calls = [
        ("audit/cycles/analyze", examples.SAMPLE_CYCLE_CSV, "performance_materiality"),
        ("audit/cycles/analyze", examples.SAMPLE_CYCLE_CSV, "clearly_trivial"),
        ("scanner/journal-entries", examples.SAMPLE_JET_CSV, "performance_materiality"),
        ("scanner/journal-entries", examples.SAMPLE_JET_CSV, "clearly_trivial"),
        ("planning/analytical-review", examples.SAMPLE_TB_CSV, "pct_threshold"),
    ]
    for path, text, name in calls:
        files = {"file": ("a.csv", text.encode())}
        assert tc.post(f"/api/upload/{path}", headers=auth("auditor"), files=files, data={name: value}).status_code == 422
    assert tc.get("/api/audit/ledger", headers=auth("auditor")).json() == []


def test_huge_amounts_in_a_file_are_refused(tc):
    head, first, *rest = examples.SAMPLE_JET_CSV.strip().splitlines()
    column = head.split(",").index("amount")
    cells = first.split(",")
    cells[column] = "1e308"
    text = "\n".join([head, ",".join(cells), *rest])
    resp = tc.post("/api/scanner/journal-entries", headers=auth("auditor"), json={"csv_content": text})
    assert resp.status_code == 400


def test_the_log_refuses_such_a_number_and_still_shows_an_old_one(tc, monkeypatch):
    from app.adapters import sqlite_uow

    container = tc.app.state.container
    entry = {"actor_id": "a", "actor_name": "A", "action": "X", "expense_id": None, "details": "d"}
    with container.uow_factory() as uow, pytest.raises(ValueError):
        uow.audit_ledger.append(**entry, metadata={"limit": float("inf")})
    monkeypatch.setattr(sqlite_uow, "ALLOW_NON_FINITE", True)  # as before this version
    with container.uow_factory() as uow:
        uow.audit_ledger.append(**entry, metadata={"limit": float("inf")})
        uow.commit()
    ledger = tc.get("/api/audit/ledger", headers=auth("auditor"))
    assert ledger.status_code == 200 and ledger.json()[0]["metadata"] == {"limit": "inf"}
    assert tc.get("/api/audit/verify", headers=auth("auditor")).json()["valid"]


# 4. What happened since the request was submitted counts


def test_an_old_request_is_checked_against_payments_made_since(tc):
    fake = _submit(tc, iban_or_account=EVIL, invoice_ref="X-9").json()["id"]
    _pay(tc, who="james")
    assert _code(sign(tc, fake, "cfo")) == (403, "NEW_WARNINGS")
    shown = next(e for e in tc.get("/api/expenses", headers=auth("cfo")).json() if e["id"] == fake)
    assert shown["required_quorum"] == 2 and shown["status"] == "FLAGGED_FOR_COMPLIANCE" and not shown["log_problem"]
    assert "FRAUD-ACCOUNT-CHANGED" in [f["rule_id"] for f in shown["risk_flags"]]
    # Now they have been told, so they may sign, but one signature is no longer enough
    assert sign(tc, fake, "cfo").json()["status"] == "FLAGGED_FOR_COMPLIANCE"
    assert sign(tc, fake, "cco").json()["status"] == "DISBURSED"


# 5. and 6. A status written into the database is not believed


def test_a_payment_marked_as_paid_in_the_database_is_not_shown_as_paid(tc, db):
    exp = _submit(tc, amount=50_000).json()["id"]
    _edit(db, "UPDATE expenses SET status = 'DISBURSED', release_token = 'REL-FAKE'")
    for who in ("cfo", "alice"):
        shown = tc.get("/api/expenses", headers=auth(who)).json()[0]
        assert shown["log_problem"] and shown["release_token"] is None and not shown["approval"]["can_sign"]
    pack = tc.get("/api/audit/export?fmt=json", headers=auth("auditor")).json()
    assert pack["integrity"]["requests_not_matching_log"] == [exp]


def test_honest_requests_match_the_log_in_every_status(tc):
    _pay(tc)
    rejected = _submit(tc, invoice_ref="R-1").json()["id"]
    tc.post(f"/api/expenses/{rejected}/reject", headers=auth("cco"), json={"reason": "not ours"})
    signed = _submit(tc, invoice_ref="S-1", amount=50_000).json()["id"]
    sign(tc, signed, "cfo")
    shown = tc.get("/api/expenses", headers=auth("cfo")).json()
    assert len(shown) == 3 and [e["log_problem"] for e in shown] == [None] * 3


@pytest.mark.parametrize("planted", [False, True], ids=["edited", "planted"])
def test_a_paid_row_that_is_not_in_the_log_does_not_make_an_account_known(tc, db, planted):
    _pay(tc)
    if planted:
        with sqlite3.connect(db) as conn:
            conn.row_factory = sqlite3.Row
            row = dict(conn.execute("SELECT * FROM expenses").fetchone())
            row.update(id="EXP-PLANTED", iban_or_account=EVIL, invoice_ref="P-1", idempotency_key=None)
            conn.execute(f"INSERT INTO expenses ({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values()))
        assert "FRAUD-ACCOUNT-CHANGED" in _rules(_submit(tc, iban_or_account=EVIL, invoice_ref="Q-1"))
    else:
        _edit(db, f"UPDATE expenses SET iban_or_account = '{EVIL}'")
        assert next(e for e in tc.get("/api/expenses", headers=auth("cfo")).json())["log_problem"]


# 7. Names and numbers that look alike


@pytest.mark.parametrize(
    "payee",
    ["PaypaI Holding Ltd", "PayPa1 Holding Ltd", "PayPal H0lding Limited", "P\u00e0yPal Holding", "PayPal Holding L.t.d. GmbH"],
)
def test_a_lookalike_payee_with_a_new_account_is_flagged(tc, payee):
    _pay(tc, payee="PayPal Holding Ltd")
    assert "FRAUD-ACCOUNT-CHANGED" in _rules(_submit(tc, payee=payee, iban_or_account=EVIL, invoice_ref="N-1"))


def test_a_different_payee_is_not_flagged(tc):
    _pay(tc, payee="PayPal Holding Ltd")
    for i, payee in enumerate(["Stripe Ltd", "Ltd", "PayPal Services Ltd"]):
        resp = _submit(tc, payee=payee, iban_or_account=f"ACCT-{i}000", invoice_ref=f"N-{i}")
        assert "FRAUD-ACCOUNT-CHANGED" not in _rules(resp)


def test_an_account_that_only_looks_like_the_known_one_is_still_new(tc):
    _pay(tc, iban_or_account="ACCT-1000")
    assert "FRAUD-ACCOUNT-CHANGED" in _rules(_submit(tc, iban_or_account="ACCT-IOOO", invoice_ref="N-1"))


@pytest.mark.parametrize(
    ("first", "second"),
    [("INV-001", "INV-1"), ("INV-001", "lNV-001"), ("INV-001", "INV-OO1"), ("2026-001", "2026-1"), ("PO-100", "PO100")],
)
def test_a_lookalike_invoice_number_is_a_duplicate(tc, first, second):
    _submit(tc, invoice_ref=first)
    assert "FRAUD-DUP-INVOICE" in _rules(_submit(tc, invoice_ref=second, iban_or_account="ACCT-2000"))


@pytest.mark.parametrize(("first", "second"), [("INV-1", "INV-10"), ("INV-100", "INV-1000"), ("2026-1", "2026-2")])
def test_different_invoice_numbers_stay_different(tc, first, second):
    _submit(tc, invoice_ref=first)
    assert "FRAUD-DUP-INVOICE" not in _rules(_submit(tc, invoice_ref=second, iban_or_account="ACCT-2000"))


# 8. One small payment a day


def test_small_payments_to_one_account_add_up_over_a_month(tc, db):
    seen = []
    for i in range(3):
        _edit(db, "UPDATE expenses SET created_at = strftime('%Y-%m-%dT%H:%M:%f+00:00', julianday(created_at) - 2)")
        seen.append(_submit(tc, amount=4_900, invoice_ref=f"D-{i}"))
    assert [("FRAUD-ACCOUNT-MONTH" in _rules(r), r.json()["required_quorum"]) for r in seen] == [(False, 1), (False, 1), (True, 2)]
    _edit(db, "UPDATE expenses SET created_at = strftime('%Y-%m-%dT%H:%M:%f+00:00', julianday(created_at) - 40)")
    assert _submit(tc, amount=4_900, invoice_ref="D-9").json()["required_quorum"] == 1


# 9. The exported table holds text, not formulas


def test_exported_text_cannot_become_a_formula(tc):
    exp = _submit(tc).json()["id"]
    reason = "no;=HYPERLINK(1)\n@SUM(1), +1"
    tc.post(f"/api/expenses/{exp}/reject", headers=auth("cco"), json={"reason": reason})
    text = tc.get("/api/audit/export?fmt=csv", headers=auth("auditor")).text
    details = list(csv.reader(io.StringIO(text)))[-1][-1]
    # Excel splits at semicolons in many countries, so every place where a cell may start is covered
    assert ";'=HYPERLINK" in details and "\n'@SUM" in details and ", '+1" in details


# 10. Refusals are recorded, but nobody can fill the log with them


def test_repeated_refusals_do_not_fill_the_log(tc):
    exp = _submit(tc).json()["id"]
    answers = {tc.post(f"/api/expenses/{exp}/sign", headers=auth("james")).status_code for _ in range(60)}
    assert answers == {403}
    actions = _actions(tc)
    assert actions.count("BLOCKED_NOT_COMMITTEE_MEMBER") == 20 and actions.count("REFUSALS_NOT_LISTED") == 1
    # Other people are not affected, and neither is an allowed action
    assert _code(tc.post(f"/api/expenses/{exp}/sign", headers=auth("rogue")))[0] == 403
    assert _actions(tc)[-1] == "BLOCKED_PRIVILEGE_ESCALATION_BLOCKED"
    assert sign(tc, exp, "cfo").json()["status"] == "DISBURSED"


# Smaller ones


@pytest.mark.parametrize("value", ["   ", "**", "A\u200bB"])
def test_an_exception_for_nothing_is_refused(tc, value):
    body = {"pattern_type": "USER_ACCOUNT", "pattern_value": value}
    assert tc.post("/api/scanner/expected-patterns", headers=auth("auditor"), json=body).status_code == 422


def test_joiners_are_allowed_only_inside_scripts_that_need_them(tc):
    assert _submit(tc, payee="\u0634\u0631\u06a9\u062a\u200c\u0647\u0627").status_code == 201
    for payee in ("AC\u200cME", "\u0634\u200c", "\u0634\u200c\u200c\u0634"):
        assert _submit(tc, payee=payee).status_code == 422
