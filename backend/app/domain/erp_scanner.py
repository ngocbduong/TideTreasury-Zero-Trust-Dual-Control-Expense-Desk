"""Detective GRC Layer: SAP/ERP Audit Data Analytics & SoD Scanner (Strategy Pattern, pure Python)."""

from __future__ import annotations

import csv
import io
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Protocol, Sequence, Set, Tuple


@dataclass(frozen=True)
class SapUserRoleRow:
    user_id: str
    full_name: str
    department: str
    tcode: str


@dataclass(frozen=True)
class JournalEntryRow:
    doc_number: str
    posting_date: str  # ISO datetime e.g. 2026-11-14T22:15:00
    user_id: str
    vendor_or_account: str
    amount: float
    currency: str
    entry_type: str  # MANUAL or AUTO
    description: str


@dataclass(frozen=True)
class AuditFinding:
    rule_id: str
    severity: str  # LOW, MEDIUM, HIGH, CRITICAL
    target_id: str
    summary: str
    compliance_ref: str
    details: Dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class ScanReport:
    scan_type: str
    records_analyzed: int
    findings_count: int
    critical_count: int
    high_count: int
    input_sha256: str
    findings: List[AuditFinding]


# Classic SAP GRC Segregation of Duties conflict matrix (T-Code pairs)
DEFAULT_SAP_SOD_MATRIX: Tuple[Tuple[str, str, str, str], ...] = (
    ("XK01", "F110", "CRITICAL", "Create Vendor Master (XK01) + Automatic Payment Run (F110)"),
    ("FK01", "F-53", "CRITICAL", "Create Vendor Accounting (FK01) + Post Outgoing Payment (F-53)"),
    ("ME21N", "MIRO", "HIGH", "Create Purchase Order (ME21N) + Enter Incoming Invoice (MIRO)"),
    ("ME21N", "MIGO", "HIGH", "Create Purchase Order (ME21N) + Post Goods Receipt (MIGO)"),
    ("FB50", "FB02", "HIGH", "Post G/L Document (FB50) + Change Accounting Document (FB02)"),
    ("SU01", "F110", "CRITICAL", "User Maintenance / Admin (SU01) + Execute Payment Run (F110)"),
)


class JournalAuditRule(Protocol):
    rule_id: str

    def evaluate(self, entries: Sequence[JournalEntryRow]) -> List[AuditFinding]: ...


class SapSoDScanner:
    """Scans SAP USR02/AGR_1251-style user-to-T-Code exports for Segregation of Duties conflicts."""

    def __init__(self, matrix: Sequence[Tuple[str, str, str, str]] = DEFAULT_SAP_SOD_MATRIX) -> None:
        self._matrix = list(matrix)

    def scan(self, rows: Sequence[SapUserRoleRow]) -> List[AuditFinding]:
        user_tcodes: Dict[str, Set[str]] = {}
        user_meta: Dict[str, Tuple[str, str]] = {}
        for r in rows:
            uid = r.user_id.strip().upper()
            user_tcodes.setdefault(uid, set()).add(r.tcode.strip().upper())
            user_meta[uid] = (r.full_name.strip(), r.department.strip())

        findings: List[AuditFinding] = []
        for uid, tcodes in sorted(user_tcodes.items()):
            name, dept = user_meta[uid]
            for tc_a, tc_b, sev, desc in self._matrix:
                if tc_a in tcodes and tc_b in tcodes:
                    findings.append(
                        AuditFinding(
                            rule_id="ERP-SAP-SOD",
                            severity=sev,
                            target_id=uid,
                            summary=f"User {uid} ({name}, {dept}) holds conflicting SAP T-Codes: {desc}.",
                            compliance_ref="IDW PS 330 / SAP GRC SoD / ISO 27001 A.5.15",
                            details={"user_id": uid, "tcode_a": tc_a, "tcode_b": tc_b, "department": dept},
                        )
                    )
        return findings


class JournalEntryWeekendRule:
    """ISA 240 JET: flags manual journal entries posted on weekends or outside 07:00-19:00."""

    rule_id = "JET-WEEKEND-OFFHOURS"

    def evaluate(self, entries: Sequence[JournalEntryRow]) -> List[AuditFinding]:
        findings: List[AuditFinding] = []
        for e in entries:
            if e.entry_type.strip().upper() != "MANUAL":
                continue
            try:
                dt = datetime.fromisoformat(e.posting_date.strip())
            except ValueError:
                continue
            if dt.weekday() >= 5 or dt.hour < 7 or dt.hour >= 19:
                findings.append(
                    AuditFinding(
                        rule_id=self.rule_id,
                        severity="MEDIUM",
                        target_id=e.doc_number,
                        summary=(
                            f"Manual journal entry {e.doc_number} ({e.currency} {e.amount:,.2f}) "
                            f"posted off-hours/weekend ({e.posting_date}) by {e.user_id}."
                        ),
                        compliance_ref="ISA 240 / IDW PS 210 (Management Override)",
                        details={"user_id": e.user_id, "posting_date": e.posting_date, "amount": e.amount},
                    )
                )
        return findings


class RoundNumberRule:
    """ISA 240 JET: flags large round-number manual entries (multiples of 10,000 >= 10,000)."""

    rule_id = "JET-ROUND-NUMBER"

    def __init__(self, min_amount: float = 10_000.0, divisor: float = 10_000.0) -> None:
        self._min = min_amount
        self._div = divisor

    def evaluate(self, entries: Sequence[JournalEntryRow]) -> List[AuditFinding]:
        findings: List[AuditFinding] = []
        for e in entries:
            if e.entry_type.strip().upper() != "MANUAL":
                continue
            amt = abs(e.amount)
            if amt >= self._min and amt % self._div == 0:
                findings.append(
                    AuditFinding(
                        rule_id=self.rule_id,
                        severity="HIGH",
                        target_id=e.doc_number,
                        summary=(
                            f"Suspicious round-number manual entry {e.doc_number} "
                            f"({e.currency} {e.amount:,.2f}) by {e.user_id}: '{e.description}'."
                        ),
                        compliance_ref="ISA 240 (Journal Entry Testing)",
                        details={"user_id": e.user_id, "amount": e.amount},
                    )
                )
        return findings


class SplitPayoutErpRule:
    """Detects split payouts to the same vendor within 24h summing >= approval threshold."""

    rule_id = "JET-SPLIT-PAYOUT"

    def __init__(self, threshold: float = 5_000.0, window_hours: int = 24) -> None:
        self._threshold = threshold
        self._window = timedelta(hours=window_hours)

    def evaluate(self, entries: Sequence[JournalEntryRow]) -> List[AuditFinding]:
        by_vendor: Dict[str, List[Tuple[datetime, JournalEntryRow]]] = {}
        for e in entries:
            if abs(e.amount) >= self._threshold:
                continue
            try:
                dt = datetime.fromisoformat(e.posting_date.strip())
            except ValueError:
                continue
            by_vendor.setdefault(e.vendor_or_account.strip().upper(), []).append((dt, e))

        findings: List[AuditFinding] = []
        for vendor, items in by_vendor.items():
            items.sort(key=lambda x: x[0])
            for i, (dt_i, row_i) in enumerate(items):
                cluster = [row_i]
                total = abs(row_i.amount)
                for dt_j, row_j in items[i + 1 :]:
                    if dt_j - dt_i <= self._window:
                        cluster.append(row_j)
                        total += abs(row_j.amount)
                if len(cluster) >= 2 and total >= self._threshold:
                    doc_ids = [c.doc_number for c in cluster]
                    findings.append(
                        AuditFinding(
                            rule_id=self.rule_id,
                            severity="HIGH",
                            target_id=",".join(doc_ids),
                            summary=(
                                f"Split-payout cluster to {vendor}: {len(cluster)} docs ({', '.join(doc_ids)}) "
                                f"within 24h sum to {total:,.2f} (>= {self._threshold:,.0f} threshold)."
                            ),
                            compliance_ref="IDW PS 330 / Threshold Bypass Detection",
                            details={"vendor": vendor, "docs": doc_ids, "cluster_sum": round(total, 2)},
                        )
                    )
                    break  # One finding per vendor cluster
        return findings


class BenfordLawRule:
    """First-digit Benford's Law conformity test (Mean Absolute Deviation) for ledger manipulation."""

    rule_id = "JET-BENFORD-ANOMALY"
    EXPECTED = {d: math.log10(1.0 + 1.0 / d) for d in range(1, 10)}

    def __init__(self, min_samples: int = 15, mad_threshold: float = 0.015) -> None:
        self._min_samples = min_samples
        self._mad_threshold = mad_threshold

    def evaluate(self, entries: Sequence[JournalEntryRow]) -> List[AuditFinding]:
        digits: List[int] = []
        for e in entries:
            amt = abs(e.amount)
            if amt <= 0:
                continue
            s = f"{amt:.6f}".lstrip("0").lstrip(".")
            if s and s[0].isdigit() and s[0] != "0":
                digits.append(int(s[0]))

        if len(digits) < self._min_samples:
            return []

        n = len(digits)
        obs = {d: digits.count(d) / n for d in range(1, 10)}
        mad = sum(abs(obs[d] - self.EXPECTED[d]) for d in range(1, 10)) / 9.0
        chi_sq = sum(
            ((digits.count(d) - n * self.EXPECTED[d]) ** 2) / (n * self.EXPECTED[d])
            for d in range(1, 10)
        )
        if mad >= self._mad_threshold or chi_sq >= 15.507:  # df=8, alpha=0.05 critical value
            return [
                AuditFinding(
                    rule_id=self.rule_id,
                    severity="HIGH",
                    target_id="LEDGER-POPULATION",
                    summary=(
                        f"Benford's Law non-conformity detected (MAD={mad:.4f}, Chi2={chi_sq:.2f}, n={n}): "
                        "first-digit distribution deviates significantly from natural accounting data."
                    ),
                    compliance_ref="ISA 240 / Forensic Audit Analytics (Nigrini MAD & Chi-Square)",
                    details={"sample_size": n, "mad": round(mad, 4), "chi_square": round(chi_sq, 3)},
                )
            ]
        return []


class SequenceGapAndDuplicateRule:
    """Completeness & Existence check: detects duplicate document IDs and missing sequence numbers."""

    rule_id = "JET-SEQ-GAP-DUP"
    _DOC_RE = re.compile(r"^([A-Za-z_-]+?)(\d+)$")

    def evaluate(self, entries: Sequence[JournalEntryRow]) -> List[AuditFinding]:
        findings: List[AuditFinding] = []
        counts = Counter(e.doc_number.strip().upper() for e in entries)
        for doc_id, cnt in sorted(counts.items()):
            if cnt > 1:
                findings.append(
                    AuditFinding(
                        rule_id="JET-DUP-DOC",
                        severity="CRITICAL",
                        target_id=doc_id,
                        summary=f"Duplicate journal document number {doc_id} appears {cnt} times.",
                        compliance_ref="ISA 240 / IDW PS 330 (Existence & Accuracy)",
                        details={"doc_number": doc_id, "occurrences": cnt},
                    )
                )

        by_prefix: Dict[str, List[int]] = {}
        for doc_id in counts:
            m = self._DOC_RE.match(doc_id)
            if m:
                by_prefix.setdefault(m.group(1), []).append(int(m.group(2)))

        for prefix, nums in sorted(by_prefix.items()):
            if len(nums) < 2:
                continue
            lo, hi = min(nums), max(nums)
            present = set(nums)
            missing = [n for n in range(lo, hi + 1) if n not in present]
            if missing:
                sample_missing = [f"{prefix}{n:04d}" for n in missing[:10]]
                findings.append(
                    AuditFinding(
                        rule_id="JET-SEQ-GAP",
                        severity="HIGH",
                        target_id=f"{prefix}{lo:04d}..{prefix}{hi:04d}",
                        summary=(
                            f"Sequence gap detected in {prefix}* numbering: {len(missing)} missing "
                            f"document(s), e.g. {', '.join(sample_missing)}."
                        ),
                        compliance_ref="GoBD / IDW PS 330 (Completeness)",
                        details={"prefix": prefix, "missing_count": len(missing), "sample_missing": sample_missing},
                    )
                )
        return findings


class SensitiveKeywordRule:
    """Deterministic ISA 240 keyword screening (EN + DE) — zero LLM, immune to prompt injection."""

    rule_id = "JET-SENSITIVE-KEYWORD"
    _KEYWORDS_RE = re.compile(
        r"\b(override|plug|urgent|secret|ceo|force|write[- ]?off|cash|gift|manual adjust|storno|sonderbuchung|eilig)\b",
        re.IGNORECASE,
    )

    def evaluate(self, entries: Sequence[JournalEntryRow]) -> List[AuditFinding]:
        findings: List[AuditFinding] = []
        for e in entries:
            matches = sorted({m.group(0).lower() for m in self._KEYWORDS_RE.finditer(e.description or "")})
            if matches:
                findings.append(
                    AuditFinding(
                        rule_id=self.rule_id,
                        severity="MEDIUM",
                        target_id=e.doc_number,
                        summary=(
                            f"Sensitive audit keyword(s) {matches} detected in {e.doc_number} "
                            f"({e.currency} {e.amount:,.2f}) posted by {e.user_id}."
                        ),
                        compliance_ref="ISA 240 / Prompt-Injection-Free Deterministic Screening",
                        details={"keywords": matches, "user_id": e.user_id, "amount": e.amount},
                    )
                )
        return findings


class HbosAnomalyRule:
    """Unsupervised Histogram-Based Outlier Score (HBOS, Goldstein & Dengel 2012) — local, O(n), explainable."""

    rule_id = "JET-ML-HBOS"

    def __init__(self, min_samples: int = 10, score_threshold: float = 4.2, num_bins: int = 6) -> None:
        self._min_samples = min_samples
        self._threshold = score_threshold
        self._bins = num_bins

    def evaluate(self, entries: Sequence[JournalEntryRow]) -> List[AuditFinding]:
        if len(entries) < self._min_samples:
            return []

        n = len(entries)
        log_amounts = [math.log10(max(abs(e.amount), 1.0)) for e in entries]
        lo_a, hi_a = min(log_amounts), max(log_amounts)
        span_a = max(hi_a - lo_a, 1e-6)

        # Bin continuous log10(amount) into fixed histogram buckets
        amt_bins = [min(self._bins - 1, int(((v - lo_a) / span_a) * self._bins)) for v in log_amounts]
        amt_counts = Counter(amt_bins)

        # Categorical histograms: user_id, entry_type, and posting_hour bucket (business vs off-hours)
        user_counts = Counter(e.user_id.strip().upper() for e in entries)
        type_counts = Counter(e.entry_type.strip().upper() for e in entries)
        time_buckets: List[str] = []
        for e in entries:
            try:
                dt = datetime.fromisoformat(e.posting_date.strip())
                bucket = "OFF_HOURS" if (dt.weekday() >= 5 or dt.hour < 7 or dt.hour >= 19) else "BUSINESS"
            except ValueError:
                bucket = "UNKNOWN"
            time_buckets.append(bucket)
        time_counts = Counter(time_buckets)

        def _neg_log_prob(count: int) -> float:
            # Laplace-smoothed negative log2 probability
            return -math.log2((count + 0.5) / (n + 1.0))

        findings: List[AuditFinding] = []
        for idx, e in enumerate(entries):
            s_amt = _neg_log_prob(amt_counts[amt_bins[idx]])
            s_usr = _neg_log_prob(user_counts[e.user_id.strip().upper()])
            s_typ = _neg_log_prob(type_counts[e.entry_type.strip().upper()])
            s_tim = _neg_log_prob(time_counts[time_buckets[idx]])
            total_score = s_amt + s_usr + s_typ + s_tim
            if total_score >= self._threshold:
                findings.append(
                    AuditFinding(
                        rule_id=self.rule_id,
                        severity="HIGH" if total_score >= self._threshold + 2.0 else "MEDIUM",
                        target_id=e.doc_number,
                        summary=(
                            f"Multi-feature HBOS anomaly detected on {e.doc_number} "
                            f"(score={total_score:.2f} >= {self._threshold}; "
                            f"amt={s_amt:.2f}, user={s_usr:.2f}, type={s_typ:.2f}, time={s_tim:.2f})."
                        ),
                        compliance_ref="Unsupervised Local ML (HBOS) / Explainable Audit Scoring",
                        details={
                            "hbos_score": round(total_score, 3),
                            "amount_score": round(s_amt, 3),
                            "user_score": round(s_usr, 3),
                            "type_score": round(s_typ, 3),
                            "time_score": round(s_tim, 3),
                        },
                    )
                )
        return findings


class JournalAuditEngine:
    """Open/Closed registry executing all configured JournalAuditRule strategies."""

    def __init__(self, rules: Sequence[JournalAuditRule] | None = None) -> None:
        self._rules: List[JournalAuditRule] = list(
            rules if rules is not None else [
                SequenceGapAndDuplicateRule(),
                SensitiveKeywordRule(),
                JournalEntryWeekendRule(),
                RoundNumberRule(),
                SplitPayoutErpRule(),
                BenfordLawRule(),
                HbosAnomalyRule(),
            ]
        )

    def register(self, rule: JournalAuditRule) -> None:
        self._rules.append(rule)

    def scan(self, entries: Sequence[JournalEntryRow]) -> List[AuditFinding]:
        findings: List[AuditFinding] = []
        for rule in self._rules:
            findings.extend(rule.evaluate(entries))
        return findings


def parse_sap_sod_csv(csv_text: str) -> List[SapUserRoleRow]:
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    return [
        SapUserRoleRow(
            user_id=row["user_id"],
            full_name=row.get("full_name", ""),
            department=row.get("department", ""),
            tcode=row["tcode"],
        )
        for row in reader
        if row.get("user_id") and row.get("tcode")
    ]


def parse_journal_entries_csv(csv_text: str) -> List[JournalEntryRow]:
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    return [
        JournalEntryRow(
            doc_number=row["doc_number"],
            posting_date=row["posting_date"],
            user_id=row["user_id"],
            vendor_or_account=row["vendor_or_account"],
            amount=float(row["amount"]),
            currency=row.get("currency", "EUR"),
            entry_type=row.get("entry_type", "MANUAL"),
            description=row.get("description", ""),
        )
        for row in reader
        if row.get("doc_number") and row.get("amount")
    ]
