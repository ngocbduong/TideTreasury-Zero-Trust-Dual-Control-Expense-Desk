"""Composition Root (Dependency Injection container) & FastAPI HTTP Adapter."""

from __future__ import annotations

import json
import math
import os
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, List, Optional

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, StringConstraints

from app.adapters.auth_tidecloak import (
    AuthenticationError,
    LocalIdentityVerifier,
)
from app.adapters.exporters import CsvEvidenceExporter, JsonEvidenceExporter
from app.adapters.file_ingestion import FileIngestionError, extract_csv_and_hash
from app.adapters.einvoice_xml import XmlEInvoiceReader
from app.adapters.ocr_adapter import LocalOcrAdapter, OcrExtractionError
from app.adapters.signatures import EcdsaSignatureVerifier, SignatureServiceUnavailableError
from app.adapters.tidecloak_identity import TideCloakIdentityVerifier
from app.adapters.sqlite_uow import SQLiteUnitOfWork, init_database
from app.adapters.ollama_llm import OllamaLlm
from app.adapters.rule_based_llm import RuleBasedLlm
from app.application.agent_intake import (
    AgentDisabledError,
    AgentIntakeService,
    AgentRunError,
    DraftNotFoundError,
    DraftReviewError,
    InvoiceNotFoundError,
)
from app.application.cycle_audit_svc import CycleAuditService
from app.application.pipeline import ApprovalPipeline
from app.application.planning_svc import PlanningService
from app.application.scanner_svc import ErpScannerService
from app.application.vouching_svc import VouchingService
from app.application.services import (
    AuditService,
    DisbursementService,
    ExpenseNotFoundError,
    GovernanceViolationError,
    IdempotencyConflictError,
    SubmitExpenseCommand,
)
from app.application.signing_keys import SigningKeyNotFoundError, SigningKeyService
from app.domain.agent import ExpenseDraft
from app.domain.csv_input import AuditInputError
from app.domain.einvoice import EInvoiceError
from app.domain.fraud_rules import FraudScreeningEngine
from app.domain.models import COMMITTEE_ROLES, Actor, Expense, PolicyConfig, Priority, Role, UnsupportedCurrencyError
from app.ports.llm import LlmPort
from app.ports.repositories import ConcurrencyConflictError
from app.ports.services import IdentityVerifierPort, InvalidPublicKeyError

MAX_INVOICE_BYTES = 5 * 1024 * 1024


class SubmitExpenseRequest(BaseModel):
    payee: str = Field(..., min_length=1, max_length=120)
    iban_or_account: str = Field(..., min_length=4, max_length=64)
    amount: float = Field(..., gt=0, allow_inf_nan=False)
    currency: str = Field(default="USD", min_length=3, max_length=6)
    category: str = Field(default="Operations", max_length=80)
    priority: Priority = Priority.STANDARD
    invoice_ref: str = Field(..., min_length=1, max_length=80)
    purpose: str = Field(default="", max_length=500)


class ConfirmDraftRequest(BaseModel):
    payee: str = Field(..., min_length=1, max_length=120)
    iban_or_account: str = Field(..., min_length=4, max_length=64)
    amount: float = Field(..., gt=0, allow_inf_nan=False)
    currency: str = Field(..., min_length=3, max_length=6)
    category: str = Field(..., max_length=80)
    invoice_ref: str = Field(..., min_length=1, max_length=80)
    purpose: str = Field(default="", max_length=500)
    priority: Priority = Priority.STANDARD
    reviewed_fields: List[str] = Field(default_factory=list, max_length=10)


# ECDSA P-256 as Web Crypto returns it: r and s, 32 bytes each
SignatureHex = Annotated[str, StringConstraints(pattern="^[0-9a-f]{128}$")]


class SignExpenseRequest(BaseModel):
    signature: SignatureHex


class EnrolKeyRequest(BaseModel):
    public_key: str = Field(..., min_length=80, max_length=400)
    proof: SignatureHex


class RejectExpenseRequest(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


_SAMPLE_SOD_CSV = (
    "user_id,full_name,department,tcode\n"
    "USR_CARTER,David Carter,Accounts Payable,XK01\n"
    "USR_CARTER,David Carter,Accounts Payable,F110\n"
    "USR_BENNETT,Claire Bennett,Procurement,ME21N\n"
    "USR_BENNETT,Claire Bennett,Procurement,MIRO\n"
    "USR_CLEAN,Hannah Lin,Treasury,FB03"
)

_SAMPLE_JET_CSV = (
    "doc_number,posting_date,user_id,vendor_or_account,amount,currency,entry_type,description\n"
    "BKPF-0001,2026-11-14T22:30:00,USR_CARTER,VEND-9001,50000.00,EUR,MANUAL,urgent override year-end\n"
    "BKPF-0002,2026-11-16T09:15:00,USR_BENNETT,VEND-SPLIT,3100.00,EUR,MANUAL,Consulting part 1\n"
    "BKPF-0003,2026-11-16T14:40:00,USR_BENNETT,VEND-SPLIT,2450.00,EUR,MANUAL,Consulting part 2\n"
    "BKPF-0005,2026-11-17T10:00:00,USR_CLEAN,VEND-1004,8123.45,EUR,AUTO,Regular cloud invoice"
)


class CsvScanRequest(BaseModel):
    csv_content: str = Field(
        ...,
        min_length=10,
        max_length=2_000_000,
        examples=[_SAMPLE_SOD_CSV],
    )


class JournalScanRequest(BaseModel):
    csv_content: str = Field(
        ...,
        min_length=10,
        max_length=2_000_000,
        examples=[_SAMPLE_JET_CSV],
    )
    performance_materiality: float = Field(default=10_000.0, gt=0)
    clearly_trivial: float = Field(default=500.0, ge=0)


class ExpectedPatternRequest(BaseModel):
    pattern_type: str = Field(..., pattern="^(VENDOR_ACCOUNT|USER_ACCOUNT|DOC_RULE)$")
    pattern_value: str = Field(..., min_length=2, max_length=120)
    reason: str = Field(default="Verified recurring business pattern", max_length=300)


class AuditSamplingRequest(BaseModel):
    csv_content: str = Field(
        ...,
        min_length=10,
        max_length=2_000_000,
        examples=[_SAMPLE_JET_CSV],
    )
    sample_size: int = Field(default=3, ge=1, le=500)
    seed: int = Field(default=42)


_SAMPLE_TB_CSV = (
    "account_code,account_name,category,audit_cycle,py_closing,cy_opening,cy_debit,cy_credit,cy_closing\n"
    "1000,Cash and Bank,ASSET,Cash & Bank,420000,420000,1950000,1890000,480000\n"
    "1200,Accounts Receivable,ASSET,Revenue & AR,380000,380000,2600000,2350000,630000\n"
    "1400,Merchandise Inventory,ASSET,Inventory,290000,290000,1500000,1360000,430000\n"
    "2000,Accounts Payable,LIABILITY,Purchases & AP,310000,310000,1400000,1440000,350000\n"
    "4000,Product Revenue,REVENUE,Revenue & AR,2100000,0,50000,2675000,2625000\n"
    "5000,Cost of Goods Sold,COGS,Inventory,1260000,0,1410000,15000,1395000\n"
    "6100,Payroll & Admin OpEx,OPEX,Payroll & OpEx,520000,0,610000,10000,600000"
)


class AnalyticalReviewRequest(BaseModel):
    csv_content: str = Field(
        ...,
        min_length=10,
        max_length=2_000_000,
        examples=[_SAMPLE_TB_CSV],
    )
    benchmark: str = Field(default="revenue", pattern="^(pbt|revenue|total_assets)$")
    pct_threshold: float = Field(default=15.0, ge=1.0, le=100.0)


_SAMPLE_CYCLE_CSV = (
    "doc_number,posting_date,account_code,account_name,audit_cycle,amount,entry_type,counterparty,description,due_date,service_date,po_ref,grn_ref,po_amount,grn_amount,bank_account,unit_cost,nrv,quantity\n"
    "REV-9001,2026-12-30,4000,Product Revenue,Revenue & AR,95000,MANUAL,Nordic Retail Ltd,Year-end enterprise license shipment,,2027-01-03,,,,,,,,\n"
    "AR-1002,2026-06-15,1200,Accounts Receivable,Revenue & AR,48000,AUTO,Alpine Logistics SA,Overdue Q2 invoice,2026-07-15,,,,,,,,,\n"
    "AP-3001,2026-11-20,2000,Accounts Payable,Purchases & AP,62000,AUTO,CloudCore Vendor,Server cluster billing,,,PO-881,GRN-881,50000,50000,,,,\n"
    "AP-3002,2027-01-06,2000,Accounts Payable,Purchases & AP,38000,AUTO,EuroLegal Advisory,Q4 legal audit accrual,,2026-12-20,PO-890,GRN-890,38000,38000,,,,\n"
    "CSH-4001,2026-12-30,1000,Cash and Bank,Cash & Bank,120000,AUTO,Treasury Interbank,Year-end interbank transfer,,,,,,,,,,,\n"
    "INV-5001,2026-12-31,1400,Merchandise Inventory,Inventory,80000,AUTO,Warehouse EU-1,Legacy hardware stock,,,,,,,,160,110,500\n"
    "FA-6001,2026-10-12,1600,Property Plant & Equipment,Fixed Assets,24500,MANUAL,Facility Services,Routine HVAC repair and maintenance,,,,,,,,,,,\n"
    "PAY-7001,2026-12-25,6100,Payroll & Admin OpEx,Payroll & OpEx,6200,PAYROLL,Liam Connor,December salary,,,,,,,EU89370400440532013000,,,\n"
    "PAY-7002,2026-12-25,6100,Payroll & Admin OpEx,Payroll & OpEx,5900,PAYROLL,Ghost Contractor,December salary,,,,,,,EU89370400440532013000,,,\n"
    "GL-8001,2027-01-04,3000,Suspense & Closing,GL Closing,110000,CLOSING,CFO Office,Top-side consolidation override adjustment,,,,,,,,,,,"
)


class CycleAuditRequest(BaseModel):
    csv_content: str = Field(
        ...,
        min_length=10,
        max_length=2_000_000,
        examples=[_SAMPLE_CYCLE_CSV],
    )
    performance_materiality: float = Field(default=10_000.0, gt=0)
    clearly_trivial: float = Field(default=500.0, ge=0)
    fiscal_year_end: str = Field(default="2026-12-31", pattern=r"^\d{4}-\d{2}-\d{2}$")
    selected_cycles: Optional[List[str]] = Field(default=None)


def llm_from_environment() -> Optional[LlmPort]:
    """AGENT_MODE: off (default), baseline (no AI, no network), local (Ollama on this computer) or anthropic."""
    mode = os.environ.get("AGENT_MODE", "off").strip().lower()
    if mode in {"", "off"}:
        return None
    if mode == "baseline":
        return RuleBasedLlm()
    if mode == "local":
        llm = OllamaLlm()
        threading.Thread(target=llm.warm_up, daemon=True).start()
        return llm
    if mode == "anthropic":
        if os.environ.get("ALLOW_CLOUD_AI", "").strip().lower() != "yes":
            raise ValueError(
                "AGENT_MODE=anthropic sends invoice text to a cloud service. Use AGENT_MODE=local, "
                "or set ALLOW_CLOUD_AI=yes as well if the invoices are made up."
            )
        # Imported here so that the app runs without the SDK when the agent is off
        from app.adapters.anthropic_llm import DEFAULT_MODEL, AnthropicLlm

        return AnthropicLlm(os.environ.get("AGENT_MODEL") or DEFAULT_MODEL)
    raise ValueError(f"Unknown AGENT_MODE '{mode}'. Use off, baseline, local or anthropic.")


def identity_from_environment() -> IdentityVerifierPort:
    mode = os.environ.get("AUTH_MODE", "demo")
    if mode == "demo":
        return LocalIdentityVerifier()
    if mode == "tidecloak":
        adapter = os.environ.get("TIDECLOAK_ADAPTER", Path(__file__).parents[3] / "public" / "tidecloak.json")
        return TideCloakIdentityVerifier(adapter, os.environ.get("APP_ORIGIN", "http://localhost:5174"))
    raise ValueError(f"Unknown AUTH_MODE {mode!r}. Use demo or tidecloak.")


class AppContainer:
    """Wires concrete adapters into application services (single Composition Root)."""

    def __init__(self, db_path: str | Path, llm: Optional[LlmPort] = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        init_database(self.db_path)

        self.config = PolicyConfig()
        self.identity = identity_from_environment()
        self.verifier = EcdsaSignatureVerifier()
        self.uow_factory = lambda: SQLiteUnitOfWork(self.db_path)

        self.disbursement_svc = DisbursementService(
            uow_factory=self.uow_factory,
            verifier=self.verifier,
            fraud_engine=FraudScreeningEngine(),
            approval_pipeline=ApprovalPipeline(),
            config=self.config,
        )
        self.signing_key_svc = SigningKeyService(self.uow_factory, self.verifier)
        self.audit_svc = AuditService(
            uow_factory=self.uow_factory,
            exporters={
                "json": JsonEvidenceExporter(),
                "csv": CsvEvidenceExporter(),
            },
        )
        self.scanner_svc = ErpScannerService(uow_factory=self.uow_factory)
        self.planning_svc = PlanningService(uow_factory=self.uow_factory)
        self.cycle_audit_svc = CycleAuditService(uow_factory=self.uow_factory)
        self.vouching_svc = VouchingService(uow_factory=self.uow_factory)
        self.agent_svc = AgentIntakeService(
            uow_factory=self.uow_factory,
            disbursement=self.disbursement_svc,
            documents=LocalOcrAdapter(),
            e_invoices=XmlEInvoiceReader(),
            config=self.config,
            llm=llm,
        )


def create_app(db_path: str | Path | None = None, llm: Optional[LlmPort] = None) -> FastAPI:
    resolved_db = db_path or os.environ.get("TIDETREASURY_DB", "tidetreasury.db")
    container = AppContainer(resolved_db, llm or llm_from_environment())

    app = FastAPI(
        title="TideTreasury v2.0 — Zero-Trust Dual-Control & GRC API",
        version="2.0.0",
        docs_url=None,
    )
    app.state.container = container

    @app.get("/docs", include_in_schema=False)
    def custom_swagger_ui():
        return get_swagger_ui_html(
            openapi_url=app.openapi_url or "/openapi.json",
            title=f"{app.title} — Swagger UI",
            swagger_js_url="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui-bundle.min.js",
            swagger_css_url="https://cdnjs.cloudflare.com/ajax/libs/swagger-ui/5.17.14/swagger-ui.min.css",
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5174", "http://127.0.0.1:5174"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers(request, call_next):
        resp = await call_next(request)
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Cache-Control"] = "no-store"
        return resp

    bearer_scheme = HTTPBearer(auto_error=False)  # adds the login field to /docs

    def get_actor(
        request: Request, _creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme)
    ) -> Actor:
        headers = request.headers
        path = request.scope["raw_path"].decode("ascii").partition("?")[0]
        try:
            return container.identity.verify(
                headers.get("authorization", ""), headers.get("dpop", ""), request.method, path
            )
        except AuthenticationError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    def _require_roles(*roles: Role):
        def dependency(actor: Actor = Depends(get_actor)) -> Actor:
            if actor.role not in roles:
                raise HTTPException(
                    status_code=403,
                    detail={
                        "code": "ROLE_NOT_PERMITTED",
                        "message": f"{actor.name} ({actor.role.value}) is not permitted to use audit functions.",
                        "compliance_ref": "ITGC-UAM / Segregation of Duties",
                    },
                )
            return actor

        return dependency

    # Running and reading audits: committee only. Suppressing findings: independent control functions only.
    audit_actor = _require_roles(*COMMITTEE_ROLES)
    exception_actor = _require_roles(Role.CCO, Role.AUDITOR)

    def _error_handler(status_code: int):
        def handler(_request, exc: Exception) -> JSONResponse:
            return JSONResponse(status_code=status_code, content={"detail": str(exc)})

        return handler

    app.add_exception_handler(AuditInputError, _error_handler(400))
    app.add_exception_handler(UnsupportedCurrencyError, _error_handler(422))
    app.add_exception_handler(ConcurrencyConflictError, _error_handler(409))
    app.add_exception_handler(IdempotencyConflictError, _error_handler(409))
    app.add_exception_handler(ExpenseNotFoundError, _error_handler(404))
    app.add_exception_handler(DraftNotFoundError, _error_handler(404))
    app.add_exception_handler(InvoiceNotFoundError, _error_handler(404))
    app.add_exception_handler(DraftReviewError, _error_handler(409))
    app.add_exception_handler(AgentRunError, _error_handler(502))
    app.add_exception_handler(AgentDisabledError, _error_handler(503))
    app.add_exception_handler(OcrExtractionError, _error_handler(422))
    app.add_exception_handler(EInvoiceError, _error_handler(422))
    app.add_exception_handler(SignatureServiceUnavailableError, _error_handler(503))
    app.add_exception_handler(InvalidPublicKeyError, _error_handler(422))
    app.add_exception_handler(SigningKeyNotFoundError, _error_handler(404))

    @app.exception_handler(GovernanceViolationError)
    def governance_violation(_request, exc: GovernanceViolationError) -> JSONResponse:
        detail = {"code": exc.code, "message": str(exc), "compliance_ref": exc.compliance_ref}
        return JSONResponse(status_code=403, content={"detail": detail})

    @app.get("/api/health")
    def health():
        v = container.audit_svc.verify_integrity()
        return {
            "status": "ok",
            "auth_mode": container.identity.mode,
            "signature_check": container.verifier.breaker.state,
            "ledger_valid": v.valid,
            "ledger_entries": v.total_entries,
        }

    @app.get("/api/me")
    def who_am_i(actor: Actor = Depends(get_actor)):
        return {"id": actor.id, "name": actor.name, "role": actor.role.value}

    def _expense_response(expense: Expense, actor: Actor) -> dict:
        body = {**asdict(expense), "approval": asdict(container.disbursement_svc.approval_view(expense, actor))}
        if not actor.is_committee:
            body["release_token"] = None
        return body

    @app.get("/api/policy/quorum")
    def preview_quorum(
        amount: float = Query(..., gt=0, allow_inf_nan=False),
        currency: str = "USD",
        priority: Priority = Priority.STANDARD,
        actor: Actor = Depends(get_actor),
    ):
        required, seats = container.disbursement_svc.preview_quorum(amount, currency, priority)
        return {"required_quorum": required, "seats": [asdict(s) for s in seats]}

    @app.get("/api/policy/matrix")
    def approval_matrix(actor: Actor = Depends(get_actor)):
        return [asdict(tier) for tier in container.disbursement_svc.approval_matrix()]

    @app.get("/api/expenses")
    def list_expenses(actor: Actor = Depends(get_actor)):
        return [_expense_response(e, actor) for e in container.disbursement_svc.list_expenses(actor)]

    @app.post("/api/expenses", status_code=201)
    def submit_expense(
        body: SubmitExpenseRequest,
        actor: Actor = Depends(get_actor),
        idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    ):
        exp = container.disbursement_svc.submit(
            SubmitExpenseCommand(
                payee=body.payee,
                iban_or_account=body.iban_or_account,
                amount=body.amount,
                currency=body.currency,
                category=body.category,
                priority=body.priority,
                invoice_ref=body.invoice_ref,
                purpose=body.purpose,
                idempotency_key=idempotency_key,
            ),
            actor=actor,
        )
        return _expense_response(exp, actor)

    @app.post("/api/expenses/{expense_id}/sign")
    def sign_expense(expense_id: str, body: Optional[SignExpenseRequest] = None, actor: Actor = Depends(get_actor)):
        signature = body.signature if body else None
        return _expense_response(container.disbursement_svc.sign(expense_id, actor, signature), actor)

    # Public keys are not secret: anyone signed in can check a signature with them
    @app.get("/api/signing-keys")
    def list_signing_keys(actor: Actor = Depends(get_actor)):
        return [asdict(k) for k in container.signing_key_svc.list_keys()]

    @app.post("/api/signing-keys", status_code=201)
    def enrol_signing_key(body: EnrolKeyRequest, actor: Actor = Depends(get_actor)):
        return asdict(container.signing_key_svc.enrol(actor, body.public_key, body.proof))

    @app.post("/api/signing-keys/{key_id}/revoke")
    def revoke_signing_key(key_id: str, actor: Actor = Depends(get_actor)):
        return asdict(container.signing_key_svc.revoke(key_id, actor))

    @app.post("/api/expenses/{expense_id}/reject")
    def reject_expense(expense_id: str, body: RejectExpenseRequest, actor: Actor = Depends(get_actor)):
        return _expense_response(container.disbursement_svc.reject(expense_id, actor, body.reason), actor)

    @app.get("/api/expenses/{expense_id}/invoice")
    def source_invoice(expense_id: str, actor: Actor = Depends(get_actor)):
        draft, lines, contradicting = container.agent_svc.source_invoice(expense_id, actor)
        return {"filename": draft.filename, "text": draft.invoice_text, "lines": lines, "contradicting_lines": contradicting}

    # ── AI invoice agent: prepares drafts, never submits or signs ───────────
    def _draft_response(draft: ExpenseDraft) -> dict:
        run = container.agent_svc.get_run(draft)
        evidence = [{**asdict(e), "needs_review": e.needs_review} for e in draft.evidence]
        return {**asdict(draft), "evidence": evidence, "run": asdict(run) if run else None}

    @app.get("/api/agent/status")
    def agent_status(actor: Actor = Depends(get_actor)):
        limits = container.agent_svc.limits
        return {
            "enabled": container.agent_svc.model is not None,
            "model": container.agent_svc.model,
            "reads_pages": container.agent_svc.reads_pages,
            "runs_on": container.agent_svc.runs_on,
            "max_invoice_usd": limits.max_invoice_usd,
            "max_daily_usd": limits.max_daily_usd,
        }

    # A plain function: the model call blocks, so FastAPI must run it in its thread pool
    @app.post("/api/agent/drafts", status_code=201)
    def create_agent_draft(file: UploadFile = File(...), actor: Actor = Depends(get_actor)):
        raw = file.file.read(MAX_INVOICE_BYTES + 1)
        if len(raw) > MAX_INVOICE_BYTES:
            raise HTTPException(status_code=413, detail="The invoice is larger than 5 MB.")
        draft, _ = container.agent_svc.prepare_draft(file.filename or "invoice.txt", raw, actor)
        return _draft_response(draft)

    @app.get("/api/agent/drafts")
    def list_agent_drafts(actor: Actor = Depends(get_actor)):
        return [_draft_response(d) for d in container.agent_svc.list_drafts(actor)]

    @app.post("/api/agent/drafts/{draft_id}/confirm", status_code=201)
    def confirm_agent_draft(draft_id: str, body: ConfirmDraftRequest, actor: Actor = Depends(get_actor)):
        values = body.model_dump(exclude={"priority", "reviewed_fields"})
        expense = container.agent_svc.confirm(draft_id, actor, values, body.priority, body.reviewed_fields)
        return _expense_response(expense, actor)

    @app.post("/api/agent/drafts/{draft_id}/discard")
    def discard_agent_draft(draft_id: str, actor: Actor = Depends(get_actor)):
        return _draft_response(container.agent_svc.discard(draft_id, actor))

    @app.get("/api/audit/ledger")
    def list_ledger(actor: Actor = Depends(audit_actor)):
        return [asdict(a) for a in container.audit_svc.list_ledger()]

    @app.get("/api/audit/payloads")
    def ledger_payloads(actor: Actor = Depends(audit_actor)):
        return container.audit_svc.ledger_payloads()

    @app.get("/api/audit/verify")
    def verify_ledger(actor: Actor = Depends(audit_actor)):
        return asdict(container.audit_svc.verify_integrity())

    @app.get("/api/audit/export")
    def export_evidence(fmt: str = "json", actor: Actor = Depends(audit_actor)):
        try:
            filename, ctype, content = container.audit_svc.export_evidence_pack(fmt=fmt)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return Response(
            content=content,
            media_type=ctype,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/api/scanner/sap-sod")
    def scan_sap_sod(body: CsvScanRequest, actor: Actor = Depends(audit_actor)):
        return asdict(container.scanner_svc.scan_sap_sod(body.csv_content, actor))

    @app.post("/api/scanner/journal-entries")
    def scan_journal_entries(body: JournalScanRequest, actor: Actor = Depends(audit_actor)):
        return asdict(
            container.scanner_svc.scan_journal_entries(
                body.csv_content,
                actor,
                performance_materiality=body.performance_materiality,
                clearly_trivial=body.clearly_trivial,
            )
        )

    @app.get("/api/scanner/expected-patterns")
    def list_expected_patterns(actor: Actor = Depends(audit_actor)):
        return [asdict(p) for p in container.scanner_svc.list_expected_patterns()]

    @app.post("/api/scanner/expected-patterns")
    def add_expected_pattern(body: ExpectedPatternRequest, actor: Actor = Depends(exception_actor)):
        return asdict(
            container.scanner_svc.add_expected_pattern(
                pattern_type=body.pattern_type,
                pattern_value=body.pattern_value,
                reason=body.reason,
                actor=actor,
            )
        )

    @app.delete("/api/scanner/expected-patterns/{pattern_id}")
    def delete_expected_pattern(pattern_id: str, actor: Actor = Depends(exception_actor)):
        deleted = container.scanner_svc.delete_expected_pattern(pattern_id, actor)
        if not deleted:
            raise HTTPException(status_code=404, detail="Expected pattern not found")
        return {"deleted": True, "pattern_id": pattern_id}

    @app.post("/api/scanner/audit-sampling")
    def run_audit_sampling(body: AuditSamplingRequest, actor: Actor = Depends(audit_actor)):
        return asdict(
            container.scanner_svc.run_audit_statistics(
                body.csv_content, actor, sample_size=body.sample_size, seed=body.seed
            )
        )

    @app.post("/api/planning/analytical-review")
    def run_analytical_review(body: AnalyticalReviewRequest, actor: Actor = Depends(audit_actor)):
        return asdict(
            container.planning_svc.run_analytical_review(
                body.csv_content,
                actor,
                benchmark=body.benchmark,
                pct_threshold=body.pct_threshold,
            )
        )

    @app.post("/api/audit/cycles/analyze")
    def run_cycle_audit(body: CycleAuditRequest, actor: Actor = Depends(audit_actor)):
        return asdict(
            container.cycle_audit_svc.run_cycle_audit(
                body.csv_content,
                actor,
                performance_materiality=body.performance_materiality,
                clearly_trivial=body.clearly_trivial,
                fiscal_year_end=body.fiscal_year_end,
                selected_cycles=body.selected_cycles,
            )
        )

    # ── Streaming Multipart File Upload Endpoints (.csv & .xlsx up to 50 MB) ───
    async def _ingest_upload(file: UploadFile) -> tuple[str, str]:
        raw = await file.read()
        try:
            return extract_csv_and_hash(file.filename or "upload.csv", raw)
        except FileIngestionError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/upload/planning/analytical-review")
    async def upload_analytical_review(
        file: UploadFile = File(...),
        benchmark: str = Form("revenue"),
        pct_threshold: float = Form(15.0),
        actor: Actor = Depends(audit_actor),
    ):
        csv_text, _ = await _ingest_upload(file)
        return asdict(
            container.planning_svc.run_analytical_review(
                csv_text,
                actor,
                benchmark=benchmark,
                pct_threshold=pct_threshold,
            )
        )

    @app.post("/api/upload/audit/cycles/analyze")
    async def upload_cycle_audit(
        file: UploadFile = File(...),
        performance_materiality: float = Form(10_000.0, gt=0),
        clearly_trivial: float = Form(500.0, ge=0),
        fiscal_year_end: str = Form("2026-12-31"),
        selected_cycles: Optional[str] = Form(None),
        actor: Actor = Depends(audit_actor),
    ):
        csv_text, _ = await _ingest_upload(file)
        cycles = [c.strip() for c in selected_cycles.split("|") if c.strip()] if selected_cycles else None
        return asdict(
            container.cycle_audit_svc.run_cycle_audit(
                csv_text,
                actor,
                performance_materiality=performance_materiality,
                clearly_trivial=clearly_trivial,
                fiscal_year_end=fiscal_year_end,
                selected_cycles=cycles,
            )
        )

    @app.post("/api/upload/scanner/journal-entries")
    async def upload_journal_entries(
        file: UploadFile = File(...),
        performance_materiality: float = Form(10_000.0, gt=0),
        clearly_trivial: float = Form(500.0, ge=0),
        sample_size: int = Form(5),
        seed: int = Form(42),
        actor: Actor = Depends(audit_actor),
    ):
        csv_text, raw_sha = await _ingest_upload(file)
        jet = container.scanner_svc.scan_journal_entries(
            csv_text,
            actor,
            performance_materiality=performance_materiality,
            clearly_trivial=clearly_trivial,
        )
        mus = container.scanner_svc.run_audit_statistics(
            csv_text,
            actor,
            sample_size=sample_size,
            seed=seed,
        )
        return {
            "filename": file.filename,
            "raw_file_sha256": raw_sha,
            "jet_report": asdict(jet),
            "sampling_report": asdict(mus),
        }

    @app.post("/api/upload/scanner/sap-sod")
    async def upload_sap_sod(
        file: UploadFile = File(...),
        actor: Actor = Depends(audit_actor),
    ):
        csv_text, _ = await _ingest_upload(file)
        return asdict(container.scanner_svc.scan_sap_sod(csv_text, actor))

    @app.post("/api/vouching/verify")
    async def vouch_supporting_document(
        expected_doc_number: str = Form(...),
        expected_amount: float = Form(...),
        expected_date: Optional[str] = Form(None),
        expected_iban: Optional[str] = Form(None),
        ocr_text_override: Optional[str] = Form(None),
        file: Optional[UploadFile] = File(None),
        actor: Actor = Depends(audit_actor),
    ):
        raw_bytes = await file.read() if file is not None else b""
        filename = (file.filename if file is not None else "inline_invoice.txt") or "inline_invoice.txt"
        if not raw_bytes and not (ocr_text_override and ocr_text_override.strip()):
            raise HTTPException(status_code=400, detail="Provide either an uploaded file or ocr_text_override.")
        try:
            report = container.vouching_svc.vouch_document(
                filename=filename,
                raw_bytes=raw_bytes,
                actor=actor,
                expected_doc_number=expected_doc_number,
                expected_amount=expected_amount,
                expected_date=expected_date,
                expected_iban=expected_iban,
                ocr_text_override=ocr_text_override,
            )
            return asdict(report)
        except OcrExtractionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    @app.post("/api/vouching/batch")
    async def vouch_batch_documents(
        mus_samples_json: str = Form(...),
        files: List[UploadFile] = File(...),
        actor: Actor = Depends(audit_actor),
    ):
        try:
            samples = json.loads(mus_samples_json)
            if not isinstance(samples, list) or not samples:
                raise ValueError("mus_samples_json must be a non-empty JSON array.")
            for sample in samples:
                if not isinstance(sample, dict) or not sample.get("doc_number"):
                    raise ValueError("each sample must be an object with a doc_number.")
                if not math.isfinite(float(sample.get("amount") or 0.0)):
                    raise ValueError("sample amount must be a finite number.")
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid mus_samples_json: {exc}") from exc

        docs = []
        for f in files:
            raw = await f.read()
            docs.append((f.filename or "invoice.txt", raw))
        try:
            summary = container.vouching_svc.vouch_batch(samples=samples, documents=docs, actor=actor)
            return asdict(summary)
        except OcrExtractionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    return app


app = create_app()
