"""Unit tests for statistical helpers and paired comparison tests."""

from __future__ import annotations

from driftguard.metrics.latency import percentile
from driftguard.metrics.statistics import (
    cohens_kappa,
    compare_paired_metric,
    mcnemar_exact_test,
    paired_bootstrap_ci,
    paired_permutation_test,
    pearson_r,
    quadratic_weighted_kappa,
    wilson_ci,
)


def test_wilson_ci_bounds() -> None:
    lo, hi = wilson_ci(95, 100)
    assert 0.88 <= lo <= 0.92
    assert 0.97 <= hi <= 0.99
    assert wilson_ci(0, 0) == (0.0, 0.0)


def test_mcnemar_exact_detects_asymmetric_regression() -> None:
    baseline = [True] * 20
    candidate = [True] * 8 + [False] * 12
    p_val, improved, regressed = mcnemar_exact_test(baseline, candidate)
    assert improved == 0
    assert regressed == 12
    assert p_val < 0.001

    p_tie, imp_t, reg_t = mcnemar_exact_test([True, False, True], [True, False, True])
    assert p_tie == 1.0 and imp_t == 0 and reg_t == 0


def test_paired_bootstrap_and_permutation_reproducible() -> None:
    b = [0.8, 0.82, 0.79, 0.85, 0.81, 0.83, 0.78, 0.84, 0.80, 0.82]
    c = [0.6, 0.62, 0.58, 0.65, 0.61, 0.63, 0.57, 0.64, 0.60, 0.62]
    lo1, hi1 = paired_bootstrap_ci(b, c, n_bootstrap=500, seed=7)
    lo2, hi2 = paired_bootstrap_ci(b, c, n_bootstrap=500, seed=7)
    assert (lo1, hi1) == (lo2, hi2)
    assert hi1 < -0.15
    p_val = paired_permutation_test(b, c, n_permutations=500, seed=7)
    assert p_val < 0.01


def test_compare_paired_metric_handles_empty_as_missing() -> None:
    res = compare_paired_metric("groundedness", [], [])
    assert res.delta is None
    assert res.baseline_mean is None
    assert res.direction == "missing"
    assert res.underpowered is True


def test_kappa_and_pearson() -> None:
    a = [0, 1, 2, 3, 2, 1, 0, 3]
    b = [0, 1, 2, 3, 2, 1, 0, 3]
    assert cohens_kappa(a, b) == 1.0
    assert quadratic_weighted_kappa(a, b) == 1.0
    assert pearson_r([float(x) for x in a], [float(x) for x in b]) == 1.0
    assert quadratic_weighted_kappa([0, 0, 3, 3], [3, 3, 0, 0]) < 0.0


def test_percentile_interpolation() -> None:
    assert percentile([], 95) == 0.0
    assert percentile([100.0], 95) == 100.0
    assert percentile([10.0, 20.0, 30.0, 40.0, 50.0], 50) == 30.0
