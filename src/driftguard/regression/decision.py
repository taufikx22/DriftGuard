"""Release decision assembly and Markdown/JSON report rendering."""

from __future__ import annotations

import uuid

from driftguard.domain import (
    DecisionStatus,
    EvaluationRunRecord,
    ReleaseDecisionReport,
)
from driftguard.regression.detector import run_regression_checks
from driftguard.regression.policy import ReleasePolicy


def evaluate_release(
    baseline: EvaluationRunRecord,
    candidate: EvaluationRunRecord,
    policy: ReleasePolicy,
    baseline_reused: bool = False,
) -> ReleaseDecisionReport:
    """Compare baseline vs candidate under policy and produce a machine-readable release decision."""
    if baseline.run_id == candidate.run_id:
        raise ValueError("Baseline and candidate run_id cannot be identical.")

    (
        checks,
        metric_comparisons,
        slice_comparisons,
        operational_summary,
        dimension_verdicts,
        slice_masking_detected,
        masked_slices,
    ) = run_regression_checks(baseline, candidate, policy)

    block_checks = [c for c in checks if c.status == DecisionStatus.BLOCK]
    warn_checks = [c for c in checks if c.status == DecisionStatus.WARN]

    if block_checks:
        decision = DecisionStatus.BLOCK
    elif warn_checks:
        decision = DecisionStatus.WARN
    else:
        decision = DecisionStatus.PASS

    reasons = sorted({c.reason_code for c in block_checks})
    warnings = sorted({c.reason_code for c in warn_checks})

    return ReleaseDecisionReport(
        decision_id=f"dec_{uuid.uuid4().hex[:12]}",
        decision=decision,
        baseline_run_id=baseline.run_id,
        candidate_run_id=candidate.run_id,
        baseline_version=baseline.system_manifest.system_version,
        candidate_version=candidate.system_manifest.system_version,
        dataset_version=candidate.dataset_meta.dataset_version,
        dataset_hash=candidate.dataset_meta.dataset_hash,
        policy_name=policy.name,
        policy_version=policy.version,
        policy_hash=policy.policy_hash,
        reasons=reasons,
        warnings=warnings,
        checks=checks,
        metric_comparisons=metric_comparisons,
        slice_comparisons=slice_comparisons,
        operational_summary=operational_summary,
        dimension_verdicts=dimension_verdicts,
        slice_masking_detected=slice_masking_detected,
        masked_slices=masked_slices,
        is_live_provider=bool(
            baseline.system_manifest.is_live_provider or candidate.system_manifest.is_live_provider
        ),
        baseline_is_live=bool(baseline.system_manifest.is_live_provider),
        candidate_is_live=bool(candidate.system_manifest.is_live_provider),
        baseline_provider=baseline.system_manifest.model_provider,
        candidate_provider=candidate.system_manifest.model_provider,
        baseline_model=baseline.system_manifest.model_name,
        candidate_model=candidate.system_manifest.model_name,
        baseline_reused=baseline_reused,
        duration_ms=round(
            candidate.duration_ms if baseline_reused else (baseline.duration_ms + candidate.duration_ms),
            2,
        ),
        injected_fault=candidate.system_manifest.injected_fault,
    )


def render_decision_markdown(report: ReleaseDecisionReport) -> str:
    """Render a crisp Markdown release-gate report suitable for GitHub PR summaries."""
    icon = {"PASS": "✅", "WARN": "⚠️", "BLOCK": "🛑"}[report.decision.value]
    lines: list[str] = [
        f"## {icon} DriftGuard Release Gate: **{report.decision.value}**",
        "",
        f"- **Baseline:** `{report.baseline_version}` (`{report.baseline_run_id}`)",
        f"- **Candidate:** `{report.candidate_version}` (`{report.candidate_run_id}`)",
        f"- **Dataset:** `{report.dataset_version}` (sha256 `{report.dataset_hash[:12]}`)",
        f"- **Policy:** `{report.policy_name}` v{report.policy_version} (`{report.policy_hash}`)",
        "",
        "### Dimension Verdicts",
        "| Dimension | Verdict |",
        "|---|---|",
    ]
    for dim, verdict in report.dimension_verdicts.items():
        lines.append(f"| {dim} | **{verdict.value}** |")

    if report.reasons:
        lines.extend(["", "### Blocking Reasons"])
        for reason in report.reasons:
            lines.append(f"- `{reason}`")

    if report.warnings:
        lines.extend(["", "### Warnings"])
        for warning in report.warnings:
            lines.append(f"- `{warning}`")

    lines.extend(
        [
            "",
            "### Overall Metric Comparison",
            "| Metric | Baseline | Candidate | Delta | 95% CI | p-value | Test |",
            "|---|---:|---:|---:|---:|---:|---|",
        ]
    )
    for m in report.metric_comparisons:
        b = f"{m.baseline_mean:.4f}" if m.baseline_mean is not None else "MISSING"
        c = f"{m.candidate_mean:.4f}" if m.candidate_mean is not None else "MISSING"
        d = f"{m.delta:+.4f}" if m.delta is not None else "N/A"
        ci = f"[{m.ci_lower:+.3f}, {m.ci_upper:+.3f}]" if m.ci_lower is not None and m.ci_upper is not None else "N/A"
        p = f"{m.p_value:.4f}" if m.p_value is not None else "N/A"
        lines.append(f"| `{m.metric_name}` | {b} | {c} | {d} | {ci} | {p} | `{m.test_name}` |")

    op = report.operational_summary
    b_p95 = op.get("baseline_p95_ms")
    c_p95 = op.get("candidate_p95_ms")
    p95_r = op.get("p95_latency_ratio")
    b_cps = op.get("baseline_cost_per_success_usd")
    c_cps = op.get("candidate_cost_per_success_usd")
    c_r = op.get("cost_per_success_ratio")
    lines.extend(
        [
            "",
            "### Operational SLOs",
            "| Metric | Baseline | Candidate | Ratio |",
            "|---|---:|---:|---:|",
            f"| p95 latency (ms) | {b_p95} | {c_p95} | {p95_r}x |",
            f"| Cost / successful task (USD) | {b_cps} | {c_cps} | {c_r}x |",
        ]
    )

    critical_failed = [
        c for c in report.checks if c.layer in ("critical_slice", "slice_masking") and c.status != DecisionStatus.PASS
    ]
    if critical_failed:
        lines.extend(
            [
                "",
                "### Slice Findings",
                "| Slice | Metric | Delta | Status | Message |",
                "|---|---|---:|---|---|",
            ]
        )
        for chk in critical_failed:
            d = f"{chk.delta:+.4f}" if chk.delta is not None else "N/A"
            lines.append(f"| `{chk.slice_key}` | `{chk.metric}` | {d} | **{chk.status.value}** | {chk.message} |")

    return "\n".join(lines) + "\n"
