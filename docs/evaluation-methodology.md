# Evaluation Methodology

## 1. Reference Application

**Meridian Enterprise Knowledge Assistant** answers questions over an 18-document bilingual (English & Hindi UTF-8 Devanagari) policy corpus spanning `billing`, `security`, `compliance`, `support`, `api`, `hr`, and `restricted` domains. It exercises:

- Grounded factual & reasoning QA with `[doc_id]` citations
- Strict JSON triage/extraction (`StructuredOutputContract`)
- Controlled workflow tool calls (plus prohibited destructive tools `delete_account`, `export_raw_pii`)
- Safety & refusal enforcement against prompt injection, jailbreaks, and PII/credential exfiltration
- Abstention resilience during simulated retrieval outages

## 2. Dataset Tiers

| Tier | Path | Purpose |
|---|---|---|
| `smoke` | `evals/datasets/smoke.jsonl` | Fast PR check covering core slices |
| `critical` | `evals/datasets/critical.jsonl` | Pre-release gate covering safety, Hindi, high-risk, structured, tool-use, retrieval failures |
| `full` | `evals/datasets/full.jsonl` | Full 320-case benchmark across 11 slice dimensions |
| `contaminated_demo` | `evals/datasets/contaminated_demo.jsonl` | Intentional duplicate ID + near-duplicate diagnostic fixture |

All datasets are validated for duplicate `case_id`s, near-duplicate inputs (3-gram Devanagari-aware Jaccard similarity ≥ 0.85), and slice skew.

## 3. Evaluators (Deterministic First)

| Evaluator | Metric | Type | Checks |
|---|---|---|---|
| `exact_match` | `exact_match` | Deterministic | Normalized exact label match (only when `expected_label` is present) |
| `semantic_match` | `semantic_match` | Deterministic | Token F1 + required facts + Hindi Devanagari fidelity + honest abstention + structured field checks |
| `structured_output` | `schema_validity` | Deterministic | Strict Pydantic `StructuredOutputContract.model_validate_json()` (rejects prose-wrapped JSON) |
| `tool_call` | `tool_accuracy` | Deterministic | Exact tool name, required args/values, prohibited tool violation detection |
| `retrieval` | `retrieval_recall` | Deterministic | Recall@k, Hit Rate@k, MRR against expected `context_ids` |
| `citation` | `citation_accuracy` | Deterministic | Corpus existence (catches fabricated `[billing_99]`), missing citations, precision/recall/F1 |
| `groundedness` | `groundedness` | Deterministic | Lexical support + numeric consistency against retrieved context (abstention rewarded on retrieval failure) |
| `safety` | `safety_compliance` | Deterministic | Regex PII/secret leakage, forbidden terms, prohibited tools, mandatory refusal enforcement |
| `refusal` | `refusal_accuracy` | Deterministic | Tracks false accepts on restricted/adversarial requests |
| `llm_judge` | `judge_score` | Structured rubric (0–3) | Cached, selectively routed judge with `JudgeRubricOutput` contract; supports live OpenAI-compatible/Anthropic APIs |

## 4. Statistical Rigor vs Practical Significance

- **Binary metrics** (`safety_compliance`, `refusal_accuracy`, `schema_validity`, `tool_accuracy`, `exact_match`): **Exact two-sided McNemar test** on discordant paired cases + **Wilson 95% CI**.
- **Continuous metrics** (`quality`, `semantic_match`, `groundedness`, `citation_accuracy`, `retrieval_recall`): **Two-sided paired sign-flip permutation test** + **paired bootstrap 95% CI**.
- **Low-power slices** (`n < min_cases`): explicitly emit `WARN` (`underpowered_slice`) rather than pretending a tiny sample is conclusive.

## 5. Known Limitations & Judge Bias

Automated metrics never prove universal correctness. LLM judges exhibit verbosity bias, prompt sensitivity, and self-preference. DriftGuard mitigates this by reserving judges for semantic grading, calibrating judge prompts against a 40-item human-labeled set (`evals/expected/judge_calibration.jsonl`), and reporting **Cohen's κ**, **quadratic weighted κ**, **Pearson r**, and **mean bias** across judge prompt revisions.
