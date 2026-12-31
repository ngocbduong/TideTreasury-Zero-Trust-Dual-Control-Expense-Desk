"""Which HTTP status each expected error becomes. Endpoints let these errors pass through."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.adapters.file_ingestion import FileIngestionError
from app.adapters.ocr_adapter import OcrExtractionError
from app.application.agent_intake import (
    AgentDisabledError,
    AgentRunError,
    DraftNotFoundError,
    DraftReviewError,
    InvoiceNotFoundError,
)
from app.application.services import ExpenseNotFoundError, GovernanceViolationError, IdempotencyConflictError
from app.application.signing_keys import SigningKeyNotFoundError
from app.domain.csv_input import AuditInputError
from app.domain.einvoice import EInvoiceError
from app.domain.models import UnsupportedCurrencyError
from app.ports.repositories import ConcurrencyConflictError
from app.ports.services import AuthenticationError, InvalidPublicKeyError, SignatureServiceUnavailableError

_STATUS = {
    AuditInputError: 400,
    FileIngestionError: 400,
    AuthenticationError: 401,
    ExpenseNotFoundError: 404,
    DraftNotFoundError: 404,
    InvoiceNotFoundError: 404,
    SigningKeyNotFoundError: 404,
    ConcurrencyConflictError: 409,
    IdempotencyConflictError: 409,
    DraftReviewError: 409,
    UnsupportedCurrencyError: 422,
    OcrExtractionError: 422,
    EInvoiceError: 422,
    InvalidPublicKeyError: 422,
    AgentRunError: 502,
    AgentDisabledError: 503,
    SignatureServiceUnavailableError: 503,
}


def _handler(status_code: int):
    def handler(_request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": str(exc)})

    return handler


def _governance_violation(_request, exc: GovernanceViolationError) -> JSONResponse:
    detail = {"code": exc.code, "message": str(exc), "compliance_ref": exc.compliance_ref}
    return JSONResponse(status_code=403, content={"detail": detail})


def _invalid_request(_request, exc: RequestValidationError) -> JSONResponse:
    # Without the sent values: they may not be printable, and an answer need not repeat an account number
    detail = [{"type": e["type"], "loc": e["loc"], "msg": e["msg"]} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})


def _not_text(_request, _exc: UnicodeEncodeError) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": "The request contains characters that are not valid text."})


def add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, _invalid_request)
    app.add_exception_handler(UnicodeEncodeError, _not_text)
    for error, status_code in _STATUS.items():
        app.add_exception_handler(error, _handler(status_code))
    app.add_exception_handler(GovernanceViolationError, _governance_violation)
