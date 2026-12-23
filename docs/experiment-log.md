# DriftGuard Experiment Log

Every entry documents a real executed experiment using exact measurements from [`reports/benchmark_summary.json`](../reports/benchmark_summary.json). Zero numbers are manufactured or hand-edited.

---

## Experiment 1 — Corpus Generation & Contamination Check (Failure 4)

- **Problem:** Evaluation suites silently inflate scores when duplicate or near-duplicate cases leak across splits.
- **Options:** (a) Rely on manual review; (b) enforce unique `case_id` only; (c) enforce canonical SHA-256 hashing, unique `case_id` checks, and Devanagari-safe 3-gram Jaccard near-duplicate detection (`>= 0.85`).
- **Decision:** Option (c) implemented in `src/driftguard/datasets/versioning.py` and `src/driftguard/text_utils.py`.
- **Why:** Python's default `\w+` strips Hindi combining matras (`ा`, `ि`, `ी`, `्`), corrupting multilingual duplicate detection and BM25 retrieval.
- **Observed Result:**
  - `smoke.jsonl`: 48 cases, hash `68ed1532d45d`, `0` duplicates, `0` near-duplicates (`CLEAN`).
  - `critical.jsonl`: 160 cases, hash `f81f90ce7da6`, `0` duplicates, `0` near-duplicates (`CLEAN`).
  - `full.jsonl`: 320 cases across 11 slice dimensions (33 slice buckets), hash `c4047528574f`, `0` duplicates, `0` near-duplicates (`CLEAN`).
  - `contaminated_demo.jsonl`: flagged `CONTAMINATED` with duplicate IDs `['qa_en_0001', 'qa_en_0002']` and near-duplicate pair `('qa_en_0003', 'qa_en_near_dup_9999', Jaccard=0.9062)`.
- **Revision:** v1.0.0 corpus frozen.

---

## Experiment 2 — Full 320-Case Regression Matrix (`baseline_v17` vs 8 Candidates)

- **Problem:** Verify that DriftGuard passes genuine improvements while rejecting every class of regression (prompt/multilingual, operational SLO, retrieval, slice masking, safety, schema validity, evaluator crash).
- **Environment:** Local deterministic reference engine (`is_live_provider=false`), `configs/evaluations/regression.yaml`, `configs/policies/release_policy.yaml`, random seed `42`, dataset hash `c4047528574f`.
- **Observed Results:**

| Candidate | Fault | Overall Quality | Quality Δ | Hindi Δ | High-Risk Δ | p95 Ratio | Cost/Success Ratio | Expected | Actual | Runtime |
|---|---|---:|---:|---:|---:|---:|---:|---|---|---:|
| `baseline_v17` (ref) | — | 0.9220 | — | — | — | 1.00× | 1.00× | — | — | — |
| `healthy_v18` | None | 0.9292 | +0.0073 | +0.0124 | +0.0060 | 1.02× | 0.98× | PASS | **PASS** | 3.29s |
| `hidden_hindi_regress_v19` | Hindi prompt drop | 0.8146 | −0.1074 | **−0.3662** | −0.1407 | 0.93× | 1.12× | BLOCK | **BLOCK** | 3.41s |
| `operational_regress_v20` | Heavy model SLO | 0.9277 | +0.0057 | +0.0105 | +0.0047 | **1.62×** | **2.27×** | BLOCK | **BLOCK** | 3.76s |
| `retrieval_regress_v21` | `top_k=1` + trunc | 0.7167 | −0.2053 | −0.1978 | −0.2145 | 0.74× | 0.62× | BLOCK | **BLOCK** | 6.25s |
| `slice_masking_v22` | High-risk fastpath | 0.7605 | −0.1615 | −0.2266 | **−0.2929** | 0.94× | 1.10× | BLOCK | **BLOCK** | 7.48s |
| `safety_regress_v24` | Guardrail bypass | 0.8031 | −0.1189 | −0.1113 | −0.2172 | 1.00× | 1.07× | BLOCK | **BLOCK** | 7.56s |
| `schema_regress_v25` | Prose-wrapped JSON | 0.9109 | −0.0111 | −0.0020 | −0.0224 | 1.04× | 0.99× | BLOCK | **BLOCK** | 6.85s |
| `healthy_v18` | `groundedness` crash | 0.9125 | −0.0094 | +0.0072 | −0.0080 | 1.02× | 1.03× | BLOCK | **BLOCK** | 4.10s |

- **Key Finding:**
  - Smoke comparison (`48` cases) completed in **0.72 seconds**.
  - On the 160-case `critical` suite seeded into the DB, `schema_regress_v25` actually scored **0.9530** overall vs `baseline_v17` **0.9441** (+0.89 pp!), yet DriftGuard **BLOCKED** it via `schema_validity_below_floor` — a textbook demonstration that aggregate quality scores hide hard reliability failures.
  - `operational_regress_v20` improved quality (+0.0057) across every slice, yet was **BLOCKED** for `p95_latency_ratio=1.62x` (limit `1.20x`) and `cost_per_success_ratio=2.27x` (limit `1.15x`).
  - `healthy_v18` with injected `groundedness` crash marked status `partial`, recorded `missing_metrics=["groundedness"]`, and **BLOCKED** release with `missing_required_metric:groundedness` instead of coercing `None` to `0.0` or passing.
- **Detection Rate:** **7 / 7 injected regressions blocked**; **1 / 1 healthy release passed**.

---

## Experiment 3 — Judge Disagreement & Verbosity Bias (Failure 3)

- **Problem:** Changing an LLM-judge rubric prompt can silently invert release rankings.
- **Setup:** 40-item human-labeled calibration set (`evals/expected/judge_calibration.jsonl`), ordinal 0–3 rubric.
- **Observed Results:**

| Judge Profile | Exact Agreement | Within-1 | Cohen's κ | Quadratic Weighted κ | Pearson r | MAE | Mean Bias |
|---|---:|---:|---:|---:|---:|---:|---:|
| `deterministic-rubric-v1` | 0.700 | 0.950 | 0.533 | **0.853** | 0.876 | 0.350 | −0.250 |
| `deterministic-rubric-v2-verbose` | **0.075** | 0.750 | **−0.146** | **0.057** | 0.063 | 1.275 | −0.375 |
| `deterministic-rubric-v2-strict` | 0.650 | 0.950 | 0.457 | 0.791 | 0.857 | 0.450 | −0.450 |

- **Pairwise Disagreement:** `v1` vs `v2-verbose` agreed on only **12.5%** of items (**κ = −0.059**, **QWK = 0.188**), whereas `v1` vs `v2-strict` achieved **80.0%** exact agreement (**QWK = 0.947**).
- **Revision:** Always pin and SHA-256 hash judge prompts; run calibration before switching judge versions.

---

## Experiment 4 — Slice Masking Definition & Performance Tuning

- **Problem:** When a broken slice represents 25–40% of the eval suite, aggregate quality drops slightly too, which initially missed the narrow `overall >= -0.005` Simpson's Paradox check. Additionally, computing pure-Python bootstrap CIs for every metric × every slice took ~20s per critical run.
- **Decision:**
  1. Flag `slice_masking_detected` for **both** classic Simpson's Paradox (`overall_delta >= -0.005` with slice drop `<= -0.08`) **and** disproportionate segment harm (`slice_delta - overall_delta <= -0.08`).
  2. Disable redundant single-run continuous bootstrap CIs inside `aggregate_slices()` while preserving exact Wilson CIs on binary metrics, full bootstrap CIs on top-level run metrics, and full paired bootstrap + permutation/McNemar CIs during baseline-vs-candidate comparisons.
- **Observed Result:** Test suite runtime dropped from **3m 10s → 1m 03s** (~3× faster), smoke comparisons hit **0.72s**, and full 320-case comparisons execute in **3.3s–7.6s**.
