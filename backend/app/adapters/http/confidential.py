"""What an employee may read in a warning. Some warnings are built from colleagues' payments.

The full text stays in the database, and the committee reads it. Only the answer to everyone else is shortened.
"""

from __future__ import annotations

from typing import Dict

from app.domain.agent import EvidenceStatus

_ACCOUNT_CHANGED = f"AI-DRAFT-IBAN_OR_ACCOUNT-{EvidenceStatus.ACCOUNT_CHANGED.value}"
_OTHER_ACCOUNT = "Earlier payments to this payee used another account. Call the payee on a known number."

_SHORT = {
    "FRAUD-DUP-INVOICE": "This invoice number was used before. An approver will check it.",
    "FRAUD-SPLIT-TX": "Several recent payments go to this account. An approver will check them.",
    "FRAUD-ACCOUNT-CHANGED": _OTHER_ACCOUNT,
    "FRAUD-ACCOUNT-MONTH": "Many small payments go to this account. An approver will check them.",
    _ACCOUNT_CHANGED: _OTHER_ACCOUNT,
}
# Built from the employee's own request, invoice and behaviour only
_OWN_DATA = ("FRAUD-REQUESTER-CUMULATIVE", "FRAUD-OFF-HOURS-URGENT", "AI-DRAFT-")
# A new rule stays hidden until someone decides that it reveals nothing
_UNKNOWN = "This request needs an extra check by an approver."


def flag_for_employee(flag: Dict) -> Dict:
    rule = flag["rule_id"]
    if rule not in _SHORT and rule.startswith(_OWN_DATA):
        return flag
    return {**flag, "message": _SHORT.get(rule, _UNKNOWN)}


def evidence_for_employee(evidence: Dict) -> Dict:
    if evidence["status"] == EvidenceStatus.ACCOUNT_CHANGED:
        return {**evidence, "other_value": None}
    return evidence
