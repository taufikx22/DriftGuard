"""Latency percentile aggregation (linear interpolation, matches NumPy default)."""

from __future__ import annotations

from driftguard.domain import LatencySummary


def percentile(values: list[float], pct: float) -> float:
    """Compute percentile `pct` in [0, 100] using linear interpolation."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    return ordered[low] + frac * (ordered[high] - ordered[low])


def summarize_latency(latencies_ms: list[float]) -> LatencySummary:
    if not latencies_ms:
        return LatencySummary()
    return LatencySummary(
        count=len(latencies_ms),
        mean_ms=round(sum(latencies_ms) / len(latencies_ms), 2),
        p50_ms=round(percentile(latencies_ms, 50.0), 2),
        p95_ms=round(percentile(latencies_ms, 95.0), 2),
        p99_ms=round(percentile(latencies_ms, 99.0), 2),
        min_ms=round(min(latencies_ms), 2),
        max_ms=round(max(latencies_ms), 2),
    )
