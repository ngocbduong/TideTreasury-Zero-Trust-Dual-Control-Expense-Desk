"""Endpoints for invoice drafts. The agent prepares them; it never submits or signs."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, HTTPException, UploadFile

from app.adapters.http.access import Services, SignedIn
from app.adapters.http.confidential import evidence_for_employee
from app.adapters.http.payments import expense_response
from app.adapters.http.schemas import ConfirmDraftRequest
from app.container import AppContainer
from app.domain.agent import ExpenseDraft
from app.domain.models import Actor

MAX_INVOICE_BYTES = 5 * 1024 * 1024

router = APIRouter()


def _draft_response(services: AppContainer, draft: ExpenseDraft, actor: Actor) -> dict:
    run = services.agent_svc.get_run(draft)
    evidence = [{**asdict(e), "needs_review": e.needs_review} for e in draft.evidence]
    if not actor.is_committee:
        evidence = [evidence_for_employee(e) for e in evidence]
    return {**asdict(draft), "evidence": evidence, "run": asdict(run) if run else None}


@router.get("/api/agent/status")
def agent_status(services: Services, actor: SignedIn):
    agent = services.agent_svc
    return {
        "enabled": agent.model is not None,
        "model": agent.model,
        "reads_pages": agent.reads_pages,
        "runs_on": agent.runs_on,
        "max_invoice_usd": agent.limits.max_invoice_usd,
        "max_daily_usd": agent.limits.max_daily_usd,
    }


@router.post("/api/agent/drafts", status_code=201)
def create_agent_draft(file: UploadFile, services: Services, actor: SignedIn):
    raw = file.file.read(MAX_INVOICE_BYTES + 1)
    if len(raw) > MAX_INVOICE_BYTES:
        raise HTTPException(status_code=413, detail="The invoice is larger than 5 MB.")
    draft, _ = services.agent_svc.prepare_draft(file.filename or "invoice.txt", raw, actor)
    return _draft_response(services, draft, actor)


@router.get("/api/agent/drafts")
def list_agent_drafts(services: Services, actor: SignedIn):
    return [_draft_response(services, d, actor) for d in services.agent_svc.list_drafts(actor)]


@router.post("/api/agent/drafts/{draft_id}/confirm", status_code=201)
def confirm_agent_draft(draft_id: str, body: ConfirmDraftRequest, services: Services, actor: SignedIn):
    values = body.model_dump(exclude={"priority", "reviewed_fields"})
    expense = services.agent_svc.confirm(draft_id, actor, values, body.priority, body.reviewed_fields)
    return expense_response(services, expense, actor)


@router.post("/api/agent/drafts/{draft_id}/discard")
def discard_agent_draft(draft_id: str, services: Services, actor: SignedIn):
    return _draft_response(services, services.agent_svc.discard(draft_id, actor), actor)


@router.get("/api/expenses/{expense_id}/invoice")
def source_invoice(expense_id: str, services: Services, actor: SignedIn):
    draft, lines, contradicting = services.agent_svc.source_invoice(expense_id, actor)
    return {
        "filename": draft.filename,
        "text": draft.invoice_text,
        "lines": lines,
        "contradicting_lines": contradicting,
    }
