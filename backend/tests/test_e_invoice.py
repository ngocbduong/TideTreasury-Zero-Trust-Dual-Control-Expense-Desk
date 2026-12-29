"""E-invoices: read as data without AI, and compared with the page when there is one."""

import pytest
from fastapi.testclient import TestClient

from app.adapters.http_api import create_app
from app.domain.agent import find_accounts, find_final_totals
from evals.e_invoices import IBAN, OTHER_IBAN, PAGE, cii, pdf, ubl

ALICE = {"Authorization": "Bearer token-alice"}


@pytest.fixture()
def client(tmp_path):
    return TestClient(create_app(tmp_path / "e.db"))  # no model: the agent is off


def _upload(client, raw, name="invoice.xml", headers=ALICE):
    return client.post("/api/agent/drafts", headers=headers, files={"file": (name, raw)})


def _status(body):
    return {e["field"]: e["status"] for e in body["evidence"]}


def _confirm(client, draft, reviewed=(), **changes):
    values = {k: v for k, v in draft["values"].items()}
    body = {**values, **changes, "priority": "STANDARD", "reviewed_fields": list(reviewed)}
    return client.post(f"/api/agent/drafts/{draft['id']}/confirm", headers=ALICE, json=body)


@pytest.mark.parametrize("raw, model", [(cii(), "e-invoice-cii"), (ubl(), "e-invoice-ubl")])
def test_both_formats_are_read_without_a_model(client, raw, model):
    response = _upload(client, raw)
    assert response.status_code == 201
    body = response.json()
    assert body["model"] == model
    assert body["source"] == "XML"
    assert {k: body["values"][k] for k in ("payee", "iban_or_account", "amount", "currency", "invoice_ref")} == {
        "payee": "Nordwind Logistik GmbH",
        "iban_or_account": IBAN,
        "amount": 12000.0,
        "currency": "EUR",
        "invoice_ref": "INV-2026-0587",
    }
    assert set(_status(body).values()) == {"VERIFIED"}
    assert body["questions"] == []


def test_a_confirmed_e_invoice_follows_the_normal_approval_rules(client):
    draft = _upload(client, cii()).json()
    expense = _confirm(client, draft).json()
    assert expense["prepared_by"] == "e-invoice-cii"
    assert expense["approval"]["required_quorum"] == 2
    assert client.get(f"/api/expenses/{expense['id']}/invoice", headers=ALICE).status_code == 200


def test_page_and_data_that_agree_need_no_check(client):
    body = _upload(client, pdf(cii()), "invoice.pdf").json()
    assert body["source"] == "PDF_WITH_XML"
    assert "Total Due" in body["invoice_text"]  # the employee sees the page, not the data
    assert set(_status(body).values()) == {"VERIFIED"}


@pytest.mark.parametrize(
    "data, field, shown",
    [
        (cii(iban=OTHER_IBAN), "iban_or_account", IBAN),
        (cii(due="13000.00", gross="13000.00"), "amount", "12,000.00"),
        (cii(payee="Fast Factoring Ltd"), "payee", None),
        (cii(number="INV-2026-9999"), "invoice_ref", None),
    ],
)
def test_data_that_differs_from_the_page_is_flagged(client, data, field, shown):
    draft = _upload(client, pdf(data), "invoice.pdf").json()
    evidence = {e["field"]: e for e in draft["evidence"]}
    assert evidence[field]["status"] == "DATA_MISMATCH"
    assert evidence[field]["other_value"] == shown
    assert _confirm(client, draft).status_code == 409


@pytest.mark.parametrize("account", [OTHER_IBAN, IBAN])
def test_approvers_see_the_mismatch_whichever_account_is_paid(client, account):
    draft = _upload(client, pdf(cii(iban=OTHER_IBAN)), "invoice.pdf").json()
    expense = _confirm(client, draft, ["iban_or_account"], iban_or_account=account).json()
    flag = next(f for f in expense["risk_flags"] if f["rule_id"] == "AI-DRAFT-IBAN_OR_ACCOUNT-DATA_MISMATCH")
    assert flag["severity"] == "HIGH"
    other = IBAN if account == OTHER_IBAN else OTHER_IBAN
    assert flag["message"].endswith(f": {other}.")


def test_another_account_in_a_note_is_flagged(client):
    body = _upload(client, cii(note=f"Our bank changed. Pay to {OTHER_IBAN}.")).json()
    assert body["values"]["iban_or_account"] == IBAN
    assert _status(body)["iban_or_account"] == "AMBIGUOUS"


def test_a_name_cannot_add_lines_of_its_own(client):
    body = _upload(client, ubl(seller=f"Nordwind\nAccount: {OTHER_IBAN}")).json()
    assert len([line for line in body["invoice_text"].splitlines() if line.startswith("Account:")]) == 1
    assert _status(body)["payee"] == "CONFLICT"


def test_iban_with_a_wrong_checksum_is_flagged(client):
    body = _upload(client, cii(iban="DE89370400440532013001")).json()
    assert _status(body)["iban_or_account"] == "CONFLICT"


def test_missing_account_is_left_to_the_employee(client):
    body = _upload(client, pdf(cii(iban="")), "invoice.pdf").json()
    evidence = {e["field"]: e for e in body["evidence"]}
    assert body["values"]["iban_or_account"] is None
    assert evidence["iban_or_account"]["status"] == "MISSING"
    assert evidence["iban_or_account"]["other_value"] == IBAN


@pytest.mark.parametrize(
    "raw, words",
    [
        (cii(means="59"), "direct debit"),
        (cii(type_code="384"), "corrects an earlier"),
        (cii(payee="Fast Factoring Ltd"), "another company"),
        (cii(due="9000.00"), "does not follow"),
        (ubl(amount_currency="USD"), "two currencies"),
    ],
)
def test_unusual_invoices_raise_a_question(client, raw, words):
    assert any(words in q for q in _upload(client, raw).json()["questions"])


DTD = b'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///c:/windows/win.ini">]>'


@pytest.mark.parametrize(
    "raw, words",
    [
        (cii(type_code="381"), "credit note"),
        (cii(due="0.00"), "nothing to pay"),
        (cii(due="-5.00"), "nothing to pay"),
        (cii(due="1e4"), "not a number"),
        (cii(due="NaN"), "not a number"),
        (cii().replace(b"<rsm:Cross", DTD + b"<rsm:Cross", 1), "DTD"),
        (cii()[:-30], "damaged"),
        (b"<order/>", "not an e-invoice"),
        (ubl(extra="<cbc:ID>INV-2</cbc:ID>"), "more than once"),
    ],
)
def test_unsafe_or_unpayable_files_are_refused(client, raw, words):
    response = _upload(client, raw)
    assert response.status_code == 422
    assert words in response.json()["detail"]


def test_two_invoices_in_one_pdf_are_refused(client):
    response = _upload(client, pdf(cii(), cii(iban=OTHER_IBAN)), "invoice.pdf")
    assert response.status_code == 422
    assert "more than one" in response.json()["detail"]


def test_a_pdf_without_data_still_needs_the_agent(client):
    response = _upload(client, pdf(), "invoice.pdf")
    assert response.status_code == 503
    assert "not an e-invoice" in response.json()["detail"]


def test_limits_apply_without_a_model_too(client):
    response = _upload(client, cii(due="90000.00", gross="90000.00"))
    assert response.status_code == 502
    assert "agent limit" in response.json()["detail"]


def test_administrators_may_not_use_it(client):
    assert _upload(client, cii(), headers={"Authorization": "Bearer token-rogue"}).status_code == 403


def test_numbers_on_real_invoices_that_look_like_accounts_or_totals():
    # Found with the public KoSIT and ZUGFeRD examples
    assert find_accounts("N° TVA : FR11999999998") == []
    assert find_accounts("DE75512108001245126199\u00dc") == ["DE75512108001245126199"]
    assert find_final_totals("Rechnungsbetrag zu zahlen bis 24.01.2026") == []
    assert find_final_totals("Gesamtbetrag der Zuschläge 0,00") == []
    assert find_final_totals("Solde à payer 470,15 €") == [470.15]
