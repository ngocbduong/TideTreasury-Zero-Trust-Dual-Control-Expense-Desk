"""SQLite Append-Only Repository & Unit of Work Adapter (DB-level immutability triggers)."""

from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.adapters.ledger_anchor import AnchorFile
from app.domain.agent import AgentRun, DraftStatus, EvidenceStatus, ExpenseDraft, FieldEvidence
from app.domain.erp_scanner import ExpectedPattern
from app.domain.ledger import GENESIS_HASH, LedgerAnchor, compute_entry_hash
from app.domain.models import (
    AuditEntry,
    Expense,
    ExpenseStatus,
    Priority,
    RiskFlag,
    Role,
    SignatureRecord,
)
from app.domain.signing import SigningKey
from app.ports.repositories import ConcurrencyConflictError

LOCK_WAIT_SECONDS = 10.0
# JSON has no infinity (RFC 8259). An entry cannot be deleted again, so it must be readable for everyone
ALLOW_NON_FINITE = False

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS expenses (
    id TEXT PRIMARY KEY,
    payee TEXT NOT NULL,
    iban_or_account TEXT NOT NULL,
    amount REAL NOT NULL CHECK (amount > 0),
    currency TEXT NOT NULL,
    category TEXT NOT NULL,
    priority TEXT NOT NULL,
    invoice_ref TEXT NOT NULL,
    purpose TEXT NOT NULL,
    requester_id TEXT NOT NULL,
    requester_name TEXT NOT NULL,
    digest_hash TEXT NOT NULL,
    required_quorum INTEGER NOT NULL,
    status TEXT NOT NULL,
    signatures_json TEXT NOT NULL,
    risk_flags_json TEXT NOT NULL,
    release_token TEXT,
    idempotency_key TEXT UNIQUE,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    prepared_by TEXT,
    invoice_sha256 TEXT,
    rejected_by TEXT,
    rejection_reason TEXT
);

CREATE INDEX IF NOT EXISTS idx_expenses_iban_created
    ON expenses (iban_or_account, created_at);

CREATE TABLE IF NOT EXISTS audit_ledger (
    seq_id INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    actor_name TEXT NOT NULL,
    action TEXT NOT NULL,
    expense_id TEXT,
    details TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL,
    verified INTEGER NOT NULL DEFAULT 1,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

-- Defense-in-depth (Immutable Trail): forbid UPDATE and DELETE on audit_ledger at the database level
CREATE TRIGGER IF NOT EXISTS trg_audit_ledger_no_update
BEFORE UPDATE ON audit_ledger
BEGIN
    SELECT RAISE(ABORT, 'Immutability Violation: audit_ledger is append-only (UPDATE forbidden)');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_ledger_no_delete
BEFORE DELETE ON audit_ledger
BEGIN
    SELECT RAISE(ABORT, 'Immutability Violation: audit_ledger is append-only (DELETE forbidden)');
END;

CREATE TABLE IF NOT EXISTS expected_patterns (
    id TEXT PRIMARY KEY,
    pattern_type TEXT NOT NULL,
    pattern_value TEXT NOT NULL,
    reason TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(pattern_type, pattern_value)
);

-- Drafts and traces hold invoice text, so unlike the ledger they can be deleted
CREATE TABLE IF NOT EXISTS expense_drafts (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    body_json TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_drafts_owner ON expense_drafts (owner_id, created_at);

CREATE TABLE IF NOT EXISTS signing_keys (
    id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    actor_name TEXT NOT NULL,
    public_key TEXT NOT NULL,
    created_at TEXT NOT NULL,
    revoked_at TEXT,
    revoked_by TEXT
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_one_active_key ON signing_keys (actor_id) WHERE revoked_at IS NULL;

CREATE TABLE IF NOT EXISTS agent_runs (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    body_json TEXT NOT NULL
);
"""


def default_anchor_path(db_path: str | Path) -> Path:
    return Path(f"{db_path}.anchor")


def init_database(db_path: str | Path) -> None:
    conn = sqlite3.connect(str(db_path))
    try:
        conn.executescript(_SCHEMA_SQL)
        # Databases created before these columns existed
        present = {row[1] for row in conn.execute("PRAGMA table_info(expenses)")}
        for column in ("prepared_by", "invoice_sha256", "rejected_by", "rejection_reason"):
            if column not in present:
                conn.execute(f"ALTER TABLE expenses ADD COLUMN {column} TEXT")
        conn.commit()
    finally:
        conn.close()


def _row_to_expense(row: sqlite3.Row) -> Expense:
    sigs = [
        SignatureRecord(
            signer_id=s["signer_id"],
            signer_name=s["signer_name"],
            signer_role=Role(s["signer_role"]),
            key_id=s["key_id"],
            signature_hex=s["signature_hex"],
            signed_at=s["signed_at"],
            algorithm=s.get("algorithm", "SIMULATED"),
            log_seq=s.get("log_seq"),
            log_hash=s.get("log_hash"),
        )
        for s in json.loads(row["signatures_json"])
    ]
    flags = [
        RiskFlag(
            rule_id=f["rule_id"],
            severity=f["severity"],
            message=f["message"],
            compliance_ref=f["compliance_ref"],
        )
        for f in json.loads(row["risk_flags_json"])
    ]
    return Expense(
        id=row["id"],
        payee=row["payee"],
        iban_or_account=row["iban_or_account"],
        amount=row["amount"],
        currency=row["currency"],
        category=row["category"],
        priority=Priority(row["priority"]),
        invoice_ref=row["invoice_ref"],
        purpose=row["purpose"],
        requester_id=row["requester_id"],
        requester_name=row["requester_name"],
        digest_hash=row["digest_hash"],
        required_quorum=row["required_quorum"],
        status=ExpenseStatus(row["status"]),
        signatures=sigs,
        risk_flags=flags,
        release_token=row["release_token"],
        idempotency_key=row["idempotency_key"],
        version=row["version"],
        created_at=row["created_at"],
        prepared_by=row["prepared_by"],
        invoice_sha256=row["invoice_sha256"],
        rejected_by=row["rejected_by"],
        rejection_reason=row["rejection_reason"],
    )


class _SQLiteExpenseRepo:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def get_by_id(self, expense_id: str) -> Optional[Expense]:
        cur = self._conn.execute("SELECT * FROM expenses WHERE id = ?", (expense_id,))
        row = cur.fetchone()
        return _row_to_expense(row) if row else None

    def get_by_idempotency_key(self, key: str) -> Optional[Expense]:
        cur = self._conn.execute("SELECT * FROM expenses WHERE idempotency_key = ?", (key,))
        row = cur.fetchone()
        return _row_to_expense(row) if row else None

    def list_all(self) -> List[Expense]:
        cur = self._conn.execute("SELECT * FROM expenses ORDER BY created_at DESC")
        return [_row_to_expense(r) for r in cur.fetchall()]

    def save(self, expense: Expense) -> None:
        sigs_json = json.dumps([
            {
                "signer_id": s.signer_id,
                "signer_name": s.signer_name,
                "signer_role": s.signer_role.value,
                "key_id": s.key_id,
                "signature_hex": s.signature_hex,
                "signed_at": s.signed_at,
                "algorithm": s.algorithm,
                "log_seq": s.log_seq,
                "log_hash": s.log_hash,
            }
            for s in expense.signatures
        ])
        flags_json = json.dumps([
            {
                "rule_id": f.rule_id,
                "severity": f.severity,
                "message": f.message,
                "compliance_ref": f.compliance_ref,
            }
            for f in expense.risk_flags
        ])
        cur = self._conn.execute(
            """
            INSERT INTO expenses (
                id, payee, iban_or_account, amount, currency, category, priority,
                invoice_ref, purpose, requester_id, requester_name, digest_hash,
                required_quorum, status, signatures_json, risk_flags_json,
                release_token, idempotency_key, version, created_at,
                prepared_by, invoice_sha256, rejected_by, rejection_reason
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                status = excluded.status,
                signatures_json = excluded.signatures_json,
                risk_flags_json = excluded.risk_flags_json,
                release_token = excluded.release_token,
                required_quorum = excluded.required_quorum,
                rejected_by = excluded.rejected_by,
                rejection_reason = excluded.rejection_reason,
                version = excluded.version
            WHERE expenses.version = excluded.version - 1
            """,
            (
                expense.id, expense.payee, expense.iban_or_account, expense.amount,
                expense.currency, expense.category, expense.priority.value,
                expense.invoice_ref, expense.purpose, expense.requester_id,
                expense.requester_name, expense.digest_hash, expense.required_quorum,
                expense.status.value, sigs_json, flags_json, expense.release_token,
                expense.idempotency_key, expense.version, expense.created_at,
                expense.prepared_by, expense.invoice_sha256, expense.rejected_by, expense.rejection_reason,
            ),
        )
        if cur.rowcount == 0:
            raise ConcurrencyConflictError(
                f"Expense {expense.id} was modified by someone else. Reload it and try again."
            )


class _SQLiteAuditLedgerRepo:
    def __init__(self, conn: sqlite3.Connection, anchor: AnchorFile) -> None:
        self._conn = conn
        self._anchor = anchor
        self.unanchored: Optional[LedgerAnchor] = None

    def anchor(self) -> LedgerAnchor:
        return self._anchor.read()

    def contains(self, noted: LedgerAnchor) -> bool:
        """Without this check, new entries would take the numbers of deleted ones and hide the gap again."""
        row = self._conn.execute("SELECT entry_hash FROM audit_ledger WHERE seq_id = ?", (noted.seq_id,)).fetchone()
        return noted.seq_id == 0 or (row is not None and row["entry_hash"] == noted.entry_hash)

    def append(
        self,
        *,
        actor_id: str,
        actor_name: str,
        action: str,
        expense_id: Optional[str],
        details: str,
        verified: bool = True,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> AuditEntry:
        cur = self._conn.execute("SELECT seq_id, entry_hash FROM audit_ledger ORDER BY seq_id DESC LIMIT 1")
        last = cur.fetchone()
        next_seq = (last["seq_id"] + 1) if last else 1
        prev_hash = last["entry_hash"] if last else GENESIS_HASH
        ts = datetime.now(timezone.utc).isoformat()
        meta = metadata or {}
        metadata_json = json.dumps(meta, sort_keys=True, allow_nan=ALLOW_NON_FINITE)
        entry_hash = compute_entry_hash(
            seq_id=next_seq,
            timestamp=ts,
            actor_id=actor_id,
            action=action,
            expense_id=expense_id,
            details=details,
            prev_hash=prev_hash,
            actor_name=actor_name,
            verified=verified,
            metadata=meta,
        )
        self._conn.execute(
            """
            INSERT INTO audit_ledger (
                seq_id, timestamp, actor_id, actor_name, action, expense_id,
                details, prev_hash, entry_hash, verified, metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                next_seq, ts, actor_id, actor_name, action, expense_id,
                details, prev_hash, entry_hash, 1 if verified else 0, metadata_json,
            ),
        )
        self.unanchored = LedgerAnchor(next_seq, entry_hash)
        return AuditEntry(
            seq_id=next_seq,
            timestamp=ts,
            actor_id=actor_id,
            actor_name=actor_name,
            action=action,
            expense_id=expense_id,
            details=details,
            prev_hash=prev_hash,
            entry_hash=entry_hash,
            verified=verified,
            metadata=meta,
        )

    def list_all(self) -> List[AuditEntry]:
        cur = self._conn.execute("SELECT * FROM audit_ledger ORDER BY seq_id ASC")
        return [
            AuditEntry(
                seq_id=r["seq_id"],
                timestamp=r["timestamp"],
                actor_id=r["actor_id"],
                actor_name=r["actor_name"],
                action=r["action"],
                expense_id=r["expense_id"],
                details=r["details"],
                prev_hash=r["prev_hash"],
                entry_hash=r["entry_hash"],
                verified=bool(r["verified"]),
                metadata=json.loads(r["metadata_json"] or "{}"),
            )
            for r in cur.fetchall()
        ]


class _SQLiteExpectedPatternRepo:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def add(self, *, pattern_type: str, pattern_value: str, reason: str, created_by: str) -> ExpectedPattern:
        ptype = pattern_type.strip().upper()
        pval = pattern_value.strip().upper()
        cur = self._conn.execute(
            "SELECT * FROM expected_patterns WHERE pattern_type = ? AND pattern_value = ?",
            (ptype, pval),
        )
        existing = cur.fetchone()
        if existing:
            return ExpectedPattern(
                id=existing["id"],
                pattern_type=existing["pattern_type"],
                pattern_value=existing["pattern_value"],
                reason=existing["reason"],
                created_by=existing["created_by"],
                created_at=existing["created_at"],
            )
        pid = f"PAT-{uuid.uuid4().hex[:8].upper()}"
        ts = datetime.now(timezone.utc).isoformat()
        self._conn.execute(
            """
            INSERT INTO expected_patterns (id, pattern_type, pattern_value, reason, created_by, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (pid, ptype, pval, reason.strip(), created_by, ts),
        )
        return ExpectedPattern(
            id=pid,
            pattern_type=ptype,
            pattern_value=pval,
            reason=reason.strip(),
            created_by=created_by,
            created_at=ts,
        )

    def list_all(self) -> List[ExpectedPattern]:
        cur = self._conn.execute("SELECT * FROM expected_patterns ORDER BY created_at DESC")
        return [
            ExpectedPattern(
                id=r["id"],
                pattern_type=r["pattern_type"],
                pattern_value=r["pattern_value"],
                reason=r["reason"],
                created_by=r["created_by"],
                created_at=r["created_at"],
            )
            for r in cur.fetchall()
        ]

    def delete(self, pattern_id: str) -> bool:
        cur = self._conn.execute("DELETE FROM expected_patterns WHERE id = ?", (pattern_id,))
        return cur.rowcount > 0


class _SQLiteAgentRepo:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def _save(self, table: str, item: ExpenseDraft | AgentRun) -> None:
        self._conn.execute(
            f"INSERT INTO {table} (id, owner_id, created_at, body_json) VALUES (?, ?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET body_json = excluded.body_json",
            (item.id, item.owner_id, item.created_at, json.dumps(asdict(item))),
        )

    def save_draft(self, draft: ExpenseDraft) -> None:
        self._save("expense_drafts", draft)

    def save_run(self, run: AgentRun) -> None:
        self._save("agent_runs", run)

    def get_draft(self, draft_id: str) -> Optional[ExpenseDraft]:
        row = self._conn.execute("SELECT body_json FROM expense_drafts WHERE id = ?", (draft_id,)).fetchone()
        return self._to_draft(row) if row else None

    def list_drafts(self, owner_id: str) -> List[ExpenseDraft]:
        rows = self._conn.execute(
            "SELECT body_json FROM expense_drafts WHERE owner_id = ? ORDER BY created_at DESC", (owner_id,)
        )
        return [self._to_draft(row) for row in rows.fetchall()]

    def get_run(self, run_id: str) -> Optional[AgentRun]:
        row = self._conn.execute("SELECT body_json FROM agent_runs WHERE id = ?", (run_id,)).fetchone()
        return AgentRun(**json.loads(row["body_json"])) if row else None

    @staticmethod
    def _to_draft(row: sqlite3.Row) -> ExpenseDraft:
        body = json.loads(row["body_json"])
        body["status"] = DraftStatus(body["status"])
        body["evidence"] = [
            FieldEvidence(**{**item, "status": EvidenceStatus(item["status"])}) for item in body["evidence"]
        ]
        return ExpenseDraft(**body)


class _SQLiteSigningKeyRepo:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def add(self, key: SigningKey) -> None:
        self._conn.execute(
            "INSERT INTO signing_keys (id, actor_id, actor_name, public_key, created_at) VALUES (?, ?, ?, ?, ?)",
            (key.id, key.actor_id, key.actor_name, key.public_key, key.created_at),
        )

    def list_all(self) -> List[SigningKey]:
        rows = self._conn.execute("SELECT * FROM signing_keys ORDER BY created_at")
        return [SigningKey(**dict(row)) for row in rows.fetchall()]

    def active_for(self, actor_id: str) -> Optional[SigningKey]:
        return next((k for k in self.list_all() if k.actor_id == actor_id and k.revoked_at is None), None)

    def mark_revoked(self, key: SigningKey) -> None:
        self._conn.execute(
            "UPDATE signing_keys SET revoked_at = ?, revoked_by = ? WHERE id = ?", (key.revoked_at, key.revoked_by, key.id)
        )


class SQLiteUnitOfWork:
    """One transaction: everything inside is saved together, or nothing is.

    It takes the write lock at the start, not at the first write. Decisions here are made from what was
    read (is this invoice a duplicate, who has signed, what is the last ledger entry), and that must
    still be true when the result is saved. Keep slow work such as OCR outside.
    """

    def __init__(self, db_path: str | Path, anchor: Optional[AnchorFile] = None) -> None:
        self._db_path = str(db_path)
        self._anchor = anchor or AnchorFile(default_anchor_path(db_path))
        self._conn: Optional[sqlite3.Connection] = None

    def __enter__(self) -> "SQLiteUnitOfWork":
        self._conn = sqlite3.connect(self._db_path, timeout=LOCK_WAIT_SECONDS, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        try:
            self._conn.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError:
            self._conn.close()
            raise
        repo = _SQLiteExpenseRepo(self._conn)
        self.expenses_read = repo
        self.expenses_write = repo
        self.audit_ledger = _SQLiteAuditLedgerRepo(self._conn, self._anchor)
        self.expected_patterns = _SQLiteExpectedPatternRepo(self._conn)
        self.agent = _SQLiteAgentRepo(self._conn)
        self.signing_keys = _SQLiteSigningKeyRepo(self._conn)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._conn is not None:
            if exc_type is not None:
                self._conn.rollback()
            self._conn.close()
            self._conn = None

    def commit(self) -> None:
        if self._conn is None:
            return
        newest = self.audit_ledger.unanchored
        # A missing file, or a note that no longer fits, stays as it is and shows in every check of the log
        if newest is None or not self.audit_ledger.contains(self._anchor.read()):
            self._conn.commit()
            return
        # Opened first, so that nothing is saved if the note cannot be written. Written last: a note about an
        # entry that was never saved would look like a deleted entry
        with self._anchor.open() as file:
            self._conn.commit()
            self._anchor.write(file, newest)
        self.audit_ledger.unanchored = None

    def rollback(self) -> None:
        if self._conn is not None:
            self._conn.rollback()
