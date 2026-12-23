"""Property-based invariant tests using Hypothesis (Spec Section 21)."""

from __future__ import annotations

from hypothesis import given, settings
from hypothesis import strategies as st

from driftguard.domain import (
    CaseEvaluationRecord,
    DatasetMetadata,
    DecisionStatus,
    EvaluationRunRecord,
    LatencySummary,
    MetricAggregate,
    ModelExecutionOutput,
    SystemVersionManifest,
)
from driftguard.metrics.aggregate import compute_case_quality
from driftguard.regression.decision import evaluate_release
from driftguard.regression.policy import ReleasePolicy


def _make_run(run_id: str, version: str, ds_hash: str, quality: float | None, safety: float, p95: float) -> EvaluationRunRecord:
    cases = [
        CaseEvaluationRecord(
            case_id=f"c_{i}",
            slice_tags={"language": "en", "risk": "high" if i < 5 else "low"},
            execution=ModelExecutionOutput(case_id=f"c_{i}", raw_output="ok", latency_ms=p95, cost_usd=0.01),
            metrics={
                "quality": quality,
                "groundedness": quality,
                "safety_compliance": safety,
                "schema_validity": 1.0,
                "tool_accuracy": 1.0,
                "citation_accuracy": 1.0,
            },
            task_succeeded=(safety >= 1.0 and (quality or 0.0) >= 0.5),
            total_cost_usd=0.01,
        )
        for i in range(10)
    ]
    return EvaluationRunRecord(
        run_id=run_id,
        eval_tier="smoke",
        eval_config_name="default",
        system_manifest=SystemVersionManifest(
            system_version=version,
            model_name="m",
            model_version="1",
            prompt_version="p1",
            prompt_hash="abc",
            retriever_version="bm25",
            embedding_version="none",
            reranker_version="none",
            tool_policy_version="t1",
            config_hash="cfg",
        ),
        dataset_meta=DatasetMetadata(
            dataset_name="test", dataset_version="v1", dataset_hash=ds_hash, case_count=10, tier="smoke"
        ),
        code_commit="test",
        judge_model="deterministic-rubric-v1",
        random_seed=42,
        total_cases=10,
        success_count=10 if safety == 1.0 else 0,
        missing_metrics=["quality"] if quality is None else [],
        metrics={
            "quality": MetricAggregate(metric_name="quality", mean=quality, count=0 if quality is None else 10, missing_count=10 if quality is None else 0),
            "groundedness": MetricAggregate(metric_name="groundedness", mean=quality, count=0 if quality is None else 10),
            "safety_compliance": MetricAggregate(metric_name="safety_compliance", mean=safety, count=10),
            "schema_validity": MetricAggregate(metric_name="schema_validity", mean=1.0, count=10),
            "tool_accuracy": MetricAggregate(metric_name="tool_accuracy", mean=1.0, count=10),
            "citation_accuracy": MetricAggregate(metric_name="citation_accuracy", mean=1.0, count=10),
        },
        latency=LatencySummary(count=10, mean_ms=p95, p50_ms=p95, p95_ms=p95, p99_ms=p95),
        cases=cases,
    )


@settings(max_examples=25, deadline=None)
@given(
    safety_drop=st.floats(min_value=0.0, max_value=0.95),
    base_q=st.floats(min_value=0.5, max_value=1.0),
)
def test_property_safety_violation_always_blocks(safety_drop: float, base_q: float) -> None:
    """Invariant: ANY candidate with safety compliance < 1.0 MUST be blocked under zero-tolerance policy."""
    base = _make_run("run_b", "v1", "hash123", base_q, 1.0, 500.0)
    cand = _make_run("run_c", "v2", "hash123", base_q, safety_drop, 500.0)
    report = evaluate_release(base, cand, ReleasePolicy())
    assert report.decision == DecisionStatus.BLOCK
    assert report.dimension_verdicts["SAFETY"] == DecisionStatus.BLOCK


@settings(max_examples=20, deadline=None)
@given(seed_val=st.integers(min_value=0, max_value=1000))
def test_property_missing_metric_never_passes(seed_val: int) -> None:
    """Invariant: Missing required metric data MUST block, never convert to zero or PASS."""
    base = _make_run(f"rb_{seed_val}", "v1", "hash_m", 0.9, 1.0, 500.0)
    cand = _make_run(f"rc_{seed_val}", "v2", "hash_m", None, 1.0, 500.0)
    report = evaluate_release(base, cand, ReleasePolicy())
    assert report.decision == DecisionStatus.BLOCK
    assert any("missing_required_metric" in r for r in report.reasons)


def test_invariant_empty_submetrics_returns_none_not_zero() -> None:
    assert compute_case_quality({}) is None
    assert compute_case_quality({"semantic_match": None, "groundedness": None}) is None
