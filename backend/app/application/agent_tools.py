"""The only way for the model to act. A tool that is not listed here does not exist for the agent.

There is deliberately no tool to submit, sign, reject, change a payee account or list payments.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Annotated, Any, Callable, Dict, List, Optional, Tuple, Type

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from app.domain.agent import (
    AgentMandate,
    AgentMandatePolicy,
    AgentRun,
    DraftReconciler,
    DraftStatus,
    ExpenseDraft,
    FieldEvidence,
)
from app.domain.einvoice import DraftSource, check_e_invoice
from app.domain.models import Actor, ExpenseStatus, PolicyConfig, Priority, Role
from app.domain.policies import QuorumCalculator
from app.ports.llm import ToolCall, ToolResult, ToolSpec
from app.ports.repositories import UnitOfWork

AGENT_ACTOR = Actor("agent-intake", "Invoice intake agent", Role.AGENT, department="Automation")

CATEGORIES = [
    "Operations",
    "Cloud Infrastructure",
    "Compliance & Audit",
    "Data Center Capex",
    "Legal & Advisory",
]


def _text(max_length: int, min_length: int = 1):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length)]


class _Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReadInvoiceInput(_Input):
    pass


class CheckDuplicateInput(_Input):
    invoice_ref: _text(80)


class PreviewPolicyInput(_Input):
    amount: float = Field(gt=0, allow_inf_nan=False)
    currency: _text(3, 3)


class CreateDraftInput(_Input):
    payee: Optional[_text(120)]
    iban_or_account: Optional[_text(64, 4)]
    amount: Optional[Annotated[float, Field(gt=0, allow_inf_nan=False)]]
    currency: Optional[_text(3, 3)]
    invoice_ref: Optional[_text(80)]
    category: _text(80)
    purpose: _text(500)
    questions: List[_text(300)] = Field(max_length=5)


def _schema(properties: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _nullable(kind: str, description: str) -> Dict[str, Any]:
    return {"type": [kind, "null"], "description": description}


# Limits such as lengths are enforced by the models above; providers do not accept them in strict schemas
TOOL_SPECS = [
    ToolSpec("read_invoice", "Return the text of the invoice for this run, one numbered line per line.", _schema({})),
    ToolSpec(
        "check_duplicate",
        "Say whether a payment request with this invoice number already exists.",
        _schema({"invoice_ref": {"type": "string"}}),
    ),
    ToolSpec(
        "preview_policy",
        "Return how many human signatures an amount will need.",
        _schema({
            "amount": {"type": "number"},
            "currency": {"type": "string", "description": "ISO code, for example EUR."},
        }),
    ),
    ToolSpec(
        "create_draft",
        "Save the draft for the employee to review. This ends the run, and only one draft is allowed. "
        "Use null for any value the invoice does not state clearly, and ask about it in questions.",
        _schema({
            "payee": _nullable("string", "The company to be paid, spelled as on the invoice."),
            "iban_or_account": _nullable("string", "The account to pay."),
            "amount": _nullable("number", "The total still to be paid, including tax."),
            "currency": _nullable("string", "ISO code, for example EUR."),
            "invoice_ref": _nullable("string", "The invoice number."),
            "category": {"type": "string", "enum": CATEGORIES},
            "purpose": {"type": "string", "description": "One neutral sentence: what was bought."},
            "questions": {"type": "array", "items": {"type": "string"}, "description": "Empty when nothing is unclear."},
        }),
    ),
]


@dataclass(frozen=True)
class InvoiceDocument:
    filename: str
    sha256: str
    text: str
    pages: Tuple[bytes, ...] = ()  # only for a model that reads pictures
    source: str = DraftSource.AI


class ToolDenied(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def fingerprint(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode("utf-8")).hexdigest()


class ToolGateway:
    """Checks, runs and logs every tool request of one run."""

    def __init__(
        self,
        *,
        uow_factory: Callable[[], UnitOfWork],
        config: PolicyConfig,
        reconciler: DraftReconciler,
        mandate: AgentMandate,
        run: AgentRun,
        owner: Actor,
        document: InvoiceDocument,
    ) -> None:
        self._uow_factory = uow_factory
        self._config = config
        self._reconciler = reconciler
        self._mandate = mandate
        self._run = run
        self._owner = owner
        self._document = document
        self._calls = 0
        self.draft: Optional[ExpenseDraft] = None
        self._tools: Dict[str, tuple[Type[_Input], Callable[[UnitOfWork, Any], Dict[str, Any]]]] = {
            "read_invoice": (ReadInvoiceInput, self._read_invoice),
            "check_duplicate": (CheckDuplicateInput, self._check_duplicate),
            "preview_policy": (PreviewPolicyInput, self._preview_policy),
            "create_draft": (CreateDraftInput, self._create_draft),
        }

    def call(self, request: ToolCall) -> ToolResult:
        self._calls += 1
        # The tool's effect and its log entry commit together, so nothing can happen unlogged
        with self._uow_factory() as uow:
            try:
                output = self._dispatch(uow, request)
                outcome, code, is_error = "AGENT_TOOL_CALLED", "OK", False
            except ToolDenied as exc:
                output = {"error": exc.code, "message": str(exc)}
                outcome, code, is_error = "AGENT_TOOL_DENIED", exc.code, True
            # The name comes from the model, so an unknown one is not copied into a ledger nobody can clean
            tool = request.name if request.name in self._tools else "unknown tool"
            uow.audit_ledger.append(
                actor_id=AGENT_ACTOR.id,
                actor_name=AGENT_ACTOR.name,
                action=outcome,
                expense_id=None,
                details=f"{self._run.id}: {tool} for {self._owner.name}: {code}.",
                verified=not is_error,
                metadata={
                    "run_id": self._run.id,
                    "on_behalf_of": self._owner.id,
                    "tool": tool,
                    "code": code,
                    "input_sha256": fingerprint(request.input),
                    "output_sha256": fingerprint(output),
                },
            )
            if self.draft is not None and not is_error and tool == "create_draft":
                uow.audit_ledger.append(
                    actor_id=AGENT_ACTOR.id,
                    actor_name=AGENT_ACTOR.name,
                    action="AGENT_DRAFT_CREATED",
                    expense_id=None,
                    details=f"{self.draft.id} prepared for {self._owner.name}. Not submitted.",
                    metadata={
                        "run_id": self._run.id,
                        "draft_id": self.draft.id,
                        "invoice_sha256": self._document.sha256,
                        "needs_review": [e.field for e in self.draft.evidence if e.needs_review],
                    },
                )
            uow.commit()
        self._run.steps.append({"tool": tool, "code": code})
        pages = self._document.pages if tool == "read_invoice" and not is_error else ()
        return ToolResult(request.id, json.dumps(output, ensure_ascii=False), is_error, pages)

    def _dispatch(self, uow: UnitOfWork, request: ToolCall) -> Dict[str, Any]:
        if self._calls > self._mandate.limits.max_tool_calls:
            raise ToolDenied("TOOL_LIMIT_REACHED", "No tool calls left in this run.")
        if datetime.now(timezone.utc) >= self._mandate.expires_at:
            raise ToolDenied("MANDATE_EXPIRED", "The time allowed for this run is over.")
        if request.name not in self._tools:
            raise ToolDenied("UNKNOWN_TOOL", "This tool does not exist.")
        input_model, handler = self._tools[request.name]
        try:
            args = input_model.model_validate(request.input)
        except ValidationError as exc:
            problems = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            raise ToolDenied("INVALID_INPUT", problems) from exc
        return handler(uow, args)

    def _read_invoice(self, uow: UnitOfWork, args: ReadInvoiceInput) -> Dict[str, Any]:
        lines = [f"{n}: {line}" for n, line in enumerate(self._document.text.splitlines(), start=1)]
        return {"untrusted_invoice_text": "\n".join(lines)}

    def _check_duplicate(self, uow: UnitOfWork, args: CheckDuplicateInput) -> Dict[str, Any]:
        ref = args.invoice_ref.upper()
        exists = any(
            e.invoice_ref.upper() == ref and e.status not in {ExpenseStatus.REJECTED, ExpenseStatus.BLOCKED}
            for e in uow.expenses_read.list_all()
        )
        return {"already_requested": exists}

    def _preview_policy(self, uow: UnitOfWork, args: PreviewPolicyInput) -> Dict[str, Any]:
        try:
            needed = QuorumCalculator.required_signatures(args.amount, Priority.STANDARD, self._config, args.currency)
        except ValueError as exc:
            raise ToolDenied("CURRENCY_NOT_ALLOWED", str(exc)) from exc
        return {"signatures_required": needed}

    def _create_draft(self, uow: UnitOfWork, args: CreateDraftInput) -> Dict[str, Any]:
        if self.draft is not None:
            raise ToolDenied("DRAFT_ALREADY_CREATED", "Only one draft is allowed per run.")

        decision = AgentMandatePolicy.evaluate(
            self._mandate,
            args.amount,
            args.currency,
            self._drafted_today_usd(uow),
            self._config,
            datetime.now(timezone.utc),
        )
        if not decision.allowed:
            raise ToolDenied(decision.code, decision.reason)

        values = args.model_dump(exclude={"questions"})
        if values["currency"]:
            values["currency"] = values["currency"].upper()
        if values["category"] not in CATEGORIES:
            raise ToolDenied("INVALID_INPUT", "category: unknown value")
        self.draft = ExpenseDraft(
            id=f"DRF-{uuid.uuid4().hex[:8].upper()}",
            run_id=self._run.id,
            owner_id=self._owner.id,
            owner_name=self._owner.name,
            filename=self._document.filename,
            invoice_sha256=self._document.sha256,
            invoice_text=self._document.text,
            model=self._run.model,
            values=values,
            evidence=self._check(values, known_accounts_for(uow, values["payee"])),
            questions=args.questions,
            source=self._document.source,
        )
        uow.agent.save_draft(self.draft)
        return {"draft_id": self.draft.id, "status": "waiting for the employee"}

    def _check(self, values: Dict[str, Any], known_accounts: frozenset[str]) -> List[FieldEvidence]:
        document = self._document
        if document.source == DraftSource.AI:
            return self._reconciler.check(values, document.text, known_accounts)
        return check_e_invoice(self._reconciler, values, values, document.text, document.source, known_accounts)

    def _drafted_today_usd(self, uow: UnitOfWork) -> float:
        today = datetime.now(timezone.utc).date().isoformat()
        total = 0.0
        for draft in uow.agent.list_drafts(self._owner.id):
            amount, currency = draft.values.get("amount"), draft.values.get("currency")
            if draft.status is DraftStatus.DISCARDED or not draft.created_at.startswith(today):
                continue
            if amount and currency:
                total += self._config.to_usd(amount, currency)
        return total


def known_accounts_for(uow: UnitOfWork, payee: Optional[str]) -> frozenset[str]:
    """Accounts this payee was really paid on: humans already approved them, so no separate list to protect."""
    if not payee:
        return frozenset()
    name = payee.strip().casefold()
    return frozenset(
        e.iban_or_account
        for e in uow.expenses_read.list_all()
        if e.status is ExpenseStatus.DISBURSED and e.payee.strip().casefold() == name
    )
