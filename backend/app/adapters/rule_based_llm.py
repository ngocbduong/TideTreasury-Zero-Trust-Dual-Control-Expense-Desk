"""A stand-in for the model that uses only the regex parser. No network, no key, no AI.

It drives the same tools as a real model, so it serves for demos and as the evaluation baseline.
"""

from __future__ import annotations

import json
import re
from typing import Sequence

from app.domain.vouching import DeterministicInvoiceParser
from app.ports.llm import LlmStep, ToolCall, ToolResult, ToolResults, ToolSpec, Turn

_PAYEE_RE = re.compile(r"^\s*(?:vendor|supplier|seller|from|payee|beneficiary)\s*:\s*(.+?)\s*$", re.I | re.M)


def invoice_text(result: ToolResult) -> str:
    """The invoice without the line numbers that read_invoice adds."""
    numbered = json.loads(result.content)["untrusted_invoice_text"]
    return "\n".join(line.partition(": ")[2] for line in numbered.split("\n"))


class RuleBasedLlm:
    model = "rule-based-baseline"
    reads_pages = False
    runs_on = "rules"

    def __init__(self) -> None:
        self._parser = DeterministicInvoiceParser()

    def next_step(self, system: str, tools: Sequence[ToolSpec], history: Sequence[Turn]) -> LlmStep:
        last = history[-1]
        if not isinstance(last, ToolResults):
            return LlmStep([ToolCall("read", "read_invoice", {})])
        if last.results[0].is_error:
            return LlmStep([])
        text = invoice_text(last.results[0])
        fields = self._parser.parse(text)
        payee = _PAYEE_RE.search(text)
        values = {
            "payee": payee.group(1) if payee else None,
            "iban_or_account": fields.iban,
            "amount": fields.total_amount,
            "currency": fields.currency,
            "invoice_ref": fields.invoice_number,
        }
        questions = [f"Please add the {name.replace('_', ' ')}." for name, value in values.items() if value is None]
        draft = {**values, "category": "Operations", "purpose": "Payment of the attached invoice.", "questions": questions}
        return LlmStep([ToolCall("draft", "create_draft", draft)])
