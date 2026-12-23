## 🛑 DriftGuard Release Gate: **BLOCK**

- **Baseline:** `baseline_v17` (`run_20261223_063244_a7ec51`)
- **Candidate:** `healthy_v18` (`run_20261223_063246_b389ee`)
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
- `missing_metric:groundedness:overall`
- `missing_required_metric:groundedness`
- `slice_regression:risk=high:quality`

### Warnings
- `minor_dip:quality:overall`

### Overall Metric Comparison
| Metric | Baseline | Candidate | Delta | 95% CI | p-value | Test |
|---|---:|---:|---:|---:|---:|---|
| `quality` | 0.9220 | 0.9125 | -0.0094 | [-0.016, -0.001] | 0.0080 | `paired_permutation` |
| `groundedness` | MISSING | MISSING | N/A | N/A | N/A | `missing` |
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
| Cost / successful task (USD) | 0.000925 | 0.000955 | 1.0324x |

### Slice Findings
| Slice | Metric | Delta | Status | Message |
|---|---|---:|---|---|
| `risk=high` | `quality` | -0.0080 | **BLOCK** | quality [risk=high] regressed -0.0080 (baseline 0.9394 -> candidate 0.9314, limit +0.0000, p=0.002997). |
