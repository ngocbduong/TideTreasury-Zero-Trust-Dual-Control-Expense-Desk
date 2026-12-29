"""ACID: what must hold when two requests arrive together, or when the server fails halfway."""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.adapters.demo_identity import DEFAULT_ACTORS
from app.adapters.rule_based_llm import RuleBasedLlm
from app.application.services import SubmitExpenseCommand
from app.container import AppContainer
from app.domain.models import Priority

ALICE = DEFAULT_ACTORS["token-alice"]
INVOICE = b"""Vendor: Nordic Paper AB
Invoice No: NP-2201
IBAN: DE89370400440532013000
Total: EUR 1,200.00
"""


@pytest.fixture()
def container(tmp_path):
    return AppContainer(tmp_path / "acid.db", RuleBasedLlm())


def _command(key):
    return SubmitExpenseCommand(
        "Nordic Paper AB", "DE89370400440532013000", 1200.0, "EUR", "Operations", Priority.STANDARD, "NP-2201", "Paper", key
    )


def _submit_together(container, monkeypatch, *keys):
    """Holds each request after it has read the history, so that the other one can read it too, if allowed."""
    both_have_read = threading.Barrier(2)
    fraud = container.disbursement_svc._fraud
    screen = fraud.screen

    def slow_screen(*args):
        try:
            both_have_read.wait(timeout=0.5)
        except threading.BrokenBarrierError:
            pass  # the other request is waiting for the lock, as it should
        return screen(*args)

    monkeypatch.setattr(fraud, "screen", slow_screen)
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(lambda key: container.disbursement_svc.submit(_command(key), ALICE), keys))


def test_isolation_the_same_invoice_sent_twice_at_once_is_flagged(container, monkeypatch):
    expenses = _submit_together(container, monkeypatch, "key-1", "key-2")
    flagged = [e for e in expenses if any("DUP" in f.rule_id for f in e.risk_flags)]
    assert len(flagged) == 1


def test_isolation_a_retry_sent_at_once_creates_one_request(container, monkeypatch):
    first, second = _submit_together(container, monkeypatch, "same-key", "same-key")
    assert first.id == second.id
    assert container.audit_svc.verify_integrity().total_entries == 1


def test_atomicity_a_failed_confirmation_leaves_no_request(container, monkeypatch):
    draft, _ = container.agent_svc.prepare_draft("invoice.txt", INVOICE, ALICE)
    entries = container.audit_svc.verify_integrity().total_entries
    values = {**draft.values, "category": "Operations", "purpose": "Paper"}

    from app.adapters import sqlite_uow

    def crash(*_):
        raise OSError("disk full")

    monkeypatch.setattr(sqlite_uow._SQLiteAgentRepo, "save_draft", crash)
    with pytest.raises(OSError):
        container.agent_svc.confirm(draft.id, ALICE, values, Priority.STANDARD, list(values))

    assert container.disbursement_svc.list_expenses(ALICE) == []
    assert container.audit_svc.verify_integrity().total_entries == entries
