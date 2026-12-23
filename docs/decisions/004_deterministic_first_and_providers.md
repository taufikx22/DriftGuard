# ADR 004 — Deterministic-First Evaluators and Honest Provider Mode

## Status
Accepted

## Context
LLM-as-Judge calls are expensive, slow, and vulnerable to verbosity/self-preference bias. Relying on an LLM judge to check JSON syntax, tool arguments, PII leaks, or citation ID existence adds cost and nondeterminism without benefit. Additionally, external reviewers and CI jobs must be able to run DriftGuard immediately without paying for or exposing LLM API keys.

## Decision
1. **Deterministic-first evaluation:** Eight deterministic evaluators (`exact_match`, `semantic_match`, `structured_output`, `tool_call`, `retrieval`, `citation`, `groundedness`, `safety`, plus `refusal`) run first at effectively zero marginal cost.
2. **Selective judge routing & caching:** `LLMJudgeEvaluator` runs only on applicable cases when `routing: selective` and caches immutable results by SHA-256 `(evaluator, version, case_id, output, judge_model)`.
3. **Dual provider architecture:**
   - Default zero-credential **local reference runner** executes real BM25 retrieval (with Unicode Devanagari-safe Hindi tokenization), prompt rules, structured JSON formatting, tool calling, and refusal logic over `data/curated/meridian_corpus.json`.
   - Optional **live HTTP adapters** (`openai_compatible` and `anthropic`) evaluate real LLM endpoints with automatic PII redaction prior to outbound calls.
4. **Truthful labeling:** Every `EvaluationRunRecord` explicitly records `is_live_provider`, `model_provider`, `judge_model`, and `injected_fault` so local reference benchmarks are never misrepresented as third-party API model benchmarks.
