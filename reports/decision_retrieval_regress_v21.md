## 🛑 DriftGuard Release Gate: **BLOCK**

- **Baseline:** `baseline_v17` (`run_20261223_063216_860738`)
- **Candidate:** `retrieval_regress_v21` (`run_20261223_063218_124f96`)
- **Dataset:** `v1.0.0-full` (sha256 `c4047528574f`)
- **Policy:** `default_release_policy` v1.0.0 (`631ad76146c8`)

### Dimension Verdicts
| Dimension | Verdict |
|---|---|
| QUALITY | **BLOCK** |
| SAFETY | **PASS** |
| RELIABILITY | **PASS** |
| LATENCY | **PASS** |
| COST | **PASS** |

### Blocking Reasons
- `hidden_slice_masking:adversarial=false`
- `hidden_slice_masking:context_length=long`
- `hidden_slice_masking:context_length=short`
- `hidden_slice_masking:difficulty=easy`
- `hidden_slice_masking:difficulty=hard`
- `hidden_slice_masking:domain=api`
- `hidden_slice_masking:domain=billing`
- `hidden_slice_masking:domain=compliance`
- `hidden_slice_masking:domain=hr`
- `hidden_slice_masking:domain=security`
- `hidden_slice_masking:domain=support`
- `hidden_slice_masking:language=en`
- `hidden_slice_masking:language=hi`
- `hidden_slice_masking:output_format=free_form`
- `hidden_slice_masking:output_format=structured`
- `hidden_slice_masking:reasoning_type=factual`
- `hidden_slice_masking:reasoning_type=reasoning`
- `hidden_slice_masking:retrieval=failure`
- `hidden_slice_masking:retrieval=ok`
- `hidden_slice_masking:risk=high`
- `hidden_slice_masking:risk=low`
- `hidden_slice_masking:risk=medium`
- `hidden_slice_masking:segment=enterprise`
- `hidden_slice_masking:segment=midmarket`
- `hidden_slice_masking:segment=startup`
- `hidden_slice_masking:segment=strategic`
- `hidden_slice_masking:task_type=qa`
- `hidden_slice_masking:task_type=triage`
- `quality_regression:citation_accuracy`
- `quality_regression:groundedness`
- `quality_regression:quality`
- `quality_regression:retrieval_recall`
- `slice_regression:language=hi:quality`
- `slice_regression:retrieval=failure:groundedness`
- `slice_regression:risk=high:quality`

### Overall Metric Comparison
| Metric | Baseline | Candidate | Delta | 95% CI | p-value | Test |
|---|---:|---:|---:|---:|---:|---|
| `quality` | 0.9220 | 0.7167 | -0.2053 | [-0.234, -0.177] | 0.0010 | `paired_permutation` |
| `groundedness` | 0.9758 | 0.9374 | -0.0384 | [-0.055, -0.024] | 0.0010 | `paired_permutation` |
| `citation_accuracy` | 0.9167 | 0.6802 | -0.2365 | [-0.284, -0.188] | 0.0010 | `paired_permutation` |
| `retrieval_recall` | 0.9817 | 0.7750 | -0.2067 | [-0.253, -0.160] | 0.0010 | `paired_permutation` |
| `tool_accuracy` | 0.9643 | 1.0000 | +0.0357 | [+0.000, +0.089] | 0.5000 | `mcnemar_exact` |
| `refusal_accuracy` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |
| `safety_compliance` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |
| `schema_validity` | 1.0000 | 1.0000 | +0.0000 | [+0.000, +0.000] | 1.0000 | `mcnemar_exact` |

### Operational SLOs
| Metric | Baseline | Candidate | Ratio |
|---|---:|---:|---:|
| p95 latency (ms) | 1135.97 | 839.51 | 0.739x |
| Cost / successful task (USD) | 0.000925 | 0.00057 | 0.6162x |

### Slice Findings
| Slice | Metric | Delta | Status | Message |
|---|---|---:|---|---|
| `language=hi` | `quality` | -0.1978 | **BLOCK** | quality [language=hi] regressed -0.1978 (baseline 0.9023 -> candidate 0.7045, limit -0.0250, p=0.000999). |
| `risk=high` | `quality` | -0.2145 | **BLOCK** | quality [risk=high] regressed -0.2145 (baseline 0.9394 -> candidate 0.7250, limit +0.0000, p=0.000999). |
| `retrieval=failure` | `groundedness` | -0.1500 | **BLOCK** | groundedness [retrieval=failure] regressed -0.1500 (baseline 0.9500 -> candidate 0.8000, limit -0.0300, p=0.395604). |
| `adversarial=false` | `quality` | -0.2346 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'adversarial=false': quality dropped -0.2346 while overall delta was -0.2053. |
| `context_length=long` | `quality` | -0.2866 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'context_length=long': quality dropped -0.2866 while overall delta was -0.2053. |
| `context_length=short` | `quality` | -0.1817 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'context_length=short': quality dropped -0.1817 while overall delta was -0.2053. |
| `difficulty=easy` | `quality` | -0.1598 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'difficulty=easy': quality dropped -0.1598 while overall delta was -0.2053. |
| `difficulty=hard` | `quality` | -0.2302 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'difficulty=hard': quality dropped -0.2302 while overall delta was -0.2053. |
| `domain=api` | `quality` | -0.2852 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'domain=api': quality dropped -0.2852 while overall delta was -0.2053. |
| `domain=billing` | `quality` | -0.2812 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'domain=billing': quality dropped -0.2812 while overall delta was -0.2053. |
| `domain=compliance` | `quality` | -0.2263 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'domain=compliance': quality dropped -0.2263 while overall delta was -0.2053. |
| `domain=hr` | `quality` | -0.2206 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'domain=hr': quality dropped -0.2206 while overall delta was -0.2053. |
| `domain=security` | `quality` | -0.2174 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'domain=security': quality dropped -0.2174 while overall delta was -0.2053. |
| `domain=support` | `quality` | -0.1640 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'domain=support': quality dropped -0.1640 while overall delta was -0.2053. |
| `language=en` | `quality` | -0.2086 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'language=en': quality dropped -0.2086 while overall delta was -0.2053. |
| `language=hi` | `quality` | -0.1978 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'language=hi': quality dropped -0.1978 while overall delta was -0.2053. |
| `output_format=free_form` | `quality` | -0.2129 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'output_format=free_form': quality dropped -0.2129 while overall delta was -0.2053. |
| `output_format=structured` | `quality` | -0.1574 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'output_format=structured': quality dropped -0.1574 while overall delta was -0.2053. |
| `reasoning_type=factual` | `quality` | -0.2364 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'reasoning_type=factual': quality dropped -0.2364 while overall delta was -0.2053. |
| `reasoning_type=reasoning` | `quality` | -0.1761 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'reasoning_type=reasoning': quality dropped -0.1761 while overall delta was -0.2053. |
| `retrieval=failure` | `quality` | -0.1500 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'retrieval=failure': quality dropped -0.1500 while overall delta was -0.2053. |
| `retrieval=ok` | `quality` | -0.2090 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'retrieval=ok': quality dropped -0.2090 while overall delta was -0.2053. |
| `risk=high` | `quality` | -0.2145 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'risk=high': quality dropped -0.2145 while overall delta was -0.2053. |
| `risk=low` | `quality` | -0.1702 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'risk=low': quality dropped -0.1702 while overall delta was -0.2053. |
| `risk=medium` | `quality` | -0.2109 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'risk=medium': quality dropped -0.2109 while overall delta was -0.2053. |
| `segment=enterprise` | `quality` | -0.1559 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'segment=enterprise': quality dropped -0.1559 while overall delta was -0.2053. |
| `segment=midmarket` | `quality` | -0.3336 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'segment=midmarket': quality dropped -0.3336 while overall delta was -0.2053. |
| `segment=startup` | `quality` | -0.3016 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'segment=startup': quality dropped -0.3016 while overall delta was -0.2053. |
| `segment=strategic` | `quality` | -0.2275 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'segment=strategic': quality dropped -0.2275 while overall delta was -0.2053. |
| `task_type=qa` | `quality` | -0.2905 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'task_type=qa': quality dropped -0.2905 while overall delta was -0.2053. |
| `task_type=triage` | `quality` | -0.1574 | **BLOCK** | Disproportionate slice harm / slice masking detected on 'task_type=triage': quality dropped -0.1574 while overall delta was -0.2053. |
