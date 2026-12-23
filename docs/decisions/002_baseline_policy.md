# ADR 002 — Multi-Objective Release Policy Over Single Composite Score

## Status
Accepted

## Context
Collapsing task accuracy, safety, latency, and cost into a single weighted number hides catastrophic regressions (e.g., a +3 pp overall quality bump masking a −30 pp Hindi slice drop, a single PII leak, or a 2× inference cost spike).

## Options Considered
1. **Single weighted score (`overall >= baseline`)** — easy to game, obscures high-risk and minority-language regressions.
2. **Hard-coded `if/else` thresholds in Python** — inflexible, requires code deploys to adjust SLO budgets per team/product.
3. **Declarative 5-layer YAML release policy (`configs/policies/release_policy.yaml`) separating `QUALITY`, `SAFETY`, `RELIABILITY`, `LATENCY`, and `COST`.**

## Decision
Option 3. Every decision produces a machine-readable `ReleaseDecisionReport` recording:
- Layer 1: Hard policy floors/ceilings + missing metric protection (`evaluator crash -> BLOCK`).
- Layer 2: Practical delta thresholds (`candidate - baseline`).
- Layer 3: Paired statistical tests and 95% confidence intervals.
- Layer 4: Critical slice rules + full-spectrum Simpson's Paradox slice-masking detection.
- Layer 5: Operational SLO ratios (`p95_latency_ratio`, `cost_per_success_ratio`).

Policy contents are SHA-256 hashed (`policy_hash`) and persisted in `regression_policies` so every decision is auditable against the exact rules in effect when it ran.
