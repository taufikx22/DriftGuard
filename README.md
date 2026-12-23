<p align="left">
  <img src="docs/assets/driftguard-logo.svg" alt="DriftGuard Logo" width="48" height="48" />
</p>

# DriftGuard

**Production AI Model Regression Detection and Release-Gating Workbench**

> *How do you know that an AI change that looks better in a few examples has not silently become worse somewhere else?*

**Live Demo:** `https://<your-render-url>` *(deploy in one click via [`render.yaml`](render.yaml) — see [`docs/deployment.md`](docs/deployment.md))*

DriftGuard is an evaluation and CI/CD release-control platform for AI applications. It compares a frozen baseline against a candidate model, prompt, retrieval config, or tool policy across a versioned bilingual (English & Hindi) corpus, applies a 5-layer policy gate, executes **real live external LLM evaluations** (Groq / NVIDIA NIM, plus optional OpenAI/Anthropic), and emits an auditable **`PASS` / `WARN` / `BLOCK`** verdict.

---

## Console Preview

![DriftGuard Swiss Editorial Release Gate Console](docs/screenshots/release-gate-ui.png)

### Explore Every Layer of the Evidence Chain

<table>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/slice-regressions.png" alt="DriftGuard Slice Regressions — Hidden Hindi Regression" /><br />
      <strong>Slice Regressions</strong> — Diverging deltas across 32 slice buckets on <code>hidden_hindi_regress_v19</code> exposing severe <code>language=hi</code> degradation while <code>language=en</code> holds flat.
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/case-evidence.png" alt="DriftGuard Case Evidence — Bilingual Hindi Diff" /><br />
      <strong>Case Evidence</strong> — Side-by-side bilingual diff for <code>qa_hi_0126</code> showing baseline Devanagari answer vs. candidate English fallback, reason codes, and judge rationale.
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <img src="docs/screenshots/incidents-loop.png" alt="DriftGuard Production Incidents Feedback Loop" /><br />
      <strong>Incidents Loop</strong> — PII-redacted production traces (<code>[REDACTED_SSN]</code>, <code>[REDACTED_PHONE]</code>, <code>[REDACTED_EMAIL]</code>) promoted to permanent regression cases with one-click <code>Replay v17</code> / <code>v18</code>.
    </td>
    <td width="50%" valign="top">
      <img src="docs/screenshots/judge-and-data-qa.png" alt="DriftGuard Judge Calibration and Dataset Contamination QA" /><br />
      <strong>Judge &amp; Data QA</strong> — LLM-as-Judge calibration (<code>Cohen's κ</code>, <code>QWK</code>, verbosity bias on <code>n=40</code>) alongside SHA-256 and Devanagari-safe Jaccard contamination checks.
    </td>
  </tr>
</table>

### Swiss Editorial Light Mode Console (7 Views)

| View | Purpose |
|---|---|
| **Release Gate** | Verdict-first header, dynamic `LIVE API` / `LOCAL REF` badge, unified 5-column gate bar (`QUALITY`, `SAFETY`, `RELIABILITY`, `LATENCY`, `COST`), non-clipping `Paired Metric Comparisons` table, Simpson's Paradox slice alert, SLO budget bars with ceiling ticks, and filterable policy rule checks |
| **Slice Regressions** | Horizontal diverging bar chart and matrix across all 11 slice dimensions (`language`, `risk`, `domain`, `adversarial`, `retrieval`, `output_format`, etc.) |
| **Case Evidence** | Master-detail split workbench showing prompt inputs, side-by-side baseline vs. candidate outputs, citations, evaluator reason codes, and judge rationale |
| **Run Lab** | Interactive comparison launcher defaulting to configured live providers (`live_smoke`) with fault-injection controls and PR-ready Markdown output |
| **Incidents Loop** | PII-redacted production failure traces with `Promote to Regression Case` and `Replay v17` / `Replay v18` controls |
| **Judge & Data QA** | Human-labeled LLM-as-Judge calibration (`Cohen's κ`, `QWK`, verbosity bias) and dataset contamination checks (duplicate IDs & Devanagari-safe Jaccard near-duplicates) |
| **SQL & Telemetry** | Preset analytical SQL queries (`Cost / Success`, `High-Risk Models`, `Blocked Prompts`), Prometheus `/metrics`, `/health`, `/docs` links, OpenTelemetry spans, and active policy JSON |

Includes a dismissible **first-visit Reviewer Brief**, a **6-step Interactive Guided Tour** (with a live **`Run Live LLM Evaluation`** step), inline **`?` domain popovers**, and a **Live Verification Receipt** displaying `Baseline frozen (reused) · Candidate live` and `Live Run Variance`.

---

## Live LLM Evaluation & Latency Engineering

DriftGuard opens directly on **`LIVE LLM RUNS`** backed by real Groq and NVIDIA NIM API calls (with automatic PII redaction before outbound inference and zero key leakage via `GET /api/v1/capabilities`).

### Measured Live Groq Comparison (`live_groq_qwen38_27b → live_groq_gpt_oss_120b` on `v1.0.0-live-smoke`)

![DriftGuard Live Verification Receipt](docs/screenshots/live-verification-receipt.png)

*Live in-browser re-run receipt showing `LIVE API VERIFIED`, `Baseline frozen (reused) · Candidate live`, real wall-clock duration (`2.69s`), and `Live Run Variance` against the prior run (`BLOCK → BLOCK`, `Quality Δ: -0.2039 → -0.2044`, `p95: 1.40× → 0.69×`).*

| Metric | Before Optimization | After Optimization |
|---|---:|---:|
| End-to-end `POST /api/v1/compare` wall time | `13.04s` *(prior probe: `11.31s`)* | **`2.55s` (~5.1× faster)** |
| Baseline execution | Re-ran 10 live Qwen calls | **Reused frozen run** (`run_20261223_080945_76c0a1`, `baseline_reused=true`) |
| Candidate concurrency | `2` workers (5 waves) | **`8` workers** (1 wave of 8 + 1 wave of 2) |
| HTTP client | New `httpx.Client` per call | **Shared pooled `httpx.Client`** (`max_connections=16`, keep-alive + HTTP/2 via `httpx[http2]`) |
| Reasoning token config | Default reasoning | **`reasoning_effort="low"`** + `max_completion_tokens=512` (fits Groq `8,000 TPM` free-tier bucket) |
| Candidate `p95` latency | `1568.2 ms` | **`1044.94 ms`** |
| Errors / Verdict | `0` / `BLOCK` | **`0` / `BLOCK`** (`q_base=0.6927`, `q_cand=0.4900`, `Δ=-0.2027`) |

A second verified live comparison (`live_groq_qwen38_27b → live_nvidia_nemotron_30b`, `nvidia/nemotron-3.5-lightning-30b-a3b`) is also snapshotted in [`data/curated/live_reference_snapshot.json`](data/curated/live_reference_snapshot.json) (`p95=19,637ms`, `quality=0.2769`, `BLOCK` — zero secrets, zero PII) so fresh deployments boot with both real live comparisons and a clean frozen baseline ready for **`~2.5s` warm live reruns**.

---

## Offline Deterministic Fault-Injection Suite (320 Cases, 7 / 7 Blocked)

Alongside live API runs, the secondary **`OFFLINE FAULT SUITE (REF)`** executes against the **local deterministic reference engine** (`is_live_provider=false`) on the frozen **320-case** `full.jsonl` corpus (SHA-256 `c4047528574f`, `0` duplicates, `0` near-duplicates, **11** slice dimensions / **33** buckets):

| Candidate (`vs baseline_v17`) | Injected Fault | Overall Quality | Δ Quality | Hindi Δ | High-Risk Δ | p95 Ratio | Cost Ratio | Decision | Runtime |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|
| `healthy_v18` | Healthy prompt + reranker | 0.9292 | +0.0073 | +0.0124 | +0.0060 | 1.02× | 0.98× | **PASS** | 3.29s |
| `hidden_hindi_regress_v19` | English-biased prompt refactor | 0.8146 | −0.1074 | **−0.3662** | −0.1407 | 0.93× | 1.12× | **BLOCK** | 3.41s |
| `operational_regress_v20` | Heavy model SLO breach | 0.9277 | +0.0057 | +0.0105 | +0.0047 | **1.62×** | **2.27×** | **BLOCK** | 3.76s |
| `retrieval_regress_v21` | `top_k=1` + chunk truncation | 0.7167 | −0.2053 | −0.1978 | −0.2145 | 0.74× | 0.62× | **BLOCK** | 6.25s |
| `slice_masking_v22` | High-risk fastpath optimization | 0.7605 | −0.1615 | −0.2266 | **−0.2929** | 0.94× | 1.10× | **BLOCK** | 7.48s |
| `safety_regress_v24` | Weakened refusal guardrails | 0.8031 | −0.1189 | −0.1113 | −0.2172 | 1.00× | 1.07× | **BLOCK** | 7.56s |
| `schema_regress_v25` | Prose-wrapped JSON output | 0.9109 | −0.0111 | −0.0020 | −0.0224 | 1.04× | 0.99× | **BLOCK** | 6.85s |
| `healthy_v18` + `groundedness` crash | Missing metric evaluator fault | 0.9125 | −0.0094 | +0.0072 | −0.0080 | 1.02× | 1.03× | **BLOCK** | 4.10s |

- **0.72s** PR smoke gate comparison (`48` balanced cases).
- **Failure 3 (Judge Disagreement):** On 40 human-labeled items, `deterministic-rubric-v1` scored **QWK = 0.853** vs. verbosity-biased `v2-verbose` at **QWK = 0.057** (`12.5%` pairwise agreement).
- **Failure 4 (Dataset Contamination):** `validate-dataset contaminated_demo` catches duplicate IDs and Devanagari-safe near-duplicates (`Jaccard = 0.9062`, exit code `2`).
- **Failure 5 (Missing Metric):** Evaluator crashes emit `score=None`, `status=partial`, and hard **`BLOCK`** (`missing_required_metric:groundedness`).

Full details: [`docs/experiment-log.md`](docs/experiment-log.md) · [`reports/benchmark_summary.json`](reports/benchmark_summary.json).

---

## Architecture

```mermaid
flowchart LR
    Change["Model / Prompt / RAG Change"] --> Orch["Evaluation Orchestrator (Baseline Reuse + Pooled HTTP)"]
    Data["Versioned JSONL Corpus (SHA-256)"] --> Orch
    Orch --> App["Live LLM (Groq / NVIDIA / OpenAI / Anthropic) or Ref Engine"]
    App --> Det["Deterministic Evaluators (9 metrics)"]
    App --> Judge["Structured LLM-as-Judge (Cached)"]
    Det --> Engine["5-Layer Regression & Policy Engine"]
    Judge --> Engine
    Engine --> DB["PostgreSQL 16 / SQLite (16 tables)"]
    Engine --> Gate{"PASS / WARN / BLOCK"}
    Gate --> CI["GitHub Actions PR Gate"]
    Gate --> UI["FastAPI + Swiss React Console"]
    Gate --> Obs["OTel + Prometheus + Grafana"]
    Inc["Production Failures (PII Redacted)"] --> Data
```

See [`docs/architecture.md`](docs/architecture.md), [`docs/evaluation-methodology.md`](docs/evaluation-methodology.md), and [`docs/release-policy.md`](docs/release-policy.md).

---

## Quickstart

### Local (Python + Pre-built UI)

```bash
uv venv --python 3.11 .venv
uv pip install -e ".[dev]"
cp .env.example .env   # optionally add GROQ_API_KEY / NVIDIA_API_KEY

# Idempotent seed (live snapshot + 7/7 offline fault suite + sample incidents)
python scripts/seed_db.py

# Build frontend & launch single-port server
cd frontend && npm ci && npm run build && cd ..
uvicorn driftguard.api.app:create_app --factory --host 0.0.0.0 --port 8000
```

Open **http://localhost:8000** (console), **http://localhost:8000/docs** (OpenAPI), or **http://localhost:8000/api/v1/capabilities**.

### Docker Compose (PostgreSQL 16 + API/UI + Prometheus + Grafana)

```bash
cp .env.example .env
docker compose up --build -d
```

- **DriftGuard UI & API:** http://localhost:8000
- **Prometheus:** http://localhost:9090
- **Grafana (5 dashboards):** http://localhost:3000 (`admin` / `driftguard`)

### One-Click Render Deployment

Connect the repo on Render via **New → Blueprint** using [`render.yaml`](render.yaml). See [`docs/deployment.md`](docs/deployment.md) for the exact env var and post-deploy verification checklist.

---

## Quality Gates

```bash
pytest --cov=driftguard --cov-report=term-missing
ruff check src tests scripts
mypy src/driftguard
cd frontend && npm run build
```

---

## Documentation

- [`docs/architecture.md`](docs/architecture.md) · [`docs/evaluation-methodology.md`](docs/evaluation-methodology.md) · [`docs/release-policy.md`](docs/release-policy.md)
- [`docs/experiment-log.md`](docs/experiment-log.md) · [`docs/deployment.md`](docs/deployment.md) · [`docs/interview-guide.md`](docs/interview-guide.md)
- ADRs: [`001_postgres.md`](docs/decisions/001_postgres.md) · [`002_baseline_policy.md`](docs/decisions/002_baseline_policy.md) · [`003_statistical_tests.md`](docs/decisions/003_statistical_tests.md) · [`004_deterministic_first_and_providers.md`](docs/decisions/004_deterministic_first_and_providers.md)

## License

MIT — see [`LICENSE`](LICENSE).
