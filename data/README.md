# Data Directory

This directory holds synthetic, non-sensitive reference data for **DriftGuard**.
No real customer data, credentials, or production PII are stored here.

- `curated/meridian_corpus.json` — 18-document bilingual (English & Hindi) enterprise policy knowledge base for the Meridian reference assistant covering billing, security, compliance, support SLAs, API specifications, HR policies, and restricted operations.
- `raw/production_incidents.jsonl` — Synthetic production failure traces used to exercise DriftGuard's continuous feedback loop (ingest → PII redaction → triage → promote to regression case → replay).
- `synthetic/` — Optional generated diagnostics and scratch datasets (e.g., contaminated dataset fixtures).

All evaluation benchmark JSONL suites live under `evals/datasets/` and are versioned via SHA-256 content hashes recorded on every `EvaluationRunRecord`.
