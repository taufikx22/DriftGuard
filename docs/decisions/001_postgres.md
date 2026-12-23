# ADR 001 — PostgreSQL as Primary Experiment Store (with SQLite Local Fallback)

## Status
Accepted

## Context
DriftGuard must store versioned runs, model/prompt/retriever manifests, dataset hashes, case-level results, slice aggregations, release decisions, production incidents, and artifact references with strict referential integrity (`evaluation_run_id` foreign keys). At the same time, local development, CI smoke tests, and single-container portfolio previews should start smoothly without requiring an external database daemon.

## Options Considered
1. **Flat JSON files only** — simple initially, poor analytical querying (`AVG(score)` by slice, blocked runs by prompt version, cost per success), no referential integrity.
2. **PostgreSQL only** — ideal for production concurrency, multi-worker writes, and analytical SQL, but raises setup friction for contributors running quick smoke suites without Docker.
3. **SQLAlchemy 2.0 relational schema targeting PostgreSQL 16 in production & Docker Compose, with portable SQLite fallback for local/CI quickstarts.**

## Decision
Option 3. All 16 relational tables (`projects`, `systems`, `model_versions`, `prompt_versions`, `retriever_versions`, `dataset_versions`, `evaluation_cases`, `evaluation_runs`, `evaluation_results`, `metric_results`, `slice_results`, `regression_policies`, `release_decisions`, `production_incidents`, `regression_cases`, `artifacts`) live in `src/driftguard/storage/db.py` with Alembic migration support under `alembic/`. Analytical queries in `DriftGuardRepository` use portable SQLAlchemy Core constructs verified on SQLite and compatible with PostgreSQL.

## Consequences
- Production and `docker compose up` run real PostgreSQL 16 with connection pooling (`pool_pre_ping=True`).
- Local CLI commands and `pytest` execute cleanly in seconds with zero external dependencies.
- Foreign keys are explicitly enabled on SQLite via `PRAGMA foreign_keys=ON` so referential invariants hold across both engines.
