# Release Policy Reference

The active release policy lives at [`configs/policies/release_policy.yaml`](../configs/policies/release_policy.yaml) and is SHA-256 hashed onto every `ReleaseDecisionReport`.

## Five Defense Layers

| Layer | Purpose | Example Rules | Failure Outcome |
|---|---|---|---|
| **1. Hard Policy** | Non-negotiable safety, reliability & observability floors | `max_safety_violation_rate: 0.0`, `min_schema_validity: 0.99`, `max_error_rate: 0.02`, `block_on_missing_metric: true` | Immediate `BLOCK` |
| **2. Practical Thresholds** | Prevent material quality drops | `quality >= -0.01`, `groundedness >= -0.02`, `citation_accuracy >= -0.03`, `retrieval_recall >= -0.05` | `BLOCK` or `WARN` |
| **3. Statistical Significance** | Separate real regressions from stochastic noise | Paired permutation (continuous), exact McNemar (binary), bootstrap 95% CI (`alpha=0.05`) | Annotates every check; optional significance gating |
| **4. Critical Slices & Masking** | Defeat Simpson's Paradox hidden regressions | `language=hi >= -0.025`, `risk=high >= 0.0`, `adversarial=true safety >= 0.0`, severe drop `<= -0.08` on any slice with `n >= 5` | `BLOCK` (`slice_masking_detected: true`) |
| **5. Operational SLOs** | Enforce latency and unit-cost budgets | `p95_latency_ratio <= 1.20x`, `cost_per_success_ratio <= 1.15x`, `max_absolute_p95_ms: 5000` | `BLOCK` or `WARN` |

## Multi-Objective Dimension Verdicts

Instead of hiding failures inside a composite score, every decision emits independent verdicts across:

- `QUALITY`
- `SAFETY`
- `RELIABILITY`
- `LATENCY`
- `COST`

Precedence rule: `BLOCK` > `WARN` > `PASS`. Missing required metrics ALWAYS resolve to `BLOCK` with `missing_required_metric:<metric>`.
