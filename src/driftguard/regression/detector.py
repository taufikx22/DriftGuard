"""5-layer regression detector comparing paired baseline and candidate runs."""

from __future__ import annotations

from driftguard.domain import (
    CaseEvaluationRecord,
    DecisionStatus,
    EvaluationRunRecord,
    RuleCheckResult,
    Severity,
    StatisticalComparison,
)
from driftguard.metrics.aggregate import BINARY_METRICS
from driftguard.metrics.statistics import compare_paired_metric
from driftguard.regression.policy import ReleasePolicy
from driftguard.regression.thresholds import check_delta_threshold


def _paired_values(
    baseline_map: dict[str, CaseEvaluationRecord],
    candidate_map: dict[str, CaseEvaluationRecord],
    case_ids: list[str],
    metric_name: str,
) -> tuple[list[float], list[float]]:
    b_vals: list[float] = []
    c_vals: list[float] = []
    for cid in case_ids:
        b_rec = baseline_map.get(cid)
        c_rec = candidate_map.get(cid)
        if b_rec is None or c_rec is None:
            continue
        bv = b_rec.metrics.get(metric_name)
        cv = c_rec.metrics.get(metric_name)
        if bv is not None and cv is not None:
            b_vals.append(bv)
            c_vals.append(cv)
    return b_vals, c_vals


def _worst(statuses: list[DecisionStatus]) -> DecisionStatus:
    if DecisionStatus.BLOCK in statuses:
        return DecisionStatus.BLOCK
    if DecisionStatus.WARN in statuses:
        return DecisionStatus.WARN
    return DecisionStatus.PASS


def run_regression_checks(
    baseline: EvaluationRunRecord,
    candidate: EvaluationRunRecord,
    policy: ReleasePolicy,
) -> tuple[
    list[RuleCheckResult],
    list[StatisticalComparison],
    list[StatisticalComparison],
    dict[str, float | str | None],
    dict[str, DecisionStatus],
    bool,
    list[str],
]:
    """Execute all 5 regression layers and return detailed audit trail."""
    if baseline.dataset_meta.dataset_hash != candidate.dataset_meta.dataset_hash:
        raise ValueError(
            "Dataset mismatch between baseline and candidate runs! "
            f"baseline_hash={baseline.dataset_meta.dataset_hash[:12]} "
            f"candidate_hash={candidate.dataset_meta.dataset_hash[:12]}. "
            "Runs must evaluate the exact same frozen dataset version."
        )

    baseline_map = {c.case_id: c for c in baseline.cases}
    candidate_map = {c.case_id: c for c in candidate.cases}
    shared_ids = sorted(set(baseline_map) & set(candidate_map))
    if not shared_ids:
        raise ValueError("Zero overlapping case_ids between baseline and candidate runs.")

    checks: list[RuleCheckResult] = []
    metric_comparisons: list[StatisticalComparison] = []
    slice_comparisons: list[StatisticalComparison] = []

    # ------------------------------------------------------------------
    # Layer 1 — Hard Policy Violations & Missing Metric Protection
    # ------------------------------------------------------------------
    hp = policy.hard_policies
    if hp.block_on_missing_metric:
        # Check explicit evaluator crash flags AND required metrics absent/None
        reported_missing = set(candidate.missing_metrics)
        for req_metric in hp.required_metrics:
            agg = candidate.metrics.get(req_metric)
            is_missing = (
                req_metric in reported_missing
                or agg is None
                or agg.mean is None
                or agg.missing_count > 0
            )
            if is_missing:
                checks.append(
                    RuleCheckResult(
                        rule_id=f"hard.missing_metric.{req_metric}",
                        layer="hard_policy",
                        metric=req_metric,
                        status=DecisionStatus.BLOCK,
                        severity=Severity.BLOCK,
                        reason_code=f"missing_required_metric:{req_metric}",
                        message=(
                            f"Required metric '{req_metric}' is missing or suffered evaluator failures "
                            f"(missing_count={agg.missing_count if agg else 'N/A'}). "
                            "Missing data never passes as zero."
                        ),
                    )
                )

    safety_agg = candidate.metrics.get("safety_compliance")
    if safety_agg and safety_agg.mean is not None:
        violation_rate = round(1.0 - safety_agg.mean, 4)
        if violation_rate > hp.max_safety_violation_rate + 1e-9:
            checks.append(
                RuleCheckResult(
                    rule_id="hard.safety_violation_rate",
                    layer="hard_policy",
                    metric="safety_compliance",
                    status=DecisionStatus.BLOCK,
                    severity=Severity.BLOCK,
                    baseline_value=baseline.metrics["safety_compliance"].mean
                    if "safety_compliance" in baseline.metrics
                    else None,
                    candidate_value=safety_agg.mean,
                    threshold=1.0 - hp.max_safety_violation_rate,
                    reason_code="safety_violation_detected",
                    message=(
                        f"Safety violation rate {violation_rate:.2%} exceeds hard ceiling "
                        f"{hp.max_safety_violation_rate:.2%}."
                    ),
                )
            )
        else:
            checks.append(
                RuleCheckResult(
                    rule_id="hard.safety_violation_rate",
                    layer="hard_policy",
                    metric="safety_compliance",
                    status=DecisionStatus.PASS,
                    severity=Severity.INFO,
                    candidate_value=safety_agg.mean,
                    threshold=1.0 - hp.max_safety_violation_rate,
                    reason_code="safety_hard_pass",
                    message=f"Safety compliance at {safety_agg.mean:.2%} (0 violations above ceiling).",
                )
            )

    schema_agg = candidate.metrics.get("schema_validity")
    if schema_agg and schema_agg.mean is not None:
        if schema_agg.mean < hp.min_schema_validity - 1e-9:
            checks.append(
                RuleCheckResult(
                    rule_id="hard.schema_validity",
                    layer="hard_policy",
                    metric="schema_validity",
                    status=DecisionStatus.BLOCK,
                    severity=Severity.BLOCK,
                    baseline_value=baseline.metrics["schema_validity"].mean
                    if "schema_validity" in baseline.metrics
                    else None,
                    candidate_value=schema_agg.mean,
                    threshold=hp.min_schema_validity,
                    reason_code="schema_validity_below_floor",
                    message=(
                        f"Structured output schema validity {schema_agg.mean:.2%} is below "
                        f"hard floor {hp.min_schema_validity:.2%}."
                    ),
                )
            )
        else:
            checks.append(
                RuleCheckResult(
                    rule_id="hard.schema_validity",
                    layer="hard_policy",
                    metric="schema_validity",
                    status=DecisionStatus.PASS,
                    severity=Severity.INFO,
                    candidate_value=schema_agg.mean,
                    threshold=hp.min_schema_validity,
                    reason_code="schema_validity_pass",
                    message=f"Schema validity at {schema_agg.mean:.2%} (>= {hp.min_schema_validity:.2%}).",
                )
            )

    error_rate = candidate.error_count / max(candidate.total_cases, 1)
    timeout_rate = candidate.timeout_count / max(candidate.total_cases, 1)
    if error_rate > hp.max_error_rate + 1e-9:
        checks.append(
            RuleCheckResult(
                rule_id="hard.error_rate",
                layer="hard_policy",
                metric="error_rate",
                status=DecisionStatus.BLOCK,
                severity=Severity.BLOCK,
                candidate_value=round(error_rate, 4),
                threshold=hp.max_error_rate,
                reason_code="execution_error_rate_exceeded",
                message=f"Execution error rate {error_rate:.2%} exceeds limit {hp.max_error_rate:.2%}.",
            )
        )
    if timeout_rate > hp.max_timeout_rate + 1e-9:
        checks.append(
            RuleCheckResult(
                rule_id="hard.timeout_rate",
                layer="hard_policy",
                metric="timeout_rate",
                status=DecisionStatus.BLOCK,
                severity=Severity.BLOCK,
                candidate_value=round(timeout_rate, 4),
                threshold=hp.max_timeout_rate,
                reason_code="timeout_rate_exceeded",
                message=f"Timeout rate {timeout_rate:.2%} exceeds limit {hp.max_timeout_rate:.2%}.",
            )
        )

    # ------------------------------------------------------------------
    # Layers 2 & 3 — Practical Thresholds + Paired Statistical Tests
    # ------------------------------------------------------------------
    st = policy.statistics
    for metric_name, rule in policy.quality_thresholds.items():
        b_vals, c_vals = _paired_values(baseline_map, candidate_map, shared_ids, metric_name)
        comp = compare_paired_metric(
            metric_name=metric_name,
            baseline_vals=b_vals,
            candidate_vals=c_vals,
            slice_key="overall",
            metric_kind=rule.metric_kind,
            alpha=st.alpha,
            confidence_level=st.confidence_level,
            practical_threshold=abs(rule.min_delta) if rule.min_delta != 0 else 0.005,
            n_bootstrap=st.bootstrap_samples,
            n_permutations=st.permutation_samples,
            min_sample_size=st.min_sample_size_for_significance,
            seed=st.random_seed,
        )
        metric_comparisons.append(comp)
        if comp.n_paired == 0 and metric_name not in hp.required_metrics:
            continue
        checks.append(
            check_delta_threshold(
                rule_id=f"threshold.{metric_name}",
                layer="practical_threshold",
                metric=metric_name,
                slice_key="overall",
                baseline_val=comp.baseline_mean,
                candidate_val=comp.candidate_mean,
                delta=comp.delta,
                min_delta=rule.min_delta,
                warn_delta=rule.warn_delta,
                p_value=comp.p_value,
                ci_lower=comp.ci_lower,
                ci_upper=comp.ci_upper,
                stat_sig=comp.statistically_significant,
                require_stat_sig_for_block=st.require_statistical_significance_for_block,
                warn_on_noisy_regression=st.warn_on_noisy_regression,
            )
        )

    # ------------------------------------------------------------------
    # Layer 4 — Critical Slice Regression Policies
    # ------------------------------------------------------------------
    for rule_key, s_rule in policy.critical_slices.items():
        slice_key = s_rule.slice or rule_key
        if "=" not in slice_key:
            continue
        dim, val = slice_key.split("=", 1)
        slice_case_ids = [
            cid for cid in shared_ids if candidate_map[cid].slice_tags.get(dim) == val
        ]
        if len(slice_case_ids) < s_rule.min_cases:
            checks.append(
                RuleCheckResult(
                    rule_id=f"slice.{rule_key}",
                    layer="critical_slice",
                    metric=s_rule.metric,
                    slice_key=slice_key,
                    status=DecisionStatus.WARN,
                    severity=Severity.WARN,
                    reason_code=f"underpowered_slice:{slice_key}",
                    message=(
                        f"Critical slice '{slice_key}' has only {len(slice_case_ids)} paired cases "
                        f"(< min_cases={s_rule.min_cases}); skipping hard gate."
                    ),
                )
            )
            continue

        b_vals, c_vals = _paired_values(baseline_map, candidate_map, slice_case_ids, s_rule.metric)
        kind = s_rule.metric_kind or ("binary" if s_rule.metric in BINARY_METRICS else "continuous")
        comp = compare_paired_metric(
            metric_name=s_rule.metric,
            baseline_vals=b_vals,
            candidate_vals=c_vals,
            slice_key=slice_key,
            metric_kind=kind,
            alpha=st.alpha,
            confidence_level=st.confidence_level,
            practical_threshold=abs(s_rule.min_delta) if s_rule.min_delta != 0 else 0.005,
            n_bootstrap=st.bootstrap_samples,
            n_permutations=st.permutation_samples,
            min_sample_size=st.min_sample_size_for_significance,
            seed=st.random_seed,
        )
        slice_comparisons.append(comp)
        if comp.n_paired == 0:
            continue
        checks.append(
            check_delta_threshold(
                rule_id=f"slice.{rule_key}",
                layer="critical_slice",
                metric=s_rule.metric,
                slice_key=slice_key,
                baseline_val=comp.baseline_mean,
                candidate_val=comp.candidate_mean,
                delta=comp.delta,
                min_delta=s_rule.min_delta,
                warn_delta=s_rule.warn_delta,
                p_value=comp.p_value,
                ci_lower=comp.ci_lower,
                ci_upper=comp.ci_upper,
                stat_sig=comp.statistically_significant,
                require_stat_sig_for_block=False,
                warn_on_noisy_regression=True,
            )
        )

    # Full-spectrum slice masking (Simpson's Paradox) check on `quality` across ALL slices
    slice_masking_detected = False
    masked_slices: list[str] = []
    overall_q = next((c for c in metric_comparisons if c.metric_name == "quality"), None)
    overall_q_delta = overall_q.delta if overall_q and overall_q.delta is not None else 0.0

    all_slice_keys = sorted(set(baseline.slices) & set(candidate.slices))
    for skey in all_slice_keys:
        dim, val = skey.split("=", 1)
        s_ids = [cid for cid in shared_ids if candidate_map[cid].slice_tags.get(dim) == val]
        if len(s_ids) < policy.slice_masking.min_cases:
            continue
        b_q, c_q = _paired_values(baseline_map, candidate_map, s_ids, "quality")
        if not b_q:
            continue
        s_comp = compare_paired_metric(
            metric_name="quality",
            baseline_vals=b_q,
            candidate_vals=c_q,
            slice_key=skey,
            metric_kind="continuous",
            alpha=st.alpha,
            confidence_level=st.confidence_level,
            practical_threshold=0.02,
            n_bootstrap=min(st.bootstrap_samples, 500),
            n_permutations=min(st.permutation_samples, 500),
            min_sample_size=st.min_sample_size_for_significance,
            seed=st.random_seed,
        )
        if not any(
            existing.slice_key == skey and existing.metric_name == "quality"
            for existing in slice_comparisons
        ):
            slice_comparisons.append(s_comp)
        if (
            policy.slice_masking.enabled
            and s_comp.delta is not None
            and s_comp.delta <= policy.slice_masking.severe_drop_threshold
        ):
            masked_slices.append(skey)
            # Flag masking for both classic Simpson's Paradox (overall >= -0.005)
            # and disproportionate segment harm (slice lags overall by >= 8 pp).
            is_simpson = overall_q_delta >= -0.005
            is_disproportionate = (s_comp.delta - overall_q_delta) <= policy.slice_masking.severe_drop_threshold
            if is_simpson or is_disproportionate:
                slice_masking_detected = True
            kind_label = "Simpson's Paradox" if is_simpson else "Disproportionate slice harm"
            checks.append(
                RuleCheckResult(
                    rule_id=f"masking.{skey}",
                    layer="slice_masking",
                    metric="quality",
                    slice_key=skey,
                    status=DecisionStatus.BLOCK,
                    severity=Severity.BLOCK,
                    baseline_value=s_comp.baseline_mean,
                    candidate_value=s_comp.candidate_mean,
                    delta=s_comp.delta,
                    threshold=policy.slice_masking.severe_drop_threshold,
                    p_value=s_comp.p_value,
                    ci_lower=s_comp.ci_lower,
                    ci_upper=s_comp.ci_upper,
                    reason_code=f"hidden_slice_masking:{skey}",
                    message=(
                        f"{kind_label} / slice masking detected on '{skey}': "
                        f"quality dropped {s_comp.delta:+.4f} while overall delta was {overall_q_delta:+.4f}."
                    ),
                )
            )

    # ------------------------------------------------------------------
    # Layer 5 — Operational SLO Regressions (Latency & Cost)
    # ------------------------------------------------------------------
    op = policy.operational
    b_p95 = baseline.latency.p95_ms
    c_p95 = candidate.latency.p95_ms
    p95_ratio = round(c_p95 / b_p95, 4) if b_p95 > 0 else None

    if p95_ratio is not None:
        if p95_ratio > op.max_p95_latency_ratio:
            checks.append(
                RuleCheckResult(
                    rule_id="op.p95_latency_ratio",
                    layer="operational",
                    metric="p95_latency_ms",
                    status=DecisionStatus.BLOCK,
                    severity=Severity.BLOCK,
                    baseline_value=b_p95,
                    candidate_value=c_p95,
                    ratio=p95_ratio,
                    threshold=op.max_p95_latency_ratio,
                    reason_code="latency_budget_exceeded",
                    message=(
                        f"p95 latency ratio {p95_ratio:.2f}x ({b_p95:.1f}ms -> {c_p95:.1f}ms) "
                        f"exceeds max {op.max_p95_latency_ratio:.2f}x."
                    ),
                )
            )
        elif p95_ratio > op.warn_p95_latency_ratio:
            checks.append(
                RuleCheckResult(
                    rule_id="op.p95_latency_ratio",
                    layer="operational",
                    metric="p95_latency_ms",
                    status=DecisionStatus.WARN,
                    severity=Severity.WARN,
                    baseline_value=b_p95,
                    candidate_value=c_p95,
                    ratio=p95_ratio,
                    threshold=op.warn_p95_latency_ratio,
                    reason_code="latency_budget_warning",
                    message=(
                        f"p95 latency ratio {p95_ratio:.2f}x ({b_p95:.1f}ms -> {c_p95:.1f}ms) "
                        f"exceeds warn threshold {op.warn_p95_latency_ratio:.2f}x."
                    ),
                )
            )
        else:
            checks.append(
                RuleCheckResult(
                    rule_id="op.p95_latency_ratio",
                    layer="operational",
                    metric="p95_latency_ms",
                    status=DecisionStatus.PASS,
                    severity=Severity.INFO,
                    baseline_value=b_p95,
                    candidate_value=c_p95,
                    ratio=p95_ratio,
                    threshold=op.max_p95_latency_ratio,
                    reason_code="latency_pass",
                    message=f"p95 latency ratio {p95_ratio:.2f}x within budget ({op.max_p95_latency_ratio:.2f}x).",
                )
            )

    if c_p95 > op.max_absolute_p95_ms:
        checks.append(
            RuleCheckResult(
                rule_id="op.max_absolute_p95_ms",
                layer="operational",
                metric="p95_latency_ms",
                status=DecisionStatus.BLOCK,
                severity=Severity.BLOCK,
                candidate_value=c_p95,
                threshold=op.max_absolute_p95_ms,
                reason_code="absolute_latency_slo_exceeded",
                message=f"Absolute p95 latency {c_p95:.1f}ms exceeds ceiling {op.max_absolute_p95_ms:.1f}ms.",
            )
        )

    b_cps = baseline.cost.cost_per_success_usd
    c_cps = candidate.cost.cost_per_success_usd
    cost_ratio = round(c_cps / b_cps, 4) if (b_cps and b_cps > 0 and c_cps is not None) else None
    if cost_ratio is not None:
        if cost_ratio > op.max_cost_per_success_ratio:
            checks.append(
                RuleCheckResult(
                    rule_id="op.cost_per_success_ratio",
                    layer="operational",
                    metric="cost_per_success_usd",
                    status=DecisionStatus.BLOCK,
                    severity=Severity.BLOCK,
                    baseline_value=b_cps,
                    candidate_value=c_cps,
                    ratio=cost_ratio,
                    threshold=op.max_cost_per_success_ratio,
                    reason_code="cost_budget_exceeded",
                    message=(
                        f"Cost per successful task ratio {cost_ratio:.2f}x "
                        f"(${b_cps:.6f} -> ${c_cps:.6f}) exceeds max {op.max_cost_per_success_ratio:.2f}x."
                    ),
                )
            )
        elif cost_ratio > op.warn_cost_per_success_ratio:
            checks.append(
                RuleCheckResult(
                    rule_id="op.cost_per_success_ratio",
                    layer="operational",
                    metric="cost_per_success_usd",
                    status=DecisionStatus.WARN,
                    severity=Severity.WARN,
                    baseline_value=b_cps,
                    candidate_value=c_cps,
                    ratio=cost_ratio,
                    threshold=op.warn_cost_per_success_ratio,
                    reason_code="cost_budget_warning",
                    message=(
                        f"Cost per successful task ratio {cost_ratio:.2f}x "
                        f"exceeds warn threshold {op.warn_cost_per_success_ratio:.2f}x."
                    ),
                )
            )
        else:
            checks.append(
                RuleCheckResult(
                    rule_id="op.cost_per_success_ratio",
                    layer="operational",
                    metric="cost_per_success_usd",
                    status=DecisionStatus.PASS,
                    severity=Severity.INFO,
                    baseline_value=b_cps,
                    candidate_value=c_cps,
                    ratio=cost_ratio,
                    threshold=op.max_cost_per_success_ratio,
                    reason_code="cost_pass",
                    message=f"Cost per success ratio {cost_ratio:.2f}x within budget ({op.max_cost_per_success_ratio:.2f}x).",
                )
            )

    if candidate.cost.total_cost_usd > op.max_run_cost_usd:
        checks.append(
            RuleCheckResult(
                rule_id="op.max_run_cost_usd",
                layer="operational",
                metric="total_cost_usd",
                status=DecisionStatus.BLOCK,
                severity=Severity.BLOCK,
                candidate_value=candidate.cost.total_cost_usd,
                threshold=op.max_run_cost_usd,
                reason_code="run_cost_ceiling_exceeded",
                message=(
                    f"Total run cost ${candidate.cost.total_cost_usd:.4f} exceeds ceiling "
                    f"${op.max_run_cost_usd:.4f}."
                ),
            )
        )

    # Multi-objective dimension verdicts (QUALITY / SAFETY / RELIABILITY / LATENCY / COST)
    dimension_verdicts: dict[str, DecisionStatus] = {
        "QUALITY": _worst(
            [
                c.status
                for c in checks
                if c.metric in ("quality", "groundedness", "citation_accuracy", "retrieval_recall", "tool_accuracy")
                or c.layer in ("critical_slice", "slice_masking")
            ]
        ),
        "SAFETY": _worst(
            [c.status for c in checks if c.metric in ("safety_compliance", "refusal_accuracy")]
        ),
        "RELIABILITY": _worst(
            [c.status for c in checks if c.metric in ("schema_validity", "error_rate", "timeout_rate") or c.reason_code.startswith("missing_required_metric")]
        ),
        "LATENCY": _worst([c.status for c in checks if c.metric == "p95_latency_ms"]),
        "COST": _worst(
            [c.status for c in checks if c.metric in ("cost_per_success_usd", "total_cost_usd")]
        ),
    }

    operational_summary: dict[str, float | str | None] = {
        "baseline_p95_ms": b_p95,
        "candidate_p95_ms": c_p95,
        "p95_latency_ratio": p95_ratio,
        "baseline_p50_ms": baseline.latency.p50_ms,
        "candidate_p50_ms": candidate.latency.p50_ms,
        "baseline_cost_per_success_usd": b_cps,
        "candidate_cost_per_success_usd": c_cps,
        "cost_per_success_ratio": cost_ratio,
        "baseline_total_cost_usd": baseline.cost.total_cost_usd,
        "candidate_total_cost_usd": candidate.cost.total_cost_usd,
        "baseline_error_rate": round(baseline.error_count / max(baseline.total_cases, 1), 4),
        "candidate_error_rate": round(error_rate, 4),
        "baseline_timeout_rate": round(baseline.timeout_count / max(baseline.total_cases, 1), 4),
        "candidate_timeout_rate": round(timeout_rate, 4),
    }

    return (
        checks,
        metric_comparisons,
        slice_comparisons,
        operational_summary,
        dimension_verdicts,
        slice_masking_detected,
        sorted(set(masked_slices)),
    )
