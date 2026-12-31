"""Authentication, signature check and evidence export ports."""

from __future__ import annotations

from typing import List, Optional, Protocol, Sequence, Tuple

from app.domain.einvoice import EInvoice
from app.domain.models import Actor, AuditEntry, Expense
from app.domain.vouching import OcrTextBox


class AuthenticationError(PermissionError):
    """The credentials are missing, invalid or unknown."""


class IdentityVerifierPort(Protocol):
    """Resolves the actor from the request's credentials (never trusts a name sent by the client)."""

    mode: str

    def verify(self, authorization: str, proof: str, method: str, path: str) -> Actor: ...

    def check_login(self, authorization: str) -> None:
        """Cheap first check, before a body is read. Raises AuthenticationError; `verify` still decides."""
        ...


class InvalidPublicKeyError(ValueError):
    pass


class SignatureServiceUnavailableError(RuntimeError):
    """Signatures cannot be checked right now, so nothing is approved."""


class SignatureVerifierPort(Protocol):
    """Checks approvers' signatures. It cannot create them, and raises when it cannot check."""

    def verify(self, public_key: str, message: bytes, signature_hex: str) -> bool: ...


class DocumentTextPort(Protocol):
    def extract_text(self, filename: str, raw_bytes: bytes) -> Tuple[str, str]:
        """Returns the text and the name of the engine that read it."""
        ...

    def page_images(self, filename: str, raw_bytes: bytes) -> Tuple[bytes, ...]:
        """The pages as JPEG, for a model that looks at them. Empty for plain text."""
        ...


class DocumentBoxesPort(Protocol):
    def extract_with_boxes(self, filename: str, raw_bytes: bytes) -> Tuple[str, List[OcrTextBox], str]:
        """Returns the text, where each piece stands on the page, and the name of the engine."""
        ...


class EInvoicePort(Protocol):
    def read(self, filename: str, raw: bytes) -> Optional[EInvoice]:
        """The invoice stated as data in this file, or None when the file only has pages or text."""
        ...


class EvidenceExporterPort(Protocol):
    """Exports Big-4-ready audit evidence packs."""

    content_type: str
    file_extension: str

    def export(
        self,
        expenses: Sequence[Expense],
        entries: Sequence[AuditEntry],
        integrity_valid: bool,
        root_hash: str,
        mismatched: Sequence[str],
    ) -> Tuple[str, bytes]: ...
