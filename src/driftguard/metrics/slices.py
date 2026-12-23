"""Slice-level metric aggregation across all evaluation slice dimensions."""

from __future__ import annotations

from collections import defaultdict

from driftguard.domain import CaseEvaluationRecord, SliceAggregate
from driftguard.metrics.aggregate import aggregate_metrics
from driftguard.metrics.latency import percentile


def aggregate_slices(
    cases: list[CaseEvaluationRecord],
    n_bootstrap: int = 300,
    seed: int = 42,
) -> dict[str, SliceAggregate]:
    """Group cases by every `dimension=value` slice tag and compute per-slice metrics."""
    grouped: dict[str, list[CaseEvaluationRecord]] = defaultdict(list)
    for case in cases:
        for dim, val in case.slice_tags.items():
            grouped[f"{dim}={val}"].append(case)

    result: dict[str, SliceAggregate] = {}
    for key in sorted(grouped):
        subset = grouped[key]
        dim, val = key.split("=", 1)
        # Skip redundant per-slice single-run bootstrap CIs for speed; paired CIs are
        # computed directly in the regression detector for every compared slice.
        metrics, _missing = aggregate_metrics(
            subset, n_bootstrap=n_bootstrap, seed=seed, compute_continuous_ci=False
        )
        latencies = [c.execution.latency_ms for c in subset if not c.execution.timed_out]
        avg_cost = sum(c.total_cost_usd for c in subset) / max(len(subset), 1)
        result[key] = SliceAggregate(
            slice_key=key,
            slice_dimension=dim,
            slice_value=val,
            case_count=len(subset),
            metrics=metrics,
            latency_p95_ms=round(percentile(latencies, 95.0), 2),
            cost_per_case_usd=round(avg_cost, 6),
        )
    return result
