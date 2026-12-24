"""Streaming File Ingestion Adapter for Large ERP Extracts (.csv and .xlsx).

Supports multi-megabyte General Ledger, Trial Balance, and SAP exports without JSON payload limits.
Computes cryptographic SHA-256 digest of the exact raw uploaded bytes for immutable audit evidence.
"""

from __future__ import annotations

import csv
import hashlib
import io
from pathlib import Path
from typing import Tuple

MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB safety cap
ALLOWED_EXTENSIONS = {".csv", ".xlsx"}


class FileIngestionError(ValueError):
    """Raised when an uploaded audit file is invalid, unsupported, or exceeds safety limits."""


def _xlsx_bytes_to_csv(raw_bytes: bytes) -> str:
    try:
        import openpyxl  # type: ignore
    except ImportError as exc:
        raise FileIngestionError(
            "Excel (.xlsx) ingestion requires openpyxl. Install openpyxl or upload a .csv export."
        ) from exc

    try:
        wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl leaks zip/XML/KeyError types for malformed files
        raise FileIngestionError("File is not a readable Excel (.xlsx) workbook.") from exc
    try:
        ws = wb.active
        buf = io.StringIO()
        writer = csv.writer(buf)
        row_count = 0
        for row in ws.iter_rows(values_only=True):
            if row is None or all(cell is None or str(cell).strip() == "" for cell in row):
                continue
            writer.writerow(["" if cell is None else str(cell) for cell in row])
            row_count += 1
        if row_count < 2:
            raise FileIngestionError("Excel workbook contains fewer than 2 non-empty rows.")
        return buf.getvalue()
    finally:
        wb.close()


def extract_csv_and_hash(filename: str, raw_bytes: bytes) -> Tuple[str, str]:
    """Validates uploaded file bytes, computes raw SHA-256, and returns (csv_text, raw_sha256)."""
    if not raw_bytes:
        raise FileIngestionError("Uploaded file is empty.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise FileIngestionError(f"File exceeds maximum allowed size ({MAX_UPLOAD_BYTES // (1024 * 1024)} MB).")

    ext = Path(filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise FileIngestionError(
            f"Unsupported file format '{ext or 'unknown'}'. Allowed formats: .csv, .xlsx"
        )

    raw_sha256 = hashlib.sha256(raw_bytes).hexdigest()

    if ext == ".xlsx":
        return _xlsx_bytes_to_csv(raw_bytes), raw_sha256

    # CSV decoding with UTF-8-BOM primary and Latin-1 fallback for legacy ERP exports
    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("latin-1")

    if len(text.strip()) < 10:
        raise FileIngestionError("CSV file contains insufficient data.")
    return text, raw_sha256
