# DriftGuard Architecture

## System Overview

DriftGuard treats AI release gating as a reproducible evidence pipeline rather than ad-hoc prompt inspection:

```mermaid
flowchart TD
    Dev["Git / Developer Change (Model, Prompt, Retriever, Policy)"] --> Orch["Evaluation Orchestrator"]
    Dataset["Versioned JSONL Corpus + SHA-256 Hash"] --> Orch
    Orch --> Runner["Parallel Runner + Retry/Backoff"]
    Runner --> Sys["System Under Test (Local Reference or Live LLM API)"]
    Sys --> Det["Deterministic Evaluators (8 plugins)"]
    Sys --> Judge["Structured LLM-as-Judge (Cached + Selective Routing)"]
    Det --> Norm["Metrics, Slice Rollups & Missing-Metric Audit"]
    Judge --> Norm
    Norm --> DB["PostgreSQL / SQLite (16 tables) + Artifact Store"]
    Norm --> Reg["5-Layer Regression & Policy Engine"]
    Reg --> Dec{"PASS / WARN / BLOCK"}
    Dec --> CI["GitHub Actions PR Gate"]
    Dec --> UI["FastAPI + React Console"]
    Dec --> Obs["OpenTelemetry + Prometheus + Grafana"]
    Prod["Production Failures (PII Redacted)"] --> Inc["Incident Triage & Promotion"]
    Inc --> Dataset
```

## Module Map

| Package | Responsibility |
|---|---|
| `driftguard.domain` | Strict Pydantic contracts for cases, outputs, rubrics, slices, comparisons, decisions, and incidents |
| `driftguard.datasets` | JSONL loader, registry, canonical SHA-256 versioning, Devanagari-safe near-duplicate contamination checks |
| `driftguard.models` | Versioned prompts, BM25 retriever (English + Hindi), local reference assistant, live OpenAI/Anthropic HTTP adapters |
| `driftguard.evaluators` | Plugin registry (`@register_evaluator`), content-addressed cache, 9 deterministic evaluators, structured LLM judge |
| `driftguard.metrics` | Latency percentiles, cost engineering rollups, slice aggregations, McNemar/permutation/bootstrap/kappa tests |
| `driftguard.regression` | YAML policy loader, 5-layer detector, Simpson's Paradox slice-masking guard, Markdown/JSON decision reports |
| `driftguard.runners` | Exponential backoff retries, batch & bounded parallel executors, 14-step orchestrator, fault injection, judge calibration |
| `driftguard.storage` | 16-table SQLAlchemy 2.0 schema (PostgreSQL 16 + SQLite), analytical SQL repository, content-addressed artifact store |
| `driftguard.incidents` | PII-redacted production trace importer, regression case builder, replay harness |
| `driftguard.observability` | OpenTelemetry spans + dedicated Prometheus metrics registry |
| `driftguard.api` | FastAPI service with API-key write auth, CORS, security headers, `/health`, `/ready`, `/metrics`, SPA static serving |
| `driftguard.cli` | Typer + Rich CLI (`run`, `compare`, `validate-dataset`, `judge-calibration`, `incidents`, `history`, `analytics`) |

## Key Invariants

1. **Frozen dataset parity:** `run_regression_checks()` rejects any comparison where `baseline.dataset_hash != candidate.dataset_hash`.
2. **No silent zero-fill on missing data:** Evaluator crashes record `score=None`, `error="..."`, append to `missing_metrics`, and trigger hard `BLOCK` under `block_on_missing_metric: true`.
3. **No single-metric masking:** Overall quality never overrides a safety violation, schema failure, critical-slice dip, or operational SLO breach.
4. **Full provenance:** Every `evaluation_run_id` records model, prompt hash, retriever/reranker/top-k, dataset hash, git commit SHA, judge model, evaluator versions, and random seed.
5. **PII defense in depth:** Incident ingestion and live outbound LLM calls pass through `redact_pii()` before storage or external transport.
