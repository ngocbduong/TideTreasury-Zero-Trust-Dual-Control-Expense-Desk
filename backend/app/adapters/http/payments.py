"""Endpoints for payment requests, approval rules and signing keys."""

from __future__ import annotations

from dataclasses import asdict
from typing import Annotated, Optional

from fastapi import APIRouter, Header, Query

from app.adapters.http.access import Services, SignedIn
from app.adapters.http.confidential import flag_for_employee
from app.adapters.http.schemas import (
    EnrolKeyRequest,
    RejectExpenseRequest,
    RevokeKeyRequest,
    SignExpenseRequest,
    SubmitExpenseRequest,
)
from app.application.services import SignedApproval, SubmitExpenseCommand
from app.container import AppContainer
from app.domain.models import MAX_AMOUNT, Actor, Expense, Priority

router = APIRouter()


def expense_response(services: AppContainer, expense: Expense, actor: Actor, log_problem: Optional[str] = None) -> dict:
    approval = asdict(services.disbursement_svc.approval_view(expense, actor))
    body = {**asdict(expense), "approval": approval, "log_problem": log_problem}
    if log_problem:
        body["release_token"] = None
        approval.update(can_sign=False, code="RECORD_CHANGED", reason=log_problem)
    if not actor.is_committee:
        body["release_token"] = None
        body["risk_flags"] = [flag_for_employee(f) for f in body["risk_flags"]]
    return body


@router.get("/api/health")
def health(services: Services):
    v = services.audit_svc.recent_integrity()
    return {
        "status": "ok",
        "auth_mode": services.identity.mode,
        "signature_check": services.verifier.breaker.state,
        "ledger_valid": v.valid,
        "ledger_entries": v.total_entries,
    }


@router.get("/api/me")
def who_am_i(actor: SignedIn):
    return {"id": actor.id, "name": actor.name, "role": actor.role.value}


@router.get("/api/policy/quorum")
def preview_quorum(
    services: Services,
    actor: SignedIn,
    amount: Annotated[float, Query(gt=0, le=MAX_AMOUNT, allow_inf_nan=False)],
    currency: str = "USD",
    priority: Priority = Priority.STANDARD,
):
    required, seats = services.disbursement_svc.preview_quorum(amount, currency, priority)
    return {"required_quorum": required, "seats": [asdict(s) for s in seats]}


@router.get("/api/policy/matrix")
def approval_matrix(services: Services, actor: SignedIn):
    return [asdict(tier) for tier in services.disbursement_svc.approval_matrix()]


@router.get("/api/expenses")
def list_expenses(services: Services, actor: SignedIn):
    return [expense_response(services, e, actor, problem) for e, problem in services.disbursement_svc.list_expenses(actor)]


@router.post("/api/expenses", status_code=201)
def submit_expense(
    body: SubmitExpenseRequest,
    services: Services,
    actor: SignedIn,
    idempotency_key: Annotated[Optional[str], Header(alias="Idempotency-Key")] = None,
):
    command = SubmitExpenseCommand(**body.model_dump(), idempotency_key=idempotency_key)
    return expense_response(services, services.disbursement_svc.submit(command, actor), actor)


@router.post("/api/expenses/{expense_id}/sign")
def sign_expense(expense_id: str, services: Services, actor: SignedIn, body: Optional[SignExpenseRequest] = None):
    approval = SignedApproval(**body.model_dump()) if body else None
    return expense_response(services, services.disbursement_svc.sign(expense_id, actor, approval), actor)


@router.post("/api/expenses/{expense_id}/reject")
def reject_expense(expense_id: str, body: RejectExpenseRequest, services: Services, actor: SignedIn):
    return expense_response(services, services.disbursement_svc.reject(expense_id, actor, body.reason), actor)


# Public keys are not secret: anyone signed in can check a signature with them
@router.get("/api/signing-keys")
def list_signing_keys(services: Services, actor: SignedIn):
    return [asdict(k) for k in services.signing_key_svc.list_keys()]


@router.post("/api/signing-keys", status_code=201)
def enrol_signing_key(body: EnrolKeyRequest, services: Services, actor: SignedIn):
    return asdict(services.signing_key_svc.enrol(actor, body.public_key, body.proof, body.replacement))


@router.post("/api/signing-keys/{key_id}/revoke")
def revoke_signing_key(key_id: str, services: Services, actor: SignedIn, body: Optional[RevokeKeyRequest] = None):
    return asdict(services.signing_key_svc.revoke(key_id, actor, body.signature if body else None))
