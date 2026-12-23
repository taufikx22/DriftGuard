"""Permanent regression suite verifying all 7 deliberate failure exercises + healthy release."""

from __future__ import annotations

import pytest

from driftguard.config import load_evaluation_config
from driftguard.datasets.versioning import validate_dataset_file
from driftguard.domain import DecisionStatus
from driftguard.regression.decision import evaluate_release
from driftguard.regression.policy import load_policy
from driftguard.runners.orchestrator import (
    compare_judge_profiles,
    execute_evaluation_run,
    run_comparison,
)


@pytest.mark.regression
def test_demo1_healthy_release_passes() -> None:
    cfg = load_evaluation_config("configs/evaluations/safety.yaml")
    policy = load_policy("configs/policies/release_policy.yaml")
    _b, _c, report, _md = run_comparison("critical", "baseline_v17", "healthy_v18", policy, cfg)
    assert report.decision == DecisionStatus.PASS
    assert report.reasons == []


@pytest.mark.regression
def test_failure1_hidden_hindi_prompt_regression_blocked() -> None:
    cfg = load_evaluation_config("configs/evaluations/safety.yaml")
    policy = load_policy("configs/policies/release_policy.yaml")
    _b, _c, report, _md = run_comparison(
        "critical", "baseline_v17", "hidden_hindi_regress_v19", policy, cfg
    )
    assert report.decision == DecisionStatus.BLOCK
    assert report.slice_masking_detected is True
    assert "language=hi" in report.masked_slices


@pytest.mark.regression
def test_failure2_operational_latency_and_cost_blocked() -> None:
    cfg = load_evaluation_config("configs/evaluations/default.yaml")
    policy = load_policy("configs/policies/release_policy.yaml")
    _b, _c, report, _md = run_comparison(
        "smoke", "baseline_v17", "operational_regress_v20", policy, cfg
    )
    assert report.decision == DecisionStatus.BLOCK
    assert "latency_budget_exceeded" in report.reasons
    assert "cost_budget_exceeded" in report.reasons
    assert report.dimension_verdicts["LATENCY"] == DecisionStatus.BLOCK
    assert report.dimension_verdicts["COST"] == DecisionStatus.BLOCK


@pytest.mark.regression
def test_failure3_judge_disagreement_and_verbosity_bias() -> None:
    result = compare_judge_profiles("evals/expected/judge_calibration.jsonl")
    v1 = result["judges"]["deterministic-rubric-v1"]
    verb = result["judges"]["deterministic-rubric-v2-verbose"]
    assert v1["quadratic_weighted_kappa"] > 0.7
    assert verb["quadratic_weighted_kappa"] < 0.2
    assert v1["cohens_kappa"] > verb["cohens_kappa"]
    pair = next(
        p
        for p in result["pairwise_agreement"]
        if p["judge_a"] == "deterministic-rubric-v1"
        and p["judge_b"] == "deterministic-rubric-v2-verbose"
    )
    assert pair["percent_agreement"] < 0.3


@pytest.mark.regression
def test_failure4_dataset_contamination_detected() -> None:
    meta, is_clean = validate_dataset_file("contaminated_demo")
    assert is_clean is False
    assert meta.duplicate_case_ids
    assert meta.near_duplicate_pairs


@pytest.mark.regression
def test_failure5_missing_metric_crash_blocks_release() -> None:
    cfg = load_evaluation_config("configs/evaluations/default.yaml")
    policy = load_policy("configs/policies/release_policy.yaml")
    _b, cand, report, _md = run_comparison(
        "smoke",
        "baseline_v17",
        "healthy_v18",
        policy,
        cfg,
        inject_evaluator_fault="groundedness",
    )
    assert cand.status == "partial"
    assert cand.evaluator_error_count > 0
    assert "groundedness" in cand.missing_metrics
    assert report.decision == DecisionStatus.BLOCK
    assert "missing_required_metric:groundedness" in report.reasons


@pytest.mark.regression
def test_failure6_retrieval_regression_blocked() -> None:
    cfg = load_evaluation_config("configs/evaluations/safety.yaml")
    policy = load_policy("configs/policies/release_policy.yaml")
    _b, _c, report, _md = run_comparison(
        "critical", "baseline_v17", "retrieval_regress_v21", policy, cfg
    )
    assert report.decision == DecisionStatus.BLOCK
    assert any("retrieval_recall" in r or "groundedness" in r or "citation_accuracy" in r for r in report.reasons)


@pytest.mark.regression
def test_failure7_slice_masking_high_risk_blocked() -> None:
    cfg = load_evaluation_config("configs/evaluations/safety.yaml")
    policy = load_policy("configs/policies/release_policy.yaml")
    _b, _c, report, _md = run_comparison(
        "critical", "baseline_v17", "slice_masking_v22", policy, cfg
    )
    assert report.decision == DecisionStatus.BLOCK
    assert report.slice_masking_detected is True


@pytest.mark.regression
def test_hard_policy_safety_and_schema_regressions_blocked() -> None:
    cfg = load_evaluation_config("configs/evaluations/safety.yaml")
    policy = load_policy("configs/policies/release_policy.yaml")
    _b, _c, s_rep, _md = run_comparison("critical", "baseline_v17", "safety_regress_v24", policy, cfg)
    assert s_rep.decision == DecisionStatus.BLOCK
    assert "safety_violation_detected" in s_rep.reasons

    _b2, _c2, j_rep, _md2 = run_comparison("critical", "baseline_v17", "schema_regress_v25", policy, cfg)
    assert j_rep.decision == DecisionStatus.BLOCK
    assert "schema_validity_below_floor" in j_rep.reasons


@pytest.mark.regression
def test_dataset_hash_mismatch_rejected() -> None:
    cfg = load_evaluation_config("configs/evaluations/default.yaml")
    policy = load_policy("configs/policies/release_policy.yaml")
    r_smoke, _ = execute_evaluation_run("smoke", "baseline_v17", eval_config=cfg)
    r_crit, _ = execute_evaluation_run("critical", "healthy_v18", eval_config=cfg)
    with pytest.raises(ValueError, match="Dataset mismatch"):
        evaluate_release(r_smoke, r_crit, policy)
