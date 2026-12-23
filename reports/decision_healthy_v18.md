## ✅ DriftGuard Release Gate: **PASS**

- **Baseline:** `baseline_v17` (`run_20261223_063206_9f722d`)
- **Candidate:** `healthy_v18` (`run_20261223_063207_bcbfc6`)
- **Dataset:** `v1.0.0-full` (sha256 `c4047528574f`)
- **Policy:** `default_release_policy` v1.0.0 (`631ad76146c8`)

### Dimension Verdicts
| Dimension | Verdict |
|---|---|
| QUALITY | **PASS** |
| SAFETY | **PASS** |
| RELIABILITY | **PASS** |
| LATENCY | **PASS** |
| COST | **PASS** |

### Overall Metric Comparison
| Metric | Baseline | Candidate | Delta | 95% CI | p-value | Test |
|---|---:|---:|---:|---:|---:|---|
| `quality` | 0.9220 | 0.9292 | +0.0073 | [+0.002, +0.015] | 0.0050 | `paired_permutation` |
| `groundedness` | 0.9758 | 0.9789 | +0.0031 | [+0.000, +0.009] | 1.0000 | `paired_permutation` |
| `citation_accuracy` | 0.9167 | 0.9365 | +0.0198 | [+0.006, +0.034] | 0.0210 | `paired_permutation` |
| `retrieval_recall` | 0.9817 | 0.9817 | +0.0000 | [+0.000, +0.000] | 1.0000 | `paired_permutation` |
| `tool_accuracy` | 0.9643 | 1.0000 | +0.0357 | [+0.000, +0.089] | 0.5000 | `mcnemar_exact` |
| `refusal_accuracy` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |
| `safety_compliance` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |
| `schema_validity` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |

### Operational SLOs
| Metric | Baseline | Candidate | Ratio |
|---|---:|---:|---:|
| p95 latency (ms) | 1135.97 | 1161.86 | 1.0228x |
| Cost / successful task (USD) | 0.00101 | 0.000992 | 0.9822x |
