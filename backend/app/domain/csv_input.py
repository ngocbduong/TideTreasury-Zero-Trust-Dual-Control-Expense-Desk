"""Strict CSV reading shared by all audit parsers: bad evidence is rejected, never silently defaulted."""

from __future__ import annotations

import csv
import io
import math
from typing import Dict, List, Sequence


class AuditInputError(ValueError):
    """Raised when uploaded audit data or parameters cannot be trusted as evidence."""


# Far above any booking. Larger numbers could add up to infinity, which JSON cannot hold
MAX_NUMBER = 1e15


def read_csv_rows(csv_text: str, required_columns: Sequence[str], key_column: str) -> List[Dict[str, str]]:
    """Returns rows having a `key_column` value; rejects missing columns and files without usable rows."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    missing = [c for c in required_columns if c not in (reader.fieldnames or [])]
    if missing:
        raise AuditInputError(f"CSV is missing required column(s): {', '.join(missing)}.")
    rows = [r for r in reader if r.get(key_column)]
    if not rows:
        raise AuditInputError("CSV contains no usable data rows.")
    return rows


def parse_amount(row: Dict[str, str], column: str, row_id: str) -> float:
    """Parses a finite number; an empty cell is 0.0."""
    raw = (row.get(column) or "").strip()
    if not raw:
        return 0.0
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not abs(value) <= MAX_NUMBER:  # also true for NaN
        raise AuditInputError(f"Row '{row_id}': column '{column}' is not a valid number ('{raw[:40]}').")
    return value
