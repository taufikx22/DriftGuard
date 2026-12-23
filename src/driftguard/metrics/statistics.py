"""Statistical comparison helpers for paired evaluation runs and judge calibration.

All functions are pure Python (zero heavy native dependencies), deterministic given a seed,
and handle missing values explicitly without fabricating zeros.
"""

from __future__ import annotations

import math
import random
from typing import Literal

from driftguard.domain import StatisticalComparison


def wilson_ci(successes: int, total: int, z: float = 1.959963984540054) -> tuple[float, float]:
    """Wilson score interval for a binomial proportion."""
    if total <= 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + (z * z) / total
    center = (p + (z * z) / (2.0 * total)) / denom
    margin = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * total)) / total)) / denom
    return (round(max(0.0, center - margin), 4), round(min(1.0, center + margin), 4))


def mean_bootstrap_ci(
    values: list[float],
    n_bootstrap: int = 1000,
    confidence: float = 0.95,
    seed: int = 42,
) -> tuple[float, float]:
    """Percentile bootstrap confidence interval for a single sample mean."""
    n = len(values)
    if n == 0:
        return (0.0, 0.0)
    if n == 1:
        v = round(values[0], 4)
        return (v, v)
    rng = random.Random(seed)
    means: list[float] = []
    for _ in range(n_bootstrap):
        sample_sum = 0.0
        for _ in range(n):
            sample_sum += values[rng.randrange(n)]
        means.append(sample_sum / n)
    means.sort()
    alpha = (1.0 - confidence) / 2.0
    lo_idx = max(0, int(alpha * (len(means) - 1)))
    hi_idx = min(len(means) - 1, int((1.0 - alpha) * (len(means) - 1)))
    return (round(means[lo_idx], 4), round(means[hi_idx], 4))


def paired_bootstrap_ci(
    baseline_vals: list[float],
    candidate_vals: list[float],
    n_bootstrap: int = 1000,
    confidence: float = 0.95,
    seed: int = 42,
) -> tuple[float, float]:
    """Paired bootstrap CI for `mean(candidate - baseline)`."""
    if len(baseline_vals) != len(candidate_vals):
        raise ValueError("Paired arrays must have identical length")
    n = len(baseline_vals)
    if n == 0:
        return (0.0, 0.0)
    diffs = [c - b for b, c in zip(baseline_vals, candidate_vals, strict=True)]
    if n == 1 or all(abs(d - diffs[0]) < 1e-12 for d in diffs):
        v = round(diffs[0], 4)
        return (v, v)
    rng = random.Random(seed)
    boot_means: list[float] = []
    for _ in range(n_bootstrap):
        total = 0.0
        for _ in range(n):
            total += diffs[rng.randrange(n)]
        boot_means.append(total / n)
    boot_means.sort()
    alpha = (1.0 - confidence) / 2.0
    lo_idx = max(0, int(alpha * (len(boot_means) - 1)))
    hi_idx = min(len(boot_means) - 1, int((1.0 - alpha) * (len(boot_means) - 1)))
    return (round(boot_means[lo_idx], 4), round(boot_means[hi_idx], 4))


def mcnemar_exact_test(
    baseline_outcomes: list[bool],
    candidate_outcomes: list[bool],
) -> tuple[float, int, int]:
    """Exact two-sided McNemar test for paired binary outcomes.

    Returns `(p_value, discordant_improved, discordant_regressed)` where:
    - `discordant_improved` = baseline False, candidate True (b->c: 0->1)
    - `discordant_regressed` = baseline True, candidate False (b->c: 1->0)
    """
    if len(baseline_outcomes) != len(candidate_outcomes):
        raise ValueError("Paired binary arrays must have identical length")
    improved = 0
    regressed = 0
    for b, c in zip(baseline_outcomes, candidate_outcomes, strict=True):
        if not b and c:
            improved += 1
        elif b and not c:
            regressed += 1
    n_disc = improved + regressed
    if n_disc == 0:
        return (1.0, 0, 0)
    k = min(improved, regressed)
    # Use log-space for numerical stability when n_disc is large.
    log_denom = n_disc * math.log(2.0)
    tail = 0.0
    for i in range(k + 1):
        log_term = (
            math.lgamma(n_disc + 1)
            - math.lgamma(i + 1)
            - math.lgamma(n_disc - i + 1)
            - log_denom
        )
        tail += math.exp(log_term)
    p_val = min(1.0, 2.0 * tail)
    return (round(p_val, 6), improved, regressed)


def paired_permutation_test(
    baseline_vals: list[float],
    candidate_vals: list[float],
    n_permutations: int = 1000,
    seed: int = 42,
) -> float:
    """Two-sided paired sign-flip permutation test for continuous deltas."""
    if len(baseline_vals) != len(candidate_vals):
        raise ValueError("Paired arrays must have identical length")
    diffs = [c - b for b, c in zip(baseline_vals, candidate_vals, strict=True) if abs(c - b) > 1e-12]
    n = len(diffs)
    if n == 0:
        return 1.0
    observed = abs(sum(diffs))
    rng = random.Random(seed)
    extreme = 0
    for _ in range(n_permutations):
        perm_sum = 0.0
        for d in diffs:
            perm_sum += d if rng.getrandbits(1) else -d
        if abs(perm_sum) >= observed - 1e-12:
            extreme += 1
    # Phipson-Smyth correction avoids exact p=0.0
    return round((extreme + 1) / (n_permutations + 1), 6)


def compare_paired_metric(
    metric_name: str,
    baseline_vals: list[float],
    candidate_vals: list[float],
    slice_key: str = "overall",
    metric_kind: Literal["continuous", "binary"] = "continuous",
    alpha: float = 0.05,
    confidence_level: float = 0.95,
    practical_threshold: float = 0.01,
    n_bootstrap: int = 1000,
    n_permutations: int = 1000,
    min_sample_size: int = 8,
    seed: int = 42,
) -> StatisticalComparison:
    """Run paired statistical comparison appropriate to the metric's data-generating process."""
    if len(baseline_vals) != len(candidate_vals):
        raise ValueError("Paired arrays must have identical length")
    n = len(baseline_vals)
    if n == 0:
        return StatisticalComparison(
            metric_name=metric_name,
            slice_key=slice_key,
            n_paired=0,
            baseline_mean=None,
            candidate_mean=None,
            delta=None,
            test_name="missing",
            underpowered=True,
            direction="missing",
        )

    b_mean = sum(baseline_vals) / n
    c_mean = sum(candidate_vals) / n
    delta = c_mean - b_mean
    ci_lo, ci_hi = paired_bootstrap_ci(
        baseline_vals,
        candidate_vals,
        n_bootstrap=n_bootstrap,
        confidence=confidence_level,
        seed=seed,
    )

    if metric_kind == "binary":
        b_bin = [v >= 0.5 for v in baseline_vals]
        c_bin = [v >= 0.5 for v in candidate_vals]
        p_val, improved, regressed = mcnemar_exact_test(b_bin, c_bin)
        test_name = "mcnemar_exact"
    else:
        p_val = paired_permutation_test(
            baseline_vals,
            candidate_vals,
            n_permutations=n_permutations,
            seed=seed,
        )
        improved = sum(1 for b, c in zip(baseline_vals, candidate_vals, strict=True) if c - b > 1e-6)
        regressed = sum(1 for b, c in zip(baseline_vals, candidate_vals, strict=True) if b - c > 1e-6)
        test_name = "paired_permutation"

    stat_sig = p_val < alpha
    pract_sig = abs(delta) >= max(practical_threshold, 1e-6)
    underpowered = n < min_sample_size

    if delta > 1e-6:
        direction: Literal["improve", "regress", "neutral", "missing"] = "improve"
    elif delta < -1e-6:
        direction = "regress"
    else:
        direction = "neutral"

    return StatisticalComparison(
        metric_name=metric_name,
        slice_key=slice_key,
        n_paired=n,
        baseline_mean=round(b_mean, 4),
        candidate_mean=round(c_mean, 4),
        delta=round(delta, 4),
        ci_lower=ci_lo,
        ci_upper=ci_hi,
        p_value=p_val,
        test_name=test_name,
        statistically_significant=stat_sig,
        practically_significant=pract_sig,
        underpowered=underpowered,
        direction=direction,
        discordant_improved=improved,
        discordant_regressed=regressed,
    )


def cohens_kappa(labels_a: list[int], labels_b: list[int]) -> float:
    """Unweighted Cohen's kappa for inter-rater / judge agreement."""
    if len(labels_a) != len(labels_b) or not labels_a:
        return 0.0
    n = len(labels_a)
    classes = sorted(set(labels_a) | set(labels_b))
    p_obs = sum(1 for a, b in zip(labels_a, labels_b, strict=True) if a == b) / n
    p_exp = 0.0
    for cls in classes:
        pa = sum(1 for a in labels_a if a == cls) / n
        pb = sum(1 for b in labels_b if b == cls) / n
        p_exp += pa * pb
    if abs(1.0 - p_exp) < 1e-12:
        return 1.0 if abs(1.0 - p_obs) < 1e-12 else 0.0
    return round((p_obs - p_exp) / (1.0 - p_exp), 4)


def quadratic_weighted_kappa(
    labels_a: list[int], labels_b: list[int], min_rating: int = 0, max_rating: int = 3
) -> float:
    """Quadratic weighted kappa (QWK) suited to ordinal rubric scores (0..3)."""
    if len(labels_a) != len(labels_b) or not labels_a:
        return 0.0
    n = len(labels_a)
    k = max_rating - min_rating + 1
    if k <= 1:
        return 1.0
    obs = [[0.0] * k for _ in range(k)]
    hist_a = [0.0] * k
    hist_b = [0.0] * k
    for a, b in zip(labels_a, labels_b, strict=True):
        ia = max(0, min(k - 1, a - min_rating))
        ib = max(0, min(k - 1, b - min_rating))
        obs[ia][ib] += 1.0
        hist_a[ia] += 1.0
        hist_b[ib] += 1.0
    num = 0.0
    den = 0.0
    for i in range(k):
        for j in range(k):
            w = ((i - j) ** 2) / ((k - 1) ** 2)
            expected = (hist_a[i] * hist_b[j]) / n
            num += w * obs[i][j]
            den += w * expected
    if den < 1e-12:
        return 1.0 if num < 1e-12 else 0.0
    return round(1.0 - num / den, 4)


def pearson_r(xs: list[float], ys: list[float]) -> float:
    """Pearson product-moment correlation coefficient."""
    if len(xs) != len(ys) or len(xs) < 2:
        return 0.0
    mean_x = sum(xs) / len(xs)
    mean_y = sum(ys) / len(ys)
    cov = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys, strict=True))
    var_x = sum((x - mean_x) ** 2 for x in xs)
    var_y = sum((y - mean_y) ** 2 for y in ys)
    denom = math.sqrt(var_x * var_y)
    if denom < 1e-12:
        return 0.0
    return round(cov / denom, 4)
