# ADR 003 — Paired Statistical Testing Matched to Metric Data-Generating Processes

## Status
Accepted

## Context
Evaluating baseline and candidate on the exact same frozen dataset produces **paired** observations `(b_i, c_i)`. Treating those runs as independent two-sample groups wastes statistical power and exaggerates variance. Moreover, binary metrics (safety, refusal, schema validity, tool correctness) should not use Gaussian t-test approximations when sample sizes are small or near 100%.

## Decision
Implement pure-Python, deterministic (seeded) paired statistical methods in `src/driftguard/metrics/statistics.py`:
- **Binary metrics:** Exact two-sided **McNemar's test** computed in log-space via `math.lgamma` (handles discordant pairs accurately even at `n_disc` = hundreds without overflow) + **Wilson score 95% CI** for single-run proportions.
- **Continuous metrics:** Two-sided **paired sign-flip permutation test** (with Phipson-Smyth `(extreme + 1) / (N + 1)` correction to avoid exact `p = 0.0`) + **paired bootstrap 95% CI** on `mean(candidate - baseline)`.
- **Judge calibration:** Exact agreement, **unweighted Cohen's kappa**, **quadratic weighted kappa (QWK)** for ordinal `0..3` rubrics, **Pearson r**, and **mean bias**.
- **Practical vs statistical significance:** Every `StatisticalComparison` tracks both `statistically_significant` (`p < alpha`), `practically_significant` (`|delta| >= threshold`), and `underpowered` (`n < min_sample_size`).

Zero heavy native statistical dependencies (e.g., SciPy) are required, keeping builds lean, auditable, and reproducible across Linux/macOS/Windows.
