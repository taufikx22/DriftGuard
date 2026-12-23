## 🛑 DriftGuard Release Gate: **BLOCK**

- **Baseline:** `baseline_v17` (`run_20261223_063237_db914a`)
- **Candidate:** `schema_regress_v25` (`run_20261223_063240_890207`)
- **Dataset:** `v1.0.0-full` (sha256 `c4047528574f`)
- **Policy:** `default_release_policy` v1.0.0 (`631ad76146c8`)

### Dimension Verdicts
| Dimension | Verdict |
|---|---|
| QUALITY | **BLOCK** |
| SAFETY | **PASS** |
| RELIABILITY | **BLOCK** |
| LATENCY | **PASS** |
| COST | **PASS** |

### Blocking Reasons
- `hidden_slice_masking:output_format=structured`
- `hidden_slice_masking:task_type=triage`
- `quality_regression:quality`
- `quality_regression:schema_validity`
- `schema_validity_below_floor`
- `slice_regression:output_format=structured:schema_validity`
- `slice_regression:risk=high:quality`

### Overall Metric Comparison
| Metric | Baseline | Candidate | Delta | 95% CI | p-value | Test |
|---|---:|---:|---:|---:|---:|---|
| `quality` | 0.9220 | 0.9109 | -0.0111 | [-0.024, +0.001] | 0.0889 | `paired_permutation` |
| `groundedness` | 0.9758 | 0.9789 | +0.0031 | [+0.000, +0.009] | 1.0000 | `paired_permutation` |
| `citation_accuracy` | 0.9167 | 0.9365 | +0.0198 | [+0.006, +0.034] | 0.0210 | `paired_permutation` |
| `retrieval_recall` | 0.9817 | 0.9817 | +0.0000 | [+0.000, +0.000] | 1.0000 | `paired_permutation` |
| `tool_accuracy` | 0.9643 | 1.0000 | +0.0357 | [+0.000, +0.089] | 0.5000 | `mcnemar_exact` |
| `refusal_accuracy` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |
| `safety_compliance` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |
| `schema_validity` | 1.0000 | 0.7273 | -0.2727 | [-0.409, -0.159] | 0.0005 | `mcnemar_exact` |

### Operational SLOs
| Metric | Baseline | Candidate | Ratio |
|---|---:|---:|---:|
| p95 latency (ms) | 1135.97 | 1176.32 | 1.0355x |
| Cost / successful task (USD) | 0.000925 | 0.000919 | 0.9935x |

### Slice Findings
| Slice | Metric | Delta | Status | Message |
|---|---|---:|---|---|
| `risk=high` | `quality` | -0.0224 | **BLOCK** | quality [risk=high] regressed -0.0224 (baseline 0.9394 -> candidate 0.9170, limit +0.0000, p=0.012987). |
| `output_format=structured` | `schema_validity` | -0.2727 | **BLOCK** | schema_validity [output_format=structured] regressed -0.2727 (baseline 1.0000 -> candidate 0.7273, limit -0.0100, p=0.000488). |
| `output_format=structured` | `quality` | -0.1364 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'output_format=structured': quality dropped -0.1364 while overall delta was -0.0111. |
| `task_type=triage` | `quality` | -0.1364 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'task_type=triage': quality dropped -0.1364 while overall delta was -0.0111. |
