"""Governance rules from AGENTS.md, plus regressions for audit-input and ledger integrity defects."""

from __future__ import annotations

import json
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.adapters.demo_identity import DEFAULT_ACTORS
from app.adapters.http.examples import SAMPLE_CYCLE_CSV, SAMPLE_JET_CSV, SAMPLE_TB_CSV
from app.adapters.sqlite_uow import SQLiteUnitOfWork
from app.domain.ledger import GENESIS_HASH, compute_entry_hash, verify_chain
from app.domain.models import AuditEntry, SignatureRecord
from app.main import create_app
from app.ports.repositories import ConcurrencyConflictError
from signing import sign


@pytest.fixture()
def api(tmp_path):
    db = tmp_path / "gov.db"
    app = create_app(db_path=db)
    return TestClient(app, raise_server_exceptions=False), db, app.state.container


def _auth(who: str) -> dict:
    return {"Authorization": f"Bearer token-{who}"}


def _submit(tc, amount, currency="USD", priority="STANDARD", ref="INV-1"):
    return tc.post(
        "/api/expenses",
        headers=_auth("alice"),
        json={
            "payee": "Vendor", "iban_or_account": f"IBAN-{ref}", "amount": amount,
            "currency": currency, "priority": priority, "invoice_ref": ref,
        },
    )


_sign = sign


@pytest.mark.parametrize(
    "amount, signers, released",
    [
        (50_000, ["cfo", "cco"], True),
        (50_000, ["auditor", "cfo"], True),
        (100_000, ["cfo", "cco"], True),
        (100_001, ["cfo", "cco"], False),
        (100_001, ["cfo", "cco", "ceo"], True),
        (500_000, ["ceo", "auditor", "cfo"], True),
    ],
)
def test_quorum_size_and_composition(api, amount, signers, released):
    tc, _, _ = api
    exp_id = _submit(tc, amount).json()["id"]
    for who in signers:
        resp = _sign(tc, exp_id, who)
        assert resp.status_code == 200
    assert (resp.json()["status"] == "DISBURSED") is released


@pytest.mark.parametrize(
    "amount, first, rejected",
    [(50_000, "cfo", "ceo"), (50_000, "cco", "auditor"), (2_000_000, "cco", "auditor")],
)
def test_signature_that_fills_no_mandatory_seat_is_blocked(api, amount, first, rejected):
    tc, _, _ = api
    exp_id = _submit(tc, amount).json()["id"]
    assert _sign(tc, exp_id, first).status_code == 200
    resp = _sign(tc, exp_id, rejected)
    assert resp.status_code == 403
    assert resp.json()["detail"]["code"] == "STAGE_GATE_VIOLATION"


def test_thresholds_compare_usd_equivalent_and_unknown_currency_fails_closed(api):
    tc, _, _ = api
    assert _submit(tc, 4_900, "EUR", ref="A").json()["required_quorum"] == 2
    assert _submit(tc, 90_000, "GBP", ref="B").json()["required_quorum"] == 3
    assert _submit(tc, 4_900, "VND", ref="C").json()["required_quorum"] == 1
    assert _submit(tc, 4_900, "BTC", ref="D").status_code == 422


@pytest.mark.parametrize("who, status", [("rogue", 403), ("alice", 403), ("cfo", 403), ("cco", 200), ("auditor", 200)])
def test_only_control_functions_may_whitelist_findings(api, who, status):
    tc, _, _ = api
    body = {"pattern_type": "DOC_RULE", "pattern_value": "BKPF-1|X"}
    assert tc.post("/api/scanner/expected-patterns", headers=_auth(who), json=body).status_code == status


@pytest.mark.parametrize("path", ["/api/audit/export", "/api/audit/ledger", "/api/audit/verify"])
def test_audit_evidence_is_closed_to_non_committee(api, path):
    tc, _, _ = api
    assert tc.get(path, headers=_auth("rogue")).status_code == 403
    assert tc.get(path, headers=_auth("alice")).status_code == 403
    assert tc.get(path, headers=_auth("auditor")).status_code == 200


def test_stale_write_is_rejected_instead_of_dropping_a_signature(api):
    tc, db, container = api
    exp_id = _submit(tc, 50_000).json()["id"]
    with SQLiteUnitOfWork(db) as uow:
        first, stale = uow.expenses_read.get_by_id(exp_id), uow.expenses_read.get_by_id(exp_id)
    for exp, who in ((first, "cfo"), (stale, "cco")):
        actor = DEFAULT_ACTORS[f"token-{who}"]
        exp.signatures.append(SignatureRecord(actor.id, actor.name, actor.role, "key", "00", "now"))
        exp.version += 1
    with SQLiteUnitOfWork(db) as uow:
        uow.expenses_write.save(first)
        uow.commit()
    with SQLiteUnitOfWork(db) as uow, pytest.raises(ConcurrencyConflictError):
        uow.expenses_write.save(stale)
    with SQLiteUnitOfWork(db) as uow:
        assert [s.signer_id for s in uow.expenses_read.get_by_id(exp_id).signatures] == ["approver-cfo"]


def test_ledger_detects_forged_actor_name_and_verified_flag(api):
    tc, db, _ = api
    _submit(tc, 6_000)
    with SQLiteUnitOfWork(db) as uow:
        entry = uow.audit_ledger.list_all()[0]
    assert verify_chain([entry]).valid
    assert not verify_chain([replace(entry, actor_name="Someone Else")]).valid
    assert not verify_chain([replace(entry, verified=not entry.verified)]).valid


def _entry(seq, prev, legacy):
    entry_hash = compute_entry_hash(
        seq_id=seq, timestamp="t", actor_id="a", action="X", expense_id=None, details="d",
        prev_hash=prev, actor_name="Alice", verified=True, legacy=legacy,
    )
    return AuditEntry(seq, "t", "a", "Alice", "X", None, "d", prev, entry_hash)


def test_ledger_keeps_verifying_old_entries_but_rejects_format_downgrade():
    old = _entry(1, GENESIS_HASH, legacy=True)
    new = _entry(2, old.entry_hash, legacy=False)
    assert verify_chain([old, new]).valid
    assert not verify_chain([old, new, _entry(3, new.entry_hash, legacy=True)]).valid


_BAD_COLUMNS = "foo,bar\n1,2\n3,4\n"


@pytest.mark.parametrize(
    "path, content, form, filename",
    [
        ("scanner/journal-entries", _BAD_COLUMNS, {}, "a.csv"),
        ("scanner/sap-sod", _BAD_COLUMNS, {}, "a.csv"),
        ("planning/analytical-review", _BAD_COLUMNS, {}, "a.csv"),
        ("audit/cycles/analyze", _BAD_COLUMNS, {}, "a.csv"),
        ("scanner/journal-entries", SAMPLE_JET_CSV.replace("50000.00", "abc"), {}, "a.csv"),
        ("scanner/journal-entries", SAMPLE_JET_CSV.replace("50000.00", "nan"), {}, "a.csv"),
        ("planning/analytical-review", SAMPLE_TB_CSV, {"benchmark": "zzz"}, "a.csv"),
        ("audit/cycles/analyze", SAMPLE_CYCLE_CSV, {"fiscal_year_end": "nope"}, "a.csv"),
        ("scanner/sap-sod", "this is not a zip archive", {}, "a.xlsx"),
    ],
)
def test_untrustworthy_audit_input_is_rejected(api, path, content, form, filename):
    tc, _, _ = api
    resp = tc.post(
        f"/api/upload/{path}", headers=_auth("auditor"), files={"file": (filename, content.encode())}, data=form
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]


def test_batch_vouching_rejects_malformed_samples(api):
    tc, _, _ = api
    resp = tc.post(
        "/api/vouching/batch", headers=_auth("auditor"),
        data={"mus_samples_json": "[1]"}, files=[("files", ("a.txt", b"Invoice 1"))],
    )
    assert resp.status_code == 400


def test_mus_sample_carries_posting_date_so_batch_vouching_checks_it(api):
    tc, _, _ = api
    sampling = tc.post(
        "/api/scanner/audit-sampling", headers=_auth("auditor"),
        json={"csv_content": SAMPLE_JET_CSV, "sample_size": 2},
    ).json()
    doc = next(d for d in sampling["mus_sample"]["selected_docs"] if d["doc_number"] == "BKPF-0001")
    invoice = b"Invoice No: BKPF-0001\nDate: 2027-01-03\nGrand Total: EUR 50,000.00\n"
    result = tc.post(
        "/api/vouching/batch", headers=_auth("auditor"),
        data={"mus_samples_json": json.dumps([doc])}, files=[("files", ("inv.txt", invoice))],
    ).json()["results"][0]
    assert "DOC-MISMATCH-DATE" in [m["rule_id"] for m in result["mismatches"]]


def test_mus_sample_carries_the_booked_iban_so_batch_vouching_compares_it(api):
    tc, _, _ = api
    csv_text = (
        "doc_number,posting_date,user_id,vendor_or_account,amount,iban\n"
        "BKPF-0001,2026-11-14,USR_CARTER,VEND-9001,50000.00,NL91 ABNA 0417 1643 00\n"
    )
    docs = tc.post(
        "/api/scanner/audit-sampling", headers=_auth("auditor"), json={"csv_content": csv_text, "sample_size": 1},
    ).json()["mus_sample"]["selected_docs"]

    def verdict(invoice_iban: str) -> str:
        invoice = f"Invoice No: BKPF-0001\nDate: 2026-11-14\nIBAN: {invoice_iban}\nGrand Total: EUR 50,000.00\n"
        return tc.post(
            "/api/vouching/batch", headers=_auth("auditor"),
            data={"mus_samples_json": json.dumps(docs)}, files=[("files", ("inv.txt", invoice.encode()))],
        ).json()["results"][0]["verdict"]

    assert verdict("NL91ABNA0417164300") == "MATCHED"
    assert verdict("CY17002001280000001200527600") == "MISMATCH"


def _listed(tc, expense_id, who):
    rows = tc.get("/api/expenses", headers=_auth(who)).json()
    return next(r for r in rows if r["id"] == expense_id)["approval"]


def test_api_tells_each_actor_whether_they_can_sign_and_who_is_missing(api):
    tc, _, _ = api
    exp_id = _submit(tc, 250_000).json()["id"]
    _sign(tc, exp_id, "cco")

    cfo = _listed(tc, exp_id, "cfo")
    assert cfo["can_sign"] is True and cfo["required_quorum"] == 3
    assert [(s["roles"], s["signed_by"]) for s in cfo["seats"]] == [
        (["CFO"], None), (["CCO", "AUDITOR"], "Elena Rostova"), (["CEO"], None),
    ]
    # SYSADMIN only sees its own requests
    rogue_id = tc.post("/api/expenses", headers=_auth("rogue"), json={
        "payee": "Vendor", "iban_or_account": "IBAN-R", "amount": 10, "invoice_ref": "INV-R",
    }).json()["id"]
    expected = {
        "cco": (exp_id, "DUPLICATE_SIGNATURE"), "auditor": (exp_id, "STAGE_GATE_VIOLATION"),
        "alice": (exp_id, "NOT_COMMITTEE_MEMBER"), "rogue": (rogue_id, "PRIVILEGE_ESCALATION_BLOCKED"),
    }
    for who, (exp_id, code) in expected.items():
        view = _listed(tc, exp_id, who)
        assert (view["can_sign"], view["code"]) == (False, code)
        # The advertised answer must match what signing actually does
        assert _sign(tc, exp_id, who).json()["detail"]["code"] == code


@pytest.mark.parametrize(
    "amount, priority, quorum", [(4_999, "STANDARD", 1), (100_000, "STANDARD", 2), (10, "EMERGENCY_VIP", 3)]
)
def test_quorum_preview_matches_submission(api, amount, priority, quorum):
    tc, _, _ = api
    preview = tc.get(
        "/api/policy/quorum", headers=_auth("alice"), params={"amount": amount, "priority": priority}
    ).json()
    assert preview["required_quorum"] == quorum == _submit(tc, amount, priority=priority).json()["required_quorum"]
    assert len(preview["seats"]) == quorum


def test_client_cannot_forge_server_controlled_fields(api):
    tc, _, _ = api
    body = {
        "payee": "Shell Co", "iban_or_account": "KY-000111", "amount": 420_000, "invoice_ref": "F-1",
        "status": "DISBURSED", "required_quorum": 0, "release_token": "FORGED", "requester_id": "approver-cfo",
    }
    exp = tc.post("/api/expenses", headers=_auth("rogue"), json=body).json()
    assert (exp["status"], exp["required_quorum"], exp["release_token"]) == ("PENDING_REVIEW", 3, None)
    assert exp["requester_id"] == "admin-rogue"


def test_published_matrix_matches_what_the_server_enforces(api):
    tc, _, _ = api
    tiers = tc.get("/api/policy/matrix", headers=_auth("alice")).json()
    assert [t["required_quorum"] for t in tiers] == [1, 2, 3]
    small, standard, vip = tiers

    def preview(amount, priority="STANDARD"):
        params = {"amount": amount, "priority": priority}
        return tc.get("/api/policy/quorum", headers=_auth("alice"), params=params).json()

    cases = [
        (small, preview(standard["from_usd"] - 0.01)),
        (standard, preview(standard["from_usd"])),
        (standard, preview(vip["above_usd"])),
        (vip, preview(vip["above_usd"] + 0.01)),
        (vip, preview(1, "EMERGENCY_VIP")),
    ]
    for tier, enforced in cases:
        assert (tier["required_quorum"], tier["seats"]) == (enforced["required_quorum"], enforced["seats"])
