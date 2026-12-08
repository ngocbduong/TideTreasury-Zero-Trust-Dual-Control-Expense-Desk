"""Composition Root (Dependency Injection container) & FastAPI HTTP Adapter."""

from __future__ import annotations

import os
from dataclasses import asdict
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field

from app.adapters.auth_tidecloak import (
    AuthenticationError,
    EnclaveUnavailableError,
    LocalIdentityVerifier,
    LocalQuorumEnclave,
)
from app.adapters.exporters import CsvEvidenceExporter, JsonEvidenceExporter
from app.adapters.sqlite_uow import SQLiteUnitOfWork, init_database
from app.application.pipeline import ApprovalPipeline
from app.application.scanner_svc import ErpScannerService
from app.application.services import (
    AuditService,
    DisbursementService,
    ExpenseNotFoundError,
    GovernanceViolationError,
    SubmitExpenseCommand,
)
from app.domain.fraud_rules import FraudScreeningEngine
from app.domain.models import Actor, PolicyConfig, Priority


class SubmitExpenseRequest(BaseModel):
    payee: str = Field(..., min_length=1, max_length=120)
    iban_or_account: str = Field(..., min_length=4, max_length=64)
    amount: float = Field(..., gt=0)
    currency: str = Field(default="USD", min_length=3, max_length=6)
    category: str = Field(default="Operations", max_length=80)
    priority: Priority = Priority.STANDARD
    invoice_ref: str = Field(..., min_length=1, max_length=80)
    purpose: str = Field(default="", max_length=500)


_SAMPLE_SOD_CSV = (
    "user_id,full_name,department,tcode\n"
    "USR_MUELLER,Klaus Mueller,Accounts Payable,XK01\n"
    "USR_MUELLER,Klaus Mueller,Accounts Payable,F110\n"
    "USR_SCHMIDT,Anna Schmidt,Procurement,ME21N\n"
    "USR_SCHMIDT,Anna Schmidt,Procurement,MIRO\n"
    "USR_CLEAN,Hannah Klein,Treasury,FB03"
)

_SAMPLE_JET_CSV = (
    "doc_number,posting_date,user_id,vendor_or_account,amount,currency,entry_type,description\n"
    "BKPF-0001,2026-11-14T22:30:00,USR_MUELLER,VEND-9001,50000.00,EUR,MANUAL,urgent Sonderbuchung year-end\n"
    "BKPF-0002,2026-11-16T09:15:00,USR_SCHMIDT,VEND-SPLIT,3100.00,EUR,MANUAL,Consulting part 1\n"
    "BKPF-0003,2026-11-16T14:40:00,USR_SCHMIDT,VEND-SPLIT,2450.00,EUR,MANUAL,Consulting part 2\n"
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


class AuditSamplingRequest(BaseModel):
    csv_content: str = Field(
        ...,
        min_length=10,
        max_length=2_000_000,
        examples=[_SAMPLE_JET_CSV],
    )
    sample_size: int = Field(default=3, ge=1, le=500)
    seed: int = Field(default=42)


class AppContainer:
    """Wires concrete adapters into application services (single Composition Root)."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        init_database(self.db_path)

        self.config = PolicyConfig()
        self.identity = LocalIdentityVerifier()
        self.enclave = LocalQuorumEnclave()
        self.uow_factory = lambda: SQLiteUnitOfWork(self.db_path)

        self.disbursement_svc = DisbursementService(
            uow_factory=self.uow_factory,
            enclave=self.enclave,
            fraud_engine=FraudScreeningEngine(),
            approval_pipeline=ApprovalPipeline(),
            config=self.config,
        )
        self.audit_svc = AuditService(
            uow_factory=self.uow_factory,
            exporters={
                "json": JsonEvidenceExporter(),
                "csv": CsvEvidenceExporter(),
            },
        )
        self.scanner_svc = ErpScannerService(uow_factory=self.uow_factory)


def create_app(db_path: str | Path | None = None) -> FastAPI:
    resolved_db = db_path or os.environ.get("TIDETREASURY_DB", "tidetreasury.db")
    container = AppContainer(resolved_db)

    app = FastAPI(
        title="TideTreasury v2.0 — Zero-Trust Dual-Control & GRC API",
        version="2.0.0",
    )
    app.state.container = container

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

    bearer_scheme = HTTPBearer(auto_error=False)

    def get_actor(
        creds: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    ) -> Actor:
        try:
            token = creds.credentials if creds else ""
            return container.identity.verify_actor(token)
        except AuthenticationError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc

    @app.get("/api/health")
    def health():
        v = container.audit_svc.verify_integrity()
        return {
            "status": "ok",
            "enclave_circuit": container.enclave.breaker.state,
            "ledger_valid": v.valid,
            "ledger_entries": v.total_entries,
        }

    @app.get("/api/expenses")
    def list_expenses(actor: Actor = Depends(get_actor)):
        return [asdict(e) for e in container.disbursement_svc.list_expenses()]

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
        return asdict(exp)

    @app.post("/api/expenses/{expense_id}/sign")
    def sign_expense(expense_id: str, actor: Actor = Depends(get_actor)):
        try:
            exp = container.disbursement_svc.sign(expense_id, actor)
            return asdict(exp)
        except ExpenseNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except GovernanceViolationError as exc:
            raise HTTPException(
                status_code=403,
                detail={"code": exc.code, "message": str(exc), "compliance_ref": exc.compliance_ref},
            ) from exc
        except EnclaveUnavailableError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/audit/ledger")
    def list_ledger(actor: Actor = Depends(get_actor)):
        return [asdict(a) for a in container.audit_svc.list_ledger()]

    @app.get("/api/audit/verify")
    def verify_ledger(actor: Actor = Depends(get_actor)):
        return asdict(container.audit_svc.verify_integrity())

    @app.get("/api/audit/export")
    def export_evidence(fmt: str = "json", actor: Actor = Depends(get_actor)):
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
    def scan_sap_sod(body: CsvScanRequest, actor: Actor = Depends(get_actor)):
        return asdict(container.scanner_svc.scan_sap_sod(body.csv_content, actor))

    @app.post("/api/scanner/journal-entries")
    def scan_journal_entries(body: JournalScanRequest, actor: Actor = Depends(get_actor)):
        return asdict(container.scanner_svc.scan_journal_entries(body.csv_content, actor))

    @app.post("/api/scanner/audit-sampling")
    def run_audit_sampling(body: AuditSamplingRequest, actor: Actor = Depends(get_actor)):
        return asdict(
            container.scanner_svc.run_audit_statistics(
                body.csv_content, actor, sample_size=body.sample_size, seed=body.seed
            )
        )

    return app


app = create_app()
