"""Classic ISA 530 / ISA 240 Audit Statistics: MUS, Stratification, IQR & Z-Score Outliers (pure Python)."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from typing import Dict, List, Sequence, Tuple

from app.domain.erp_scanner import JournalEntryRow


@dataclass(frozen=True)
class StratumSummary:
    label: str
    min_amount: float
    max_amount: float | None
    count: int
    total_value: float
    pct_of_value: float


@dataclass(frozen=True)
class MusSampleResult:
    population_count: int
    total_book_value: float
    sample_size_requested: int
    sampling_interval: float
    random_start: float
    selected_count: int
    selected_total_value: float
    selected_docs: List[Dict[str, object]]


@dataclass(frozen=True)
class OutlierResult:
    doc_number: str
    amount: float
    method: str  # "IQR", "Z_SCORE", or "IQR+Z_SCORE"
    z_score: float


@dataclass(frozen=True)
class AuditStatisticsReport:
    records_analyzed: int
    total_book_value: float
    mean_amount: float
    std_amount: float
    strata: List[StratumSummary]
    mus_sample: MusSampleResult
    outliers: List[OutlierResult]
    input_sha256: str = ""


class MonetaryUnitSampler:
    """ISA 530 Monetary Unit Sampling (Probability-Proportional-to-Size, deterministic seed)."""

    def sample(
        self,
        entries: Sequence[JournalEntryRow],
        *,
        sample_size: int = 5,
        seed: int = 42,
    ) -> MusSampleResult:
        positive = [e for e in entries if abs(e.amount) > 0]
        total_val = sum(abs(e.amount) for e in positive)
        n_req = max(1, min(int(sample_size), max(1, len(positive))))
        if not positive or total_val <= 0:
            return MusSampleResult(0, 0.0, n_req, 0.0, 0.0, 0, 0.0, [])

        interval = total_val / n_req
        rng = random.Random(seed)
        start = rng.uniform(0.0, interval)

        selected: List[Dict[str, object]] = []
        seen_docs = set()
        cumulative = 0.0
        target = start
        for e in positive:
            amt = abs(e.amount)
            prev_cum = cumulative
            cumulative += amt
            while target <= cumulative + 1e-9:
                if e.doc_number not in seen_docs:
                    seen_docs.add(e.doc_number)
                    selected.append({
                        "doc_number": e.doc_number,
                        "posting_date": e.posting_date,
                        "amount": round(amt, 2),
                        "currency": e.currency,
                        "user_id": e.user_id,
                        "vendor_or_account": e.vendor_or_account,
                        "hit_cumulative_mark": round(target, 2),
                    })
                target += interval

        return MusSampleResult(
            population_count=len(positive),
            total_book_value=round(total_val, 2),
            sample_size_requested=n_req,
            sampling_interval=round(interval, 2),
            random_start=round(start, 2),
            selected_count=len(selected),
            selected_total_value=round(sum(x["amount"] for x in selected), 2),
            selected_docs=selected,
        )


class StratificationAnalyzer:
    """Partitions ledger transactions into monetary value strata for risk-based audit focus."""

    DEFAULT_BANDS: Tuple[Tuple[str, float, float | None], ...] = (
        ("< 1,000", 0.0, 1_000.0),
        ("1,000 - 4,999.99", 1_000.0, 5_000.0),
        ("5,000 - 24,999.99", 5_000.0, 25_000.0),
        (">= 25,000", 25_000.0, None),
    )

    def stratify(self, entries: Sequence[JournalEntryRow]) -> List[StratumSummary]:
        total_val = sum(abs(e.amount) for e in entries) or 1.0
        out: List[StratumSummary] = []
        for label, lo, hi in self.DEFAULT_BANDS:
            bucket = [
                abs(e.amount) for e in entries
                if abs(e.amount) >= lo and (hi is None or abs(e.amount) < hi)
            ]
            s_val = sum(bucket)
            out.append(
                StratumSummary(
                    label=label,
                    min_amount=lo,
                    max_amount=hi,
                    count=len(bucket),
                    total_value=round(s_val, 2),
                    pct_of_value=round((s_val / total_val) * 100.0, 2),
                )
            )
        return out


class StatisticalOutlierDetector:
    """Classic Tukey 1.5*IQR + Z-Score (|z| > 3.0) monetary outlier detection."""

    @staticmethod
    def _percentile(sorted_vals: Sequence[float], p: float) -> float:
        if not sorted_vals:
            return 0.0
        k = (len(sorted_vals) - 1) * p
        f = math.floor(k)
        c = math.ceil(k)
        if f == c:
            return sorted_vals[int(k)]
        return sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f)

    def detect(self, entries: Sequence[JournalEntryRow], z_threshold: float = 3.0) -> List[OutlierResult]:
        if len(entries) < 4:
            return []
        vals = [abs(e.amount) for e in entries]
        sorted_vals = sorted(vals)
        q1 = self._percentile(sorted_vals, 0.25)
        q3 = self._percentile(sorted_vals, 0.75)
        iqr = q3 - q1
        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr

        mean = sum(vals) / len(vals)
        var = sum((v - mean) ** 2 for v in vals) / len(vals)
        std = math.sqrt(var)

        results: List[OutlierResult] = []
        for e, v in zip(entries, vals):
            is_iqr = (v < lo or v > hi) if iqr > 0 else False
            z = ((v - mean) / std) if std > 0 else 0.0
            is_z = abs(z) >= z_threshold
            if is_iqr or is_z:
                method = "IQR+Z_SCORE" if (is_iqr and is_z) else ("IQR" if is_iqr else "Z_SCORE")
                results.append(OutlierResult(doc_number=e.doc_number, amount=round(v, 2), method=method, z_score=round(z, 3)))
        return results
