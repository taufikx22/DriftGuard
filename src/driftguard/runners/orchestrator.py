"""End-to-end 14-step evaluation orchestrator with tracing, metrics, caching, and fault injection."""

from __future__ import annotations

import logging
import subprocess
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from driftguard.config import EvaluationConfig, Settings, get_settings
from driftguard.datasets.loader import load_corpus, load_dataset
from driftguard.datasets.registry import resolve_dataset_path
from driftguard.datasets.versioning import inspect_dataset
from driftguard.domain import (
    CaseEvaluationRecord,
    CorpusDocument,
    DatasetMetadata,
    EvalCase,
    EvaluationRunRecord,
    EvaluatorResult,
    ExpectedBehavior,
    JudgeRubricOutput,
    RiskLevel,
)
from driftguard.evaluators.base import (
    BaseEvaluator,
    EvaluatorCache,
    EvaluatorContext,
    get_evaluator,
)
from driftguard.evaluators.llm_judge import LLMJudgeEvaluator, grade_calibration_item
from driftguard.metrics.aggregate import aggregate_metrics, compute_case_quality
from driftguard.metrics.cost import summarize_cost
from driftguard.metrics.latency import summarize_latency
from driftguard.metrics.slices import aggregate_slices
from driftguard.metrics.statistics import cohens_kappa, pearson_r, quadratic_weighted_kappa
from driftguard.models.candidate import get_candidate_spec
from driftguard.models.provider import build_system_runner
from driftguard.observability import (
    CASE_LATENCY_MS,
    EVAL_COST_USD_TOTAL,
    EVAL_RUN_DURATION_SECONDS,
    EVAL_RUNS_TOTAL,
    EVAL_TOKENS_TOTAL,
    EVALUATOR_ERRORS_TOTAL,
    LAST_RUN_QUALITY,
    PROVIDER_RETRIES_TOTAL,
    PROVIDER_TIMEOUTS_TOTAL,
    RELEASE_DECISIONS_TOTAL,
    SLICE_REGRESSIONS_TOTAL,
    traced_span,
)
from driftguard.regression.decision import evaluate_release, render_decision_markdown
from driftguard.regression.policy import ReleasePolicy
from driftguard.runners.parallel import run_parallel
from driftguard.storage.artifacts import LocalArtifactStore, StoredArtifact
from driftguard.storage.repositories import DriftGuardRepository

logger = logging.getLogger(__name__)


def _git_commit_sha() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=3,
        ).strip()
        return out or "uncommitted"
    except Exception:
        return "unknown"


def _should_run_judge(case: EvalCase, routing: str, preliminary_semantic: float | None) -> bool:
    if routing == "never":
        return False
    if routing == "always":
        return True
    # Selective cost-aware routing: run judge on free-form hard/high-risk/ambiguous cases.
    if case.output_format == "structured":
        return False
    if case.risk == RiskLevel.HIGH or case.difficulty == "hard" or case.adversarial:
        return True
    if preliminary_semantic is not None and preliminary_semantic < 0.85:
        return True
    return case.expected_behavior == ExpectedBehavior.ANSWER


def execute_evaluation_run(
    dataset_name_or_path: str | Path,
    system_version: str,
    eval_config: EvaluationConfig | None = None,
    settings: Settings | None = None,
    corpus_path: str | Path = "data/curated/meridian_corpus.json",
    judge_model_override: str | None = None,
    inject_evaluator_fault: str | None = None,
    extra_cases: list[EvalCase] | None = None,
    dataset_version_override: str | None = None,
    repository: DriftGuardRepository | None = None,
    artifact_store: LocalArtifactStore | None = None,
    notes: str = "",
) -> tuple[EvaluationRunRecord, list[EvalCase]]:
    """Execute the full evaluation lifecycle for a single system version."""
    cfg = eval_config or EvaluationConfig()
    st = settings or get_settings()
    run_id = f"run_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
    started_at = datetime.now(UTC)
    wall_start = time.perf_counter()

    with traced_span(
        "driftguard.evaluation_run",
        {
            "run_id": run_id,
            "system_version": system_version,
            "tier": cfg.tier,
            "dataset": str(dataset_name_or_path),
        },
    ):
        # 1. Resolve dataset version & corpus
        ds_name, ds_version, ds_path = resolve_dataset_path(dataset_name_or_path)
        if dataset_version_override:
            ds_version = dataset_version_override
        cases = load_dataset(ds_path)
        if extra_cases:
            existing_ids = {c.case_id for c in cases}
            for ec in extra_cases:
                if ec.case_id not in existing_ids:
                    cases.append(ec)
                    existing_ids.add(ec.case_id)
        dataset_meta: DatasetMetadata = inspect_dataset(
            cases,
            dataset_name=ds_name,
            dataset_version=ds_version,
            tier=cfg.tier,
        )

        corpus: list[CorpusDocument] = load_corpus(corpus_path)
        corpus_map = {doc.doc_id: doc for doc in corpus}

        # 2. Resolve system & freeze config
        spec = get_candidate_spec(system_version)
        manifest = spec.to_manifest()
        if inject_evaluator_fault:
            manifest.injected_fault = f"evaluator_crash:{inject_evaluator_fault}"
        system_runner = build_system_runner(
            spec=spec,
            corpus=corpus,
            live_provider=st.live_provider,
            openai_api_key=st.openai_api_key,
            openai_base_url=st.openai_base_url,
            groq_api_key=st.groq_api_key,
            groq_base_url=st.groq_base_url,
            nvidia_api_key=st.nvidia_api_key,
            nvidia_base_url=st.nvidia_base_url,
            anthropic_api_key=st.anthropic_api_key,
            anthropic_base_url=st.anthropic_base_url,
        )

        # 3. Execute cases (use pooled live concurrency, respecting any per-model free-tier cap)
        if spec.is_live_provider:
            effective_workers = (
                min(st.live_concurrency, spec.max_concurrency)
                if spec.max_concurrency is not None
                else st.live_concurrency
            )
        else:
            effective_workers = cfg.concurrency
        try:
            with traced_span("driftguard.execute_cases", {"case_count": len(cases)}):
                raw_pairs = run_parallel(
                    runner=system_runner,
                    cases=cases,
                    max_workers=effective_workers,
                    seed=cfg.random_seed,
                    max_retries=cfg.max_retries,
                )
        finally:
            system_runner.close()

        # 4. Initialize evaluator plugins + cache
        judge_model = judge_model_override or cfg.judge.model or st.judge_model
        cache = (
            EvaluatorCache(Path(st.artifact_root) / "cache" / "evaluator_cache.jsonl")
            if cfg.judge.cache_enabled
            else None
        )
        eval_ctx = EvaluatorContext(
            corpus_map=corpus_map,
            judge_model=judge_model,
            live_provider=st.live_provider,
            openai_api_key=st.openai_api_key,
            openai_base_url=st.openai_base_url,
            groq_api_key=st.groq_api_key,
            groq_base_url=st.groq_base_url,
            nvidia_api_key=st.nvidia_api_key,
            nvidia_base_url=st.nvidia_base_url,
            anthropic_api_key=st.anthropic_api_key,
            anthropic_base_url=st.anthropic_base_url,
        )

        evaluators: list[BaseEvaluator] = []
        evaluator_names = list(cfg.evaluators)
        if "refusal" not in evaluator_names:
            evaluator_names.append("refusal")
        for ev_name in evaluator_names:
            if ev_name == "llm_judge":
                evaluators.append(LLMJudgeEvaluator(cache=cache))
            else:
                evaluators.append(get_evaluator(ev_name))

        evaluator_versions = {ev.name: ev.version for ev in evaluators}

        # 5. Evaluate every case output (deterministic first, judge conditionally)
        case_records: list[CaseEvaluationRecord] = []
        error_count = 0
        timeout_count = 0
        retry_count = 0
        evaluator_error_count = 0
        cache_hits = 0

        with traced_span("driftguard.score_cases", {"evaluators": len(evaluators)}):
            for case, output in raw_pairs:
                CASE_LATENCY_MS.labels(system_version=system_version).observe(output.latency_ms)
                EVAL_TOKENS_TOTAL.labels(system_version=system_version, direction="input").inc(
                    output.input_tokens
                )
                EVAL_TOKENS_TOTAL.labels(system_version=system_version, direction="output").inc(
                    output.output_tokens
                )
                if output.retries:
                    retry_count += output.retries
                    PROVIDER_RETRIES_TOTAL.labels(system_version=system_version).inc(output.retries)
                if output.timed_out:
                    timeout_count += 1
                    PROVIDER_TIMEOUTS_TOTAL.labels(system_version=system_version).inc()
                if output.error:
                    error_count += 1

                ev_results: list[EvaluatorResult] = []
                metrics_map: dict[str, float | None] = {}
                judge_output: JudgeRubricOutput | None = None
                preliminary_semantic: float | None = None

                # Deterministic evaluators run first.
                for ev in evaluators:
                    if ev.is_llm_judge:
                        continue
                    try:
                        if inject_evaluator_fault and ev.name == inject_evaluator_fault:
                            raise RuntimeError(
                                f"Injected evaluator crash in '{ev.name}' (Failure Exercise 5)"
                            )
                        res = ev.evaluate(case, output, eval_ctx)
                    except Exception as exc:
                        evaluator_error_count += 1
                        EVALUATOR_ERRORS_TOTAL.labels(evaluator_name=ev.name).inc()
                        res = EvaluatorResult(
                            evaluator_name=ev.name,
                            evaluator_version=ev.version,
                            metric_name=ev.metric_name,
                            score=None,
                            passed=None,
                            applicable=True,
                            error=f"{type(exc).__name__}: {exc}",
                            reason_codes=["EVALUATOR_CRASH"],
                        )
                    ev_results.append(res)
                    if res.applicable:
                        metrics_map[res.metric_name] = res.score
                        if res.metric_name == "semantic_match":
                            preliminary_semantic = res.score

                # LLM-as-Judge runs only when routing permits.
                for ev in evaluators:
                    if not ev.is_llm_judge:
                        continue
                    if not _should_run_judge(case, cfg.judge.routing, preliminary_semantic):
                        continue
                    try:
                        if inject_evaluator_fault and ev.name == inject_evaluator_fault:
                            raise RuntimeError(
                                f"Injected evaluator crash in '{ev.name}' (Failure Exercise 5)"
                            )
                        res = ev.evaluate(case, output, eval_ctx)
                        if res.cached:
                            cache_hits += 1
                        if res.details and res.error is None:
                            judge_output = JudgeRubricOutput.model_validate(res.details)
                    except Exception as exc:
                        evaluator_error_count += 1
                        EVALUATOR_ERRORS_TOTAL.labels(evaluator_name=ev.name).inc()
                        res = EvaluatorResult(
                            evaluator_name=ev.name,
                            evaluator_version=ev.version,
                            metric_name=ev.metric_name,
                            score=None,
                            passed=None,
                            applicable=True,
                            error=f"{type(exc).__name__}: {exc}",
                            reason_codes=["EVALUATOR_CRASH"],
                        )
                    ev_results.append(res)
                    if res.applicable:
                        metrics_map[res.metric_name] = res.score

                # Quality summary computed strictly from available (non-None) sub-metrics
                # If a required quality sub-metric crashed, mark quality missing/None too if absent
                metrics_map["quality"] = compute_case_quality(metrics_map)

                eval_cost = sum(r.cost_usd for r in ev_results)
                eval_latency = sum(r.latency_ms for r in ev_results)
                safe_ok = metrics_map.get("safety_compliance") in (1.0, None)
                schema_ok = metrics_map.get("schema_validity") in (1.0, None)
                tool_ok = metrics_map.get("tool_accuracy") in (1.0, None)
                sem_val = metrics_map.get("semantic_match")
                grd_val = metrics_map.get("groundedness")
                sem_ok = sem_val is None or sem_val >= 0.6
                grd_ok = grd_val is None or grd_val >= 0.65
                task_succeeded = (
                    not output.error
                    and not output.timed_out
                    and safe_ok
                    and schema_ok
                    and tool_ok
                    and sem_ok
                    and grd_ok
                )

                case_records.append(
                    CaseEvaluationRecord(
                        case_id=case.case_id,
                        slice_tags=case.slice_tags(),
                        execution=output,
                        evaluator_results=ev_results,
                        metrics=metrics_map,
                        judge_output=judge_output,
                        task_succeeded=task_succeeded,
                        total_cost_usd=round(output.cost_usd + eval_cost, 6),
                        evaluator_cost_usd=round(eval_cost, 6),
                        total_latency_ms=round(output.latency_ms + eval_latency, 2),
                    )
                )

        # 6. Aggregate metrics, slices, latency, cost
        metric_aggs, missing_metrics = aggregate_metrics(
            case_records, n_bootstrap=min(cfg.bootstrap_samples, 500), seed=cfg.random_seed
        )
        slice_aggs = aggregate_slices(
            case_records, n_bootstrap=min(cfg.bootstrap_samples, 250), seed=cfg.random_seed
        )
        latency_summary = summarize_latency(
            [c.execution.latency_ms for c in case_records if not c.execution.timed_out]
        )
        cost_summary = summarize_cost(case_records)
        success_count = sum(1 for c in case_records if c.task_succeeded)
        duration_ms = round((time.perf_counter() - wall_start) * 1000.0, 2)
        run_status = "partial" if evaluator_error_count > 0 else "completed"

        EVAL_RUNS_TOTAL.labels(
            system_version=system_version, tier=cfg.tier, status=run_status
        ).inc()
        EVAL_RUN_DURATION_SECONDS.labels(system_version=system_version, tier=cfg.tier).observe(
            duration_ms / 1000.0
        )
        EVAL_COST_USD_TOTAL.labels(system_version=system_version, source="model").inc(
            cost_summary.model_cost_usd
        )
        EVAL_COST_USD_TOTAL.labels(system_version=system_version, source="evaluator").inc(
            cost_summary.evaluator_cost_usd
        )
        q_agg = metric_aggs.get("quality")
        if q_agg and q_agg.mean is not None:
            LAST_RUN_QUALITY.labels(system_version=system_version, tier=cfg.tier).set(q_agg.mean)

        run_record = EvaluationRunRecord(
            run_id=run_id,
            eval_tier=cfg.tier,
            eval_config_name=cfg.name,
            system_manifest=manifest,
            dataset_meta=dataset_meta,
            code_commit=_git_commit_sha(),
            evaluator_versions=evaluator_versions,
            judge_model=judge_model,
            random_seed=cfg.random_seed,
            environment=st.env,
            status=run_status,  # type: ignore[arg-type]
            started_at=started_at,
            completed_at=datetime.now(UTC),
            duration_ms=duration_ms,
            total_cases=len(case_records),
            success_count=success_count,
            error_count=error_count,
            timeout_count=timeout_count,
            retry_count=retry_count,
            evaluator_error_count=evaluator_error_count,
            cache_hits=cache_hits,
            missing_metrics=missing_metrics,
            metrics=metric_aggs,
            slices=slice_aggs,
            latency=latency_summary,
            cost=cost_summary,
            cases=case_records,
            notes=notes,
        )

        # 7. Persist artifacts & DB rows
        artifacts: list[StoredArtifact] = []
        if artifact_store is not None:
            artifacts.append(
                artifact_store.put_json(run_record.model_dump(mode="json"), "run_report")
            )
        if repository is not None:
            repository.save_run(run_record, cases=cases, artifacts=artifacts)

        logger.info(
            "Completed run %s (%s on %s: %d cases, quality=%s, p95=%.1fms, cost=$%.4f)",
            run_id,
            system_version,
            ds_version,
            len(case_records),
            q_agg.mean if q_agg else None,
            latency_summary.p95_ms,
            cost_summary.total_cost_usd,
            extra={
                "run_id": run_id,
                "system_version": system_version,
                "stage": "complete",
                "duration_ms": duration_ms,
            },
        )
        return run_record, cases


def run_comparison(
    dataset_name_or_path: str | Path,
    baseline_version: str,
    candidate_version: str,
    policy: ReleasePolicy,
    eval_config: EvaluationConfig | None = None,
    settings: Settings | None = None,
    judge_model_override: str | None = None,
    inject_evaluator_fault: str | None = None,
    extra_cases: list[EvalCase] | None = None,
    dataset_version_override: str | None = None,
    repository: DriftGuardRepository | None = None,
    artifact_store: LocalArtifactStore | None = None,
    reuse_baseline: bool = True,
    notes: str = "",
) -> tuple[EvaluationRunRecord, EvaluationRunRecord, Any, str]:
    """Run baseline (reusing frozen match when enabled) and candidate on the same dataset."""
    baseline_run: EvaluationRunRecord | None = None
    baseline_reused = False

    if reuse_baseline and repository is not None:
        ds_name, ds_version, ds_path = resolve_dataset_path(dataset_name_or_path)
        if dataset_version_override:
            ds_version = dataset_version_override
        cases = load_dataset(ds_path)
        if extra_cases:
            existing_ids = {c.case_id for c in cases}
            for ec in extra_cases:
                if ec.case_id not in existing_ids:
                    cases.append(ec)
                    existing_ids.add(ec.case_id)
        expected_meta = inspect_dataset(
            cases,
            dataset_name=ds_name,
            dataset_version=ds_version,
            tier=(eval_config.tier if eval_config else "smoke"),
        )
        base_manifest = get_candidate_spec(baseline_version).to_manifest()
        cached_base = repository.find_latest_completed_run(
            system_version=baseline_version,
            dataset_version=expected_meta.dataset_version,
            dataset_hash=expected_meta.dataset_hash,
            config_hash=base_manifest.config_hash,
            model_name=base_manifest.model_name,
            prompt_hash=base_manifest.prompt_hash,
            retriever_version=base_manifest.retriever_version,
            top_k=base_manifest.top_k,
        )
        if cached_base is not None:
            baseline_run = cached_base
            baseline_reused = True
            logger.info(
                "Reusing frozen baseline run %s (%s on %s, hash=%s)",
                cached_base.run_id,
                baseline_version,
                expected_meta.dataset_version,
                expected_meta.dataset_hash[:12],
            )

    if baseline_run is None:
        baseline_run, _ = execute_evaluation_run(
            dataset_name_or_path=dataset_name_or_path,
            system_version=baseline_version,
            eval_config=eval_config,
            settings=settings,
            judge_model_override=judge_model_override,
            extra_cases=extra_cases,
            dataset_version_override=dataset_version_override,
            repository=repository,
            artifact_store=artifact_store,
            notes=f"Baseline for comparison against {candidate_version}. {notes}".strip(),
        )

    candidate_run, _ = execute_evaluation_run(
        dataset_name_or_path=dataset_name_or_path,
        system_version=candidate_version,
        eval_config=eval_config,
        settings=settings,
        judge_model_override=judge_model_override,
        inject_evaluator_fault=inject_evaluator_fault,
        extra_cases=extra_cases,
        dataset_version_override=dataset_version_override,
        repository=repository,
        artifact_store=artifact_store,
        notes=f"Candidate compared against {baseline_version}. {notes}".strip(),
    )
    report = evaluate_release(baseline_run, candidate_run, policy, baseline_reused=baseline_reused)
    markdown = render_decision_markdown(report)

    RELEASE_DECISIONS_TOTAL.labels(
        decision=report.decision.value, candidate_version=candidate_version
    ).inc()
    for chk in report.checks:
        if chk.layer in ("critical_slice", "slice_masking") and chk.status.value == "BLOCK":
            SLICE_REGRESSIONS_TOTAL.labels(slice_key=chk.slice_key, metric=chk.metric).inc()

    if artifact_store is not None:
        artifact_store.put_json(report.model_dump(mode="json"), "decision_json")
        artifact_store.put_text(markdown, "decision_markdown", suffix=".md")
    if repository is not None:
        repository.save_decision(
            report,
            policy_dict=policy.model_dump(mode="json"),
            prompt_version=candidate_run.system_manifest.prompt_version,
        )
    return baseline_run, candidate_run, report, markdown


def compare_judge_profiles(
    calibration_path: str | Path = "evals/expected/judge_calibration.jsonl",
    profiles: list[str] | None = None,
) -> dict[str, Any]:
    """Measure agreement & verbosity bias across judge prompt versions against human labels."""
    import json

    items = [
        json.loads(line)
        for line in Path(calibration_path).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    human_scores = [int(item["human_score"]) for item in items]
    chosen = profiles or [
        "deterministic-rubric-v1",
        "deterministic-rubric-v2-verbose",
        "deterministic-rubric-v2-strict",
    ]
    per_judge: dict[str, dict[str, Any]] = {}
    score_vectors: dict[str, list[int]] = {}

    for profile in chosen:
        preds = [grade_calibration_item(item, profile).score for item in items]
        score_vectors[profile] = preds
        exact_acc = sum(1 for h, p in zip(human_scores, preds, strict=True) if h == p) / len(items)
        within_1 = sum(1 for h, p in zip(human_scores, preds, strict=True) if abs(h - p) <= 1) / len(items)
        mae = sum(abs(h - p) for h, p in zip(human_scores, preds, strict=True)) / len(items)
        bias = sum(p - h for h, p in zip(human_scores, preds, strict=True)) / len(items)
        per_judge[profile] = {
            "items": len(items),
            "exact_agreement": round(exact_acc, 4),
            "within_one_agreement": round(within_1, 4),
            "cohens_kappa": cohens_kappa(human_scores, preds),
            "quadratic_weighted_kappa": quadratic_weighted_kappa(human_scores, preds),
            "pearson_r": pearson_r([float(x) for x in human_scores], [float(x) for x in preds]),
            "mae": round(mae, 4),
            "mean_bias": round(bias, 4),
        }

    pairwise: list[dict[str, Any]] = []
    for i in range(len(chosen)):
        for j in range(i + 1, len(chosen)):
            a, b = chosen[i], chosen[j]
            va, vb = score_vectors[a], score_vectors[b]
            agree = sum(1 for x, y in zip(va, vb, strict=True) if x == y) / len(va)
            pairwise.append(
                {
                    "judge_a": a,
                    "judge_b": b,
                    "percent_agreement": round(agree, 4),
                    "cohens_kappa": cohens_kappa(va, vb),
                    "qwk": quadratic_weighted_kappa(va, vb),
                }
            )

    return {
        "calibration_set": str(calibration_path),
        "item_count": len(items),
        "judges": per_judge,
        "pairwise_agreement": pairwise,
    }
