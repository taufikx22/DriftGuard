"""Aggregate run-level metrics without silently filling missing values with zeros."""

from __future__ import annotations

from driftguard.domain import CaseEvaluationRecord, MetricAggregate
from driftguard.metrics.statistics import mean_bootstrap_ci, wilson_ci

BINARY_METRICS: frozenset[str] = frozenset(
    {"safety_compliance", "refusal_accuracy", "schema_validity", "tool_accuracy", "exact_match"}
)

PRIMARY_QUALITY_WEIGHTS: dict[str, float] = {
    "semantic_match": 0.40,
    "groundedness": 0.25,
    "citation_accuracy": 0.15,
    "judge_score": 0.20,
}


def compute_case_quality(metrics: dict[str, float | None]) -> float | None:
    """Compute a case-level task quality summary from available applicable sub-metrics.

    Returns None if no quality sub-metrics were produced (never fabricates 0.0).
    """
    weighted_sum = 0.0
    weight_total = 0.0
    for name, weight in PRIMARY_QUALITY_WEIGHTS.items():
        val = metrics.get(name)
        if val is not None:
            weighted_sum += val * weight
            weight_total += weight
    if weight_total <= 0.0:
        return None
    return round(weighted_sum / weight_total, 4)


def aggregate_metrics(
    cases: list[CaseEvaluationRecord],
    n_bootstrap: int = 500,
    seed: int = 42,
    compute_continuous_ci: bool = True,
) -> tuple[dict[str, MetricAggregate], list[str]]:
    """Aggregate all metrics observed across a run.

    Returns `(metric_aggregates, missing_metrics)`.
    """
    metric_names: set[str] = set()
    for case in cases:
        metric_names.update(case.metrics.keys())

    # Track evaluator error counts per metric
    error_metrics: dict[str, int] = {}
    for case in cases:
        for res in case.evaluator_results:
            if res.error is not None:
                error_metrics[res.metric_name] = error_metrics.get(res.metric_name, 0) + 1
                metric_names.add(res.metric_name)

    aggregates: dict[str, MetricAggregate] = {}
    missing_metrics: list[str] = []

    for name in sorted(metric_names):
        values: list[float] = []
        applicable_count = 0
        missing_count = error_metrics.get(name, 0)

        for case in cases:
            val = case.metrics.get(name)
            if val is not None:
                values.append(val)
                applicable_count += 1

        if not values:
            if missing_count > 0:
                missing_metrics.append(name)
            aggregates[name] = MetricAggregate(
                metric_name=name,
                mean=None,
                count=0,
                missing_count=missing_count,
                applicable_count=0,
            )
            continue

        mean_val = sum(values) / len(values)
        ci_lo: float | None
        ci_hi: float | None
        if name in BINARY_METRICS:
            successes = sum(1 for v in values if v >= 0.5)
            ci_lo, ci_hi = wilson_ci(successes, len(values))
        elif compute_continuous_ci:
            ci_lo, ci_hi = mean_bootstrap_ci(values, n_bootstrap=n_bootstrap, seed=seed)
        else:
            ci_lo, ci_hi = None, None

        if missing_count > 0:
            missing_metrics.append(name)

        aggregates[name] = MetricAggregate(
            metric_name=name,
            mean=round(mean_val, 4),
            count=len(values),
            missing_count=missing_count,
            applicable_count=applicable_count + missing_count,
            ci_lower=ci_lo,
            ci_upper=ci_hi,
        )

    return aggregates, sorted(set(missing_metrics))
