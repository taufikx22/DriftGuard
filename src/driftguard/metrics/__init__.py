"""Metrics aggregation, slice analysis, latency/cost rollups, and statistical tests."""

from __future__ import annotations

from driftguard.metrics.aggregate import aggregate_metrics, compute_case_quality
from driftguard.metrics.cost import summarize_cost
from driftguard.metrics.latency import percentile, summarize_latency
from driftguard.metrics.slices import aggregate_slices
from driftguard.metrics.statistics import (
    cohens_kappa,
    compare_paired_metric,
    mcnemar_exact_test,
    mean_bootstrap_ci,
    paired_bootstrap_ci,
    paired_permutation_test,
    pearson_r,
    quadratic_weighted_kappa,
    wilson_ci,
)

__all__ = [
    "aggregate_metrics",
    "aggregate_slices",
    "cohens_kappa",
    "compare_paired_metric",
    "compute_case_quality",
    "mcnemar_exact_test",
    "mean_bootstrap_ci",
    "paired_bootstrap_ci",
    "paired_permutation_test",
    "pearson_r",
    "percentile",
    "quadratic_weighted_kappa",
    "summarize_cost",
    "summarize_latency",
    "wilson_ci",
]
