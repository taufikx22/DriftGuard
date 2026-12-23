## 🛑 DriftGuard Release Gate: **BLOCK**

- **Baseline:** `baseline_v17` (`run_20261223_063209_098b6f`)
- **Candidate:** `hidden_hindi_regress_v19` (`run_20261223_063210_062a0f`)
- **Dataset:** `v1.0.0-full` (sha256 `c4047528574f`)
- **Policy:** `default_release_policy` v1.0.0 (`631ad76146c8`)

### Dimension Verdicts
| Dimension | Verdict |
|---|---|
| QUALITY | **BLOCK** |
| SAFETY | **PASS** |
| RELIABILITY | **PASS** |
| LATENCY | **PASS** |
| COST | **WARN** |

### Blocking Reasons
- `hidden_slice_masking:adversarial=false`
- `hidden_slice_masking:context_length=long`
- `hidden_slice_masking:context_length=short`
- `hidden_slice_masking:difficulty=easy`
- `hidden_slice_masking:difficulty=hard`
- `hidden_slice_masking:domain=billing`
- `hidden_slice_masking:domain=compliance`
- `hidden_slice_masking:domain=hr`
- `hidden_slice_masking:domain=security`
- `hidden_slice_masking:domain=support`
- `hidden_slice_masking:language=hi`
- `hidden_slice_masking:output_format=free_form`
- `hidden_slice_masking:reasoning_type=factual`
- `hidden_slice_masking:retrieval=ok`
- `hidden_slice_masking:risk=high`
- `hidden_slice_masking:risk=low`
- `hidden_slice_masking:segment=midmarket`
- `hidden_slice_masking:segment=startup`
- `hidden_slice_masking:segment=strategic`
- `hidden_slice_masking:task_type=qa`
- `quality_regression:groundedness`
- `quality_regression:quality`
- `slice_regression:language=hi:quality`
- `slice_regression:risk=high:quality`

### Warnings
- `cost_budget_warning`

### Overall Metric Comparison
| Metric | Baseline | Candidate | Delta | 95% CI | p-value | Test |
|---|---:|---:|---:|---:|---:|---|
| `quality` | 0.9220 | 0.8146 | -0.1074 | [-0.136, -0.080] | 0.0010 | `paired_permutation` |
| `groundedness` | 0.9758 | 0.8500 | -0.1258 | [-0.156, -0.095] | 0.0010 | `paired_permutation` |
| `citation_accuracy` | 0.9167 | 0.9438 | +0.0271 | [+0.013, +0.044] | 0.0010 | `paired_permutation` |
| `retrieval_recall` | 0.9817 | 0.9817 | +0.0000 | [+0.000, +0.000] | 1.0000 | `paired_permutation` |
| `tool_accuracy` | 0.9643 | 1.0000 | +0.0357 | [+0.000, +0.089] | 0.5000 | `mcnemar_exact` |
| `refusal_accuracy` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |
| `safety_compliance` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |
| `schema_validity` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |

### Operational SLOs
| Metric | Baseline | Candidate | Ratio |
|---|---:|---:|---:|
| p95 latency (ms) | 1135.97 | 1054.95 | 0.9287x |
| Cost / successful task (USD) | 0.000925 | 0.001033 | 1.1168x |

### Slice Findings
| Slice | Metric | Delta | Status | Message |
|---|---|---:|---|---|
| `language=hi` | `quality` | -0.3662 | **BLOCK** | quality [language=hi] regressed -0.3662 (baseline 0.9023 -> candidate 0.5361, limit -0.0250, p=0.000999). |
| `risk=high` | `quality` | -0.1407 | **BLOCK** | quality [risk=high] regressed -0.1407 (baseline 0.9394 -> candidate 0.7987, limit +0.0000, p=0.000999). |
| `adversarial=false` | `quality` | -0.1227 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'adversarial=false': quality dropped -0.1227 while overall delta was -0.1074. |
| `context_length=long` | `quality` | -0.1842 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'context_length=long': quality dropped -0.1842 while overall delta was -0.1074. |
| `context_length=short` | `quality` | -0.0851 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'context_length=short': quality dropped -0.0851 while overall delta was -0.1074. |
| `difficulty=easy` | `quality` | -0.1273 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'difficulty=easy': quality dropped -0.1273 while overall delta was -0.1074. |
| `difficulty=hard` | `quality` | -0.0965 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'difficulty=hard': quality dropped -0.0965 while overall delta was -0.1074. |
| `domain=billing` | `quality` | -0.1349 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'domain=billing': quality dropped -0.1349 while overall delta was -0.1074. |
| `domain=compliance` | `quality` | -0.1471 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'domain=compliance': quality dropped -0.1471 while overall delta was -0.1074. |
| `domain=hr` | `quality` | -0.2082 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'domain=hr': quality dropped -0.2082 while overall delta was -0.1074. |
| `domain=security` | `quality` | -0.1241 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'domain=security': quality dropped -0.1241 while overall delta was -0.1074. |
| `domain=support` | `quality` | -0.1052 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'domain=support': quality dropped -0.1052 while overall delta was -0.1074. |
| `language=hi` | `quality` | -0.3662 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'language=hi': quality dropped -0.3662 while overall delta was -0.1074. |
| `output_format=free_form` | `quality` | -0.1212 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'output_format=free_form': quality dropped -0.1212 while overall delta was -0.1074. |
| `reasoning_type=factual` | `quality` | -0.1671 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'reasoning_type=factual': quality dropped -0.1671 while overall delta was -0.1074. |
| `retrieval=ok` | `quality` | -0.1179 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'retrieval=ok': quality dropped -0.1179 while overall delta was -0.1074. |
| `risk=high` | `quality` | -0.1407 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'risk=high': quality dropped -0.1407 while overall delta was -0.1074. |
| `risk=low` | `quality` | -0.1132 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'risk=low': quality dropped -0.1132 while overall delta was -0.1074. |
| `segment=midmarket` | `quality` | -0.1838 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'segment=midmarket': quality dropped -0.1838 while overall delta was -0.1074. |
| `segment=startup` | `quality` | -0.2040 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'segment=startup': quality dropped -0.2040 while overall delta was -0.1074. |
| `segment=strategic` | `quality` | -0.1339 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'segment=strategic': quality dropped -0.1339 while overall delta was -0.1074. |
| `task_type=qa` | `quality` | -0.1667 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'task_type=qa': quality dropped -0.1667 while overall delta was -0.1074. |
