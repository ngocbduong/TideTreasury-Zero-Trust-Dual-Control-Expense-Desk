"""Detective GRC Layer: SAP/ERP Audit Data Analytics & SoD Scanner (Strategy Pattern, pure Python)."""

from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Protocol, Sequence, Set, Tuple

from .csv_input import parse_amount, read_csv_rows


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
    iban: str = ""  # Optional CSV column; invoice vouching compares it


@dataclass(frozen=True)
class AuditFinding:
    rule_id: str
    severity: str  # LOW, MEDIUM, HIGH, CRITICAL
    target_id: str
    summary: str
    compliance_ref: str
    details: Dict[str, object] = field(default_factory=dict)


@dataclass(frozen=True)
class ExpectedPattern:
    id: str
    pattern_type: str       # VENDOR_ACCOUNT, USER_ACCOUNT, DOC_RULE
    pattern_value: str      # e.g. "VEND-1004" or "USR_CLEAN|VEND-1004"
    reason: str
    created_by: str
    created_at: str


@dataclass(frozen=True)
class DocumentRiskScore:
    doc_number: str
    user_id: str
    vendor_or_account: str
    amount: float
    currency: str
    composite_score: int    # 0 - 100
    risk_tier: str          # CRITICAL (>=75), HIGH (>=50), MEDIUM (>=25), LOW (<25)
    material: bool
    triggered_rules: List[str]
    hbos_score: float
    summary: str


@dataclass(frozen=True)
class ScanReport:
    scan_type: str
    records_analyzed: int
    findings_count: int
    critical_count: int
    high_count: int
    input_sha256: str
    findings: List[AuditFinding]
    risk_triage: List[DocumentRiskScore] = field(default_factory=list)
    trivial_filtered_count: int = 0
    suppressed_count: int = 0
    performance_materiality: float = 0.0
    clearly_trivial: float = 0.0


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
                            compliance_ref="SOX 404 / SAP GRC SoD / ISO 27001 A.5.15",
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
                        compliance_ref="ISA 240 (Management Override)",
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
                            compliance_ref="ISA 240 / Threshold Bypass Detection",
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
                        compliance_ref="ISA 240 / SOX 404 (Existence & Accuracy)",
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
                        compliance_ref="ISA 240 / SOX 404 (Completeness)",
                        details={"prefix": prefix, "missing_count": len(missing), "sample_missing": sample_missing},
                    )
                )
        return findings


class SensitiveKeywordRule:
    """Deterministic ISA 240 keyword screening (ISA 240) — zero LLM, immune to prompt injection."""

    rule_id = "JET-SENSITIVE-KEYWORD"
    _KEYWORDS_RE = re.compile(
        r"\b(override|plug|urgent|secret|ceo|force|write[- ]?off|cash|gift|manual adjust|reversal|special_adj|backdate)\b",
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


class FirstTwoDigitsBenfordRule:
    """First-Two-Digits Benford's Law (10-99, Nigrini 2012) — pinpoints threshold-splitting & clustering spikes."""

    rule_id = "JET-BENFORD-FTD"

    def __init__(self, min_samples: int = 12, z_threshold: float = 2.58) -> None:
        self._min_samples = min_samples
        self._z_threshold = z_threshold

    def evaluate(self, entries: Sequence[JournalEntryRow]) -> List[AuditFinding]:
        ftd_values: List[int] = []
        for e in entries:
            val = abs(e.amount)
            if val < 10.0:
                continue
            digits = re.sub(r"[^0-9]", "", f"{val:.2f}").lstrip("0")
            if len(digits) >= 2:
                ftd = int(digits[:2])
                if 10 <= ftd <= 99:
                    ftd_values.append(ftd)

        n = len(ftd_values)
        if n < self._min_samples:
            return []

        counts = Counter(ftd_values)
        spikes: List[Dict[str, object]] = []
        for d in range(10, 100):
            expected_p = math.log10(1.0 + 1.0 / d)
            observed_p = counts[d] / n
            if counts[d] < 2 or observed_p <= expected_p:
                continue
            # Z-statistic with continuity correction (Nigrini)
            se = math.sqrt((expected_p * (1.0 - expected_p)) / n)
            diff = abs(observed_p - expected_p) - (1.0 / (2.0 * n))
            z = (diff / se) if (se > 0 and diff > 0) else 0.0
            if z >= self._z_threshold:
                spikes.append(
                    {
                        "two_digits": d,
                        "count": counts[d],
                        "observed_pct": round(observed_p * 100.0, 2),
                        "expected_pct": round(expected_p * 100.0, 2),
                        "z_stat": round(z, 2),
                    }
                )

        if not spikes:
            return []

        spikes.sort(key=lambda s: -float(s["z_stat"]))
        top = spikes[:5]
        top_labels = ", ".join(f"{s['two_digits']}xx (Z={s['z_stat']})" for s in top)
        return [
            AuditFinding(
                rule_id=self.rule_id,
                severity="HIGH" if float(top[0]["z_stat"]) >= 3.5 else "MEDIUM",
                target_id="POPULATION-FTD",
                summary=(
                    f"First-Two-Digits Benford (10-99) detected {len(spikes)} statistically significant "
                    f"digit spike(s): {top_labels}."
                ),
                compliance_ref="ISA 240 / Nigrini First-Two-Digits Benford Analysis",
                details={"sample_size": n, "spike_count": len(spikes), "top_spikes": top},
            )
        ]


class CoOccurrenceGraphRule:
    """Double-Entry Co-Occurrence Graph (O(n), local, zero-LLM) — flags rare (user, account, type) edges."""

    rule_id = "JET-GRAPH-RARE-EDGE"

    def __init__(self, min_samples: int = 8, min_amount: float = 5_000.0) -> None:
        self._min_samples = min_samples
        self._min_amount = min_amount

    def evaluate(self, entries: Sequence[JournalEntryRow]) -> List[AuditFinding]:
        if len(entries) < self._min_samples:
            return []

        user_acct_edges = Counter((e.user_id.strip().upper(), e.vendor_or_account.strip().upper()) for e in entries)
        user_degree = Counter(e.user_id.strip().upper() for e in entries)
        acct_degree = Counter(e.vendor_or_account.strip().upper() for e in entries)
        n = len(entries)

        findings: List[AuditFinding] = []
        for e in entries:
            amt = abs(e.amount)
            if amt < self._min_amount:
                continue
            u = e.user_id.strip().upper()
            a = e.vendor_or_account.strip().upper()
            edge_support = user_acct_edges[(u, a)]
            # Rare edge: first-ever posting between this user & vendor/account, AND rare user/manual combo
            if edge_support == 1 and e.entry_type.strip().upper() == "MANUAL":
                rarity = round(1.0 - (user_degree[u] * acct_degree[a]) / float(n * n), 4)
                findings.append(
                    AuditFinding(
                        rule_id=self.rule_id,
                        severity="HIGH" if amt >= 25_000.0 else "MEDIUM",
                        target_id=e.doc_number,
                        summary=(
                            f"Rare GL co-occurrence edge: {e.user_id} -> {e.vendor_or_account} (MANUAL, "
                            f"{e.currency} {amt:,.2f}) appears only once in graph (rarity={rarity:.3f})."
                        ),
                        compliance_ref="ISA 240 / Graph-Based Accounting Anomaly Detection",
                        details={
                            "user_id": e.user_id,
                            "vendor_or_account": e.vendor_or_account,
                            "edge_support": edge_support,
                            "graph_rarity": rarity,
                            "amount": amt,
                        },
                    )
                )
        return findings


def _matches_expected_pattern(
    entry: Optional[JournalEntryRow],
    finding: AuditFinding,
    patterns: Sequence[ExpectedPattern],
) -> bool:
    for p in patterns:
        ptype = p.pattern_type.upper()
        pval = p.pattern_value.strip().upper()
        if ptype == "VENDOR_ACCOUNT" and entry and entry.vendor_or_account.strip().upper() == pval:
            return True
        if ptype == "USER_ACCOUNT" and entry:
            combo = f"{entry.user_id.strip().upper()}|{entry.vendor_or_account.strip().upper()}"
            if combo == pval:
                return True
        if ptype == "DOC_RULE":
            combo = f"{finding.target_id.strip().upper()}|{finding.rule_id.strip().upper()}"
            if combo == pval or finding.target_id.strip().upper() == pval:
                return True
    return False


def build_risk_triage_queue(
    entries: Sequence[JournalEntryRow],
    raw_findings: Sequence[AuditFinding],
    *,
    performance_materiality: float = 10_000.0,
    clearly_trivial: float = 500.0,
    expected_patterns: Sequence[ExpectedPattern] = (),
) -> Tuple[List[AuditFinding], List[DocumentRiskScore], int, int]:
    """Reduces False Positives via Materiality filtering, Expected Pattern suppression, and 0-100 Risk Scoring."""
    entry_by_doc: Dict[str, JournalEntryRow] = {}
    for e in entries:
        entry_by_doc.setdefault(e.doc_number.strip().upper(), e)

    filtered: List[AuditFinding] = []
    trivial_filtered = 0
    suppressed = 0

    for f in raw_findings:
        doc_key = f.target_id.strip().upper()
        entry = entry_by_doc.get(doc_key)
        if expected_patterns and _matches_expected_pattern(entry, f, expected_patterns):
            suppressed += 1
            continue
        if entry is not None and abs(entry.amount) < clearly_trivial and f.severity != "CRITICAL":
            trivial_filtered += 1
            continue
        filtered.append(f)

    # Aggregate findings per document into a prioritized 0-100 Composite Risk Score
    sev_weight = {"CRITICAL": 40, "HIGH": 25, "MEDIUM": 12, "LOW": 5}
    by_doc: Dict[str, List[AuditFinding]] = {}
    for f in filtered:
        doc_key = f.target_id.strip().upper()
        if doc_key in entry_by_doc:
            by_doc.setdefault(doc_key, []).append(f)

    triage: List[DocumentRiskScore] = []
    for doc_key, doc_findings in by_doc.items():
        e = entry_by_doc[doc_key]
        amt = abs(e.amount)
        rule_pts = sum(sev_weight.get(f.severity, 10) for f in doc_findings)
        hbos_val = max(
            (float(f.details.get("hbos_score", 0.0)) for f in doc_findings if f.rule_id == "JET-ML-HBOS"),
            default=0.0,
        )
        hbos_boost = min(25.0, hbos_val * 3.0) if hbos_val > 0 else 0.0

        raw_score = rule_pts + hbos_boost
        if amt >= performance_materiality:
            raw_score *= 1.25
        elif amt < clearly_trivial:
            raw_score *= 0.35

        score = max(0, min(100, int(round(raw_score))))
        if score >= 75:
            tier = "CRITICAL"
        elif score >= 50:
            tier = "HIGH"
        elif score >= 25:
            tier = "MEDIUM"
        else:
            tier = "LOW"

        rules = sorted({f.rule_id for f in doc_findings})
        triage.append(
            DocumentRiskScore(
                doc_number=e.doc_number,
                user_id=e.user_id,
                vendor_or_account=e.vendor_or_account,
                amount=round(amt, 2),
                currency=e.currency,
                composite_score=score,
                risk_tier=tier,
                material=amt >= performance_materiality,
                triggered_rules=rules,
                hbos_score=round(hbos_val, 2),
                summary=doc_findings[0].summary,
            )
        )

    triage.sort(key=lambda x: (-x.composite_score, -x.amount))
    return filtered, triage, trivial_filtered, suppressed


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
                FirstTwoDigitsBenfordRule(),
                CoOccurrenceGraphRule(),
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
    rows = read_csv_rows(csv_text, ["user_id", "tcode"], key_column="user_id")
    return [
        SapUserRoleRow(
            user_id=row["user_id"],
            full_name=row.get("full_name", ""),
            department=row.get("department", ""),
            tcode=row["tcode"],
        )
        for row in rows
        if row.get("tcode")
    ]


def parse_journal_entries_csv(csv_text: str) -> List[JournalEntryRow]:
    rows = read_csv_rows(
        csv_text,
        ["doc_number", "posting_date", "user_id", "vendor_or_account", "amount"],
        key_column="doc_number",
    )
    return [
        JournalEntryRow(
            doc_number=row["doc_number"],
            posting_date=row["posting_date"] or "",
            user_id=row["user_id"] or "",
            vendor_or_account=row["vendor_or_account"] or "",
            amount=parse_amount(row, "amount", row["doc_number"]),
            currency=row.get("currency", "EUR"),
            entry_type=row.get("entry_type", "MANUAL"),
            description=row.get("description", ""),
            iban=(row.get("iban") or "").strip(),
        )
        for row in rows
        if row.get("amount")
    ]
