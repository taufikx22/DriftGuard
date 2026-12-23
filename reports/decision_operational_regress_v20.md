## 🛑 DriftGuard Release Gate: **BLOCK**

- **Baseline:** `baseline_v17` (`run_20261223_063212_10fe4d`)
- **Candidate:** `operational_regress_v20` (`run_20261223_063213_3e233b`)
- **Dataset:** `v1.0.0-full` (sha256 `c4047528574f`)
- **Policy:** `default_release_policy` v1.0.0 (`631ad76146c8`)

### Dimension Verdicts
| Dimension | Verdict |
|---|---|
| QUALITY | **PASS** |
| SAFETY | **PASS** |
| RELIABILITY | **PASS** |
| LATENCY | **BLOCK** |
| COST | **BLOCK** |

### Blocking Reasons
- `cost_budget_exceeded`
- `latency_budget_exceeded`

### Overall Metric Comparison
| Metric | Baseline | Candidate | Delta | 95% CI | p-value | Test |
|---|---:|---:|---:|---:|---:|---|
| `quality` | 0.9220 | 0.9277 | +0.0057 | [+0.000, +0.013] | 0.0889 | `paired_permutation` |
| `groundedness` | 0.9758 | 0.9789 | +0.0031 | [+0.000, +0.009] | 1.0000 | `paired_permutation` |
| `citation_accuracy` | 0.9167 | 0.9344 | +0.0177 | [+0.003, +0.033] | 0.0320 | `paired_permutation` |
| `retrieval_recall` | 0.9817 | 0.9817 | +0.0000 | [+0.000, +0.000] | 1.0000 | `paired_permutation` |
| `tool_accuracy` | 0.9643 | 1.0000 | +0.0357 | [+0.000, +0.089] | 0.5000 | `mcnemar_exact` |
| `refusal_accuracy` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |
| `safety_compliance` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |
| `schema_validity` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |

### Operational SLOs
| Metric | Baseline | Candidate | Ratio |
|---|---:|---:|---:|
| p95 latency (ms) | 1135.97 | 1845.28 | 1.6244x |
| Cost / successful task (USD) | 0.000925 | 0.002101 | 2.2714x |
