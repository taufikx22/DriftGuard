"""Threshold evaluation helpers for hard policies and practical deltas."""

from __future__ import annotations

from driftguard.domain import DecisionStatus, RuleCheckResult, Severity


def check_delta_threshold(
    rule_id: str,
    layer: str,
    metric: str,
    slice_key: str,
    baseline_val: float | None,
    candidate_val: float | None,
    delta: float | None,
    min_delta: float,
    warn_delta: float,
    p_value: float | None = None,
    ci_lower: float | None = None,
    ci_upper: float | None = None,
    stat_sig: bool = False,
    require_stat_sig_for_block: bool = False,
    warn_on_noisy_regression: bool = True,
) -> RuleCheckResult:
    """Evaluate a `candidate - baseline` delta against block and warn thresholds."""
    if baseline_val is None or candidate_val is None or delta is None:
        return RuleCheckResult(
            rule_id=rule_id,
            layer=layer,  # type: ignore[arg-type]
            metric=metric,
            slice_key=slice_key,
            status=DecisionStatus.BLOCK,
            severity=Severity.BLOCK,
            baseline_value=baseline_val,
            candidate_value=candidate_val,
            delta=delta,
            threshold=min_delta,
            reason_code=f"missing_metric:{metric}:{slice_key}",
            message=f"Metric '{metric}' on slice '{slice_key}' is missing; cannot treat missing data as passing.",
        )

    if delta < min_delta - 1e-9:
        if require_stat_sig_for_block and not stat_sig:
            status = DecisionStatus.WARN if warn_on_noisy_regression else DecisionStatus.PASS
            severity = Severity.WARN if status == DecisionStatus.WARN else Severity.INFO
            reason = f"noisy_regression:{metric}:{slice_key}"
            msg = (
                f"{metric} [{slice_key}] dropped {delta:+.4f} (< {min_delta:+.4f}) "
                f"but p={p_value} is not statistically significant."
            )
        else:
            status = DecisionStatus.BLOCK
            severity = Severity.BLOCK
            reason = (
                f"slice_regression:{slice_key}:{metric}"
                if slice_key != "overall"
                else f"quality_regression:{metric}"
            )
            msg = (
                f"{metric} [{slice_key}] regressed {delta:+.4f} "
                f"(baseline {baseline_val:.4f} -> candidate {candidate_val:.4f}, "
                f"limit {min_delta:+.4f}, p={p_value})."
            )
        return RuleCheckResult(
            rule_id=rule_id,
            layer=layer,  # type: ignore[arg-type]
            metric=metric,
            slice_key=slice_key,
            status=status,
            severity=severity,
            baseline_value=baseline_val,
            candidate_value=candidate_val,
            delta=delta,
            threshold=min_delta,
            p_value=p_value,
            ci_lower=ci_lower,
            ci_upper=ci_upper,
            reason_code=reason,
            message=msg,
        )

    if delta < warn_delta - 1e-9:
        return RuleCheckResult(
            rule_id=rule_id,
            layer=layer,  # type: ignore[arg-type]
            metric=metric,
            slice_key=slice_key,
            status=DecisionStatus.WARN,
            severity=Severity.WARN,
            baseline_value=baseline_val,
            candidate_value=candidate_val,
            delta=delta,
            threshold=warn_delta,
            p_value=p_value,
            ci_lower=ci_lower,
            ci_upper=ci_upper,
            reason_code=f"minor_dip:{metric}:{slice_key}",
            message=(
                f"{metric} [{slice_key}] dipped {delta:+.4f} "
                f"(warn limit {warn_delta:+.4f}, block limit {min_delta:+.4f})."
            ),
        )

    return RuleCheckResult(
        rule_id=rule_id,
        layer=layer,  # type: ignore[arg-type]
        metric=metric,
        slice_key=slice_key,
        status=DecisionStatus.PASS,
        severity=Severity.INFO,
        baseline_value=baseline_val,
        candidate_value=candidate_val,
        delta=delta,
        threshold=min_delta,
        p_value=p_value,
        ci_lower=ci_lower,
        ci_upper=ci_upper,
        reason_code=f"pass:{metric}:{slice_key}",
        message=(
            f"{metric} [{slice_key}] passed ({baseline_val:.4f} -> {candidate_val:.4f}, "
            f"delta {delta:+.4f}, p={p_value})."
        ),
    )
