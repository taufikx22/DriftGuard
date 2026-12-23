# Interview Defense Guide — DriftGuard

Use this sheet to defend every engineering decision cleanly during ML Engineer, AI Engineer, Data/Analytics Engineer, and Platform/SWE interviews.

## Core Narrative (30 seconds)
"DriftGuard is a production-oriented AI evaluation and release-gating platform — not another LLM wrapper. It solves the core deployment problem: *how do you know a prompt, model, or retrieval change that improves aggregate score hasn't silently regressed a critical slice, broken structured outputs, leaked PII, or blown up latency and cost?* It runs a versioned bilingual corpus across a 5-layer policy engine (hard floors, practical thresholds, paired statistical tests, critical-slice/Simpson's Paradox detection, and operational SLOs), persists full provenance in a 16-table PostgreSQL schema, closes the loop from production failures into permanent regression cases, and blocks bad PRs in GitHub Actions."

## Top Questions & Crisp Answers

### 1. Why not just pick the model with the highest average benchmark score?
Aggregate averages hide slice regressions (Simpson's Paradox). In DriftGuard's `hidden_hindi_regress_v19` and `slice_masking_v22` exercises, the candidate improves or maintains overall/English quality while severely degrading Hindi or high-risk slices. Separating `QUALITY`, `SAFETY`, `RELIABILITY`, `LATENCY`, and `COST` plus per-slice policies prevents bad averages from shipping.

### 2. Why deterministic evaluators before LLM-as-Judge?
Deterministic checks (JSON schema via Pydantic, exact tool args, prohibited tools, fabricated citation detection, regex PII leaks, numeric consistency) are cheaper, faster, and reproducible. LLM judges exhibit verbosity bias — DriftGuard proves this empirically with `deterministic-rubric-v2-verbose` vs human labels (`evals/expected/judge_calibration.jsonl`), reporting Cohen's κ, quadratic weighted κ, and mean bias.

### 3. How do you know a regression is real and not evaluation noise?
Every baseline/candidate comparison runs on the **exact same SHA-256-frozen dataset** (enforced by a hash guard that rejects mismatches). Because observations are paired per case, we use **paired** tests matched to each metric's distribution: exact two-sided **McNemar's test** (log-space binomial) for binary outcomes, **paired sign-flip permutation test** + **paired bootstrap 95% CI** for continuous metrics, and Wilson score CIs for single-run proportions.

### 4. What happens if an evaluator crashes mid-run?
Never silently impute `0.0` or skip the check. DriftGuard records `score=None`, `error="..."`, increments `driftguard_evaluator_errors_total`, adds the metric to `missing_metrics`, marks the run `partial`, and **hard-BLOCKS** the release with `missing_required_metric:<name>`.

### 5. What about cost engineering?
Deterministic evaluators run first at negligible cost. `LLMJudgeEvaluator` supports selective routing (`routing: selective` skips routine structured cases) and content-addressed SHA-256 caching keyed by `(evaluator, version, case_id, output, judge_model)`. Runs track `cost_per_case`, `cost_per_success_usd`, and `cost_by_evaluator`.

### 6. How does the production feedback loop work?
Production failures ingested via CLI or `POST /api/v1/incidents` pass through `redact_pii()` before storage, get triaged (`new -> confirmed -> converted`), become permanent regression `EvalCase` objects with version tracking (`v1.1.0-rc`), and can be replayed against `baseline_v17` vs `healthy_v18` to prove the fix holds forever in CI.

### 7. Why PostgreSQL + SQLite duality, and why no Kubernetes?
SQLAlchemy 2.0 keeps a clean 16-table schema identical across PostgreSQL 16 (prod / Docker Compose) and SQLite (fast local/CI). Kubernetes would be unnecessary operational complexity for a single-service evaluation orchestrator; a multi-stage non-root Docker container + Render/Railway blueprint deploys reliably in minutes.

### 8. Can an evaluation suite guarantee an AI system is safe?
No. It provides reproducible evidence over a defined distribution and threat model. Production observability, red teaming, periodic human calibration, and continuous incident-to-regression promotion remain essential.
