"""Chooses the adapters from the environment and wires them into the services."""

from __future__ import annotations

import logging
import os
import threading
from pathlib import Path
from typing import Optional

from app.adapters.demo_identity import LocalIdentityVerifier
from app.adapters.einvoice_xml import XmlEInvoiceReader
from app.adapters.exporters import CsvEvidenceExporter, JsonEvidenceExporter
from app.adapters.ledger_anchor import AnchorFile
from app.adapters.ocr_adapter import LocalOcrAdapter
from app.adapters.ollama_llm import OllamaLlm
from app.adapters.rule_based_llm import RuleBasedLlm
from app.adapters.signatures import HybridSignatureVerifier
from app.adapters.sqlite_uow import SQLiteUnitOfWork, default_anchor_path, init_database
from app.adapters.tidecloak_identity import TideCloakIdentityVerifier
from app.application.agent_intake import AgentIntakeService
from app.application.cycle_audit_svc import CycleAuditService
from app.application.pipeline import ApprovalPipeline
from app.application.planning_svc import PlanningService
from app.application.refusals import RefusalLog
from app.application.scanner_svc import ErpScannerService
from app.application.services import AuditService, DisbursementService
from app.application.signing_keys import SigningKeyService
from app.application.vouching_svc import VouchingService
from app.domain.fraud_rules import FraudScreeningEngine
from app.domain.models import PolicyConfig
from app.ports.llm import LlmPort
from app.ports.services import IdentityVerifierPort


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
    """AUTH_MODE has no default: the demo tokens are public, so a forgotten setting must not let anyone in."""
    mode = os.environ.get("AUTH_MODE", "").strip().lower()
    if not mode:
        raise ValueError(
            "AUTH_MODE is not set. Use AUTH_MODE=tidecloak for real sign-in, or AUTH_MODE=demo on your own computer: "
            "its tokens are public, so anyone who can reach the app can sign in as the CEO."
        )
    if mode == "demo":
        return LocalIdentityVerifier()
    if mode == "tidecloak":
        adapter = os.environ.get("TIDECLOAK_ADAPTER", Path(__file__).parents[2] / "public" / "tidecloak.json")
        return TideCloakIdentityVerifier(adapter, os.environ.get("APP_ORIGIN", "http://localhost:5174"))
    raise ValueError(f"Unknown AUTH_MODE {mode!r}. Use demo or tidecloak.")


class AppContainer:
    """The composition root: the only place that joins services with adapters."""

    def __init__(self, db_path: str | Path, llm: Optional[LlmPort] = None) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        init_database(self.db_path)

        self.config = PolicyConfig()
        self.identity = identity_from_environment()
        self.verifier = HybridSignatureVerifier()
        documents = LocalOcrAdapter()
        self.anchor = AnchorFile(os.environ.get("LEDGER_ANCHOR") or default_anchor_path(self.db_path))
        self.uow_factory = lambda: SQLiteUnitOfWork(self.db_path, self.anchor)
        self._start_anchor()
        refusals = RefusalLog()

        self.disbursement_svc = DisbursementService(
            uow_factory=self.uow_factory,
            verifier=self.verifier,
            fraud_engine=FraudScreeningEngine(),
            approval_pipeline=ApprovalPipeline(),
            config=self.config,
            refusals=refusals,
        )
        self.signing_key_svc = SigningKeyService(self.uow_factory, self.verifier, refusals)
        self.audit_svc = AuditService(
            uow_factory=self.uow_factory,
            verifier=self.verifier,
            exporters={
                "json": JsonEvidenceExporter(),
                "csv": CsvEvidenceExporter(),
            },
        )
        self.scanner_svc = ErpScannerService(uow_factory=self.uow_factory)
        self.planning_svc = PlanningService(uow_factory=self.uow_factory)
        self.cycle_audit_svc = CycleAuditService(uow_factory=self.uow_factory)
        self.vouching_svc = VouchingService(self.uow_factory, documents)
        self.agent_svc = AgentIntakeService(
            uow_factory=self.uow_factory,
            disbursement=self.disbursement_svc,
            documents=documents,
            e_invoices=XmlEInvoiceReader(),
            config=self.config,
            llm=llm,
        )

    def _start_anchor(self) -> None:
        """A database without an anchor file is new, comes from an older version, or lost the file. Only the log
        can tell these apart later, so it gets an entry unless it is empty."""
        if self.anchor.exists():
            return
        self.anchor.create()
        with self.uow_factory() as uow:
            entries = uow.audit_ledger.list_all()
            if not entries:
                return
            uow.audit_ledger.append(
                actor_id="system",
                actor_name="System",
                action="LEDGER_ANCHOR_CREATED",
                expense_id=None,
                details=f"No anchor file was found, so deleted entries before this one cannot be noticed. The log had {len(entries)} entries.",
                verified=False,
            )
            uow.commit()
        logging.getLogger("uvicorn.error").warning("New anchor file %s for a log with %d entries.", self.anchor.path, len(entries))
