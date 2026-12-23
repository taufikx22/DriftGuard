"""Repository layer encapsulating reads, writes, and analytical SQL queries."""

from __future__ import annotations

from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, sessionmaker

from driftguard.domain import (
    CaseEvaluationRecord,
    DatasetMetadata,
    EvalCase,
    EvaluationRunRecord,
    IncidentStatus,
    MetricAggregate,
    ProductionIncident,
    ReleaseDecisionReport,
    SliceAggregate,
    SystemVersionManifest,
)
from driftguard.storage.artifacts import StoredArtifact
from driftguard.storage.db import (
    ArtifactRow,
    DatasetVersionRow,
    EvaluationCaseRow,
    EvaluationResultRow,
    EvaluationRunRow,
    MetricResultRow,
    ModelVersionRow,
    ProductionIncidentRow,
    ProjectRow,
    PromptVersionRow,
    RegressionCaseRow,
    RegressionPolicyRow,
    ReleaseDecisionRow,
    RetrieverVersionRow,
    SliceResultRow,
    SystemRow,
)


class DriftGuardRepository:
    """Typed repository supporting PostgreSQL and SQLite identically via SQLAlchemy 2.0."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def save_run(
        self,
        run: EvaluationRunRecord,
        cases: list[EvalCase] | None = None,
        artifacts: list[StoredArtifact] | None = None,
    ) -> str:
        """Persist a complete evaluation run, its metadata dimensions, case results, and rollups."""
        manifest = run.system_manifest
        ds = run.dataset_meta
        project_id = run.project
        model_id = f"{manifest.model_provider}:{manifest.model_name}:{manifest.model_version}"
        retriever_id = f"{manifest.retriever_version}:{manifest.reranker_version}:k{manifest.top_k}"
        dataset_id = f"{ds.dataset_name}:{ds.dataset_version}:{ds.dataset_hash[:12]}"

        with self._session_factory() as session:
            if not session.get(ProjectRow, project_id):
                session.add(
                    ProjectRow(
                        id=project_id,
                        name="Meridian Enterprise Knowledge Assistant",
                        description="Reference enterprise QA/citation/structured/tool-use application",
                    )
                )

            existing_sys = session.execute(
                select(SystemRow).where(SystemRow.system_version == manifest.system_version)
            ).scalar_one_or_none()
            if not existing_sys:
                session.add(
                    SystemRow(
                        id=f"sys:{manifest.system_version}",
                        project_id=project_id,
                        system_version=manifest.system_version,
                        description=manifest.description,
                        config_hash=manifest.config_hash,
                        is_live_provider=manifest.is_live_provider,
                    )
                )

            if not session.get(ModelVersionRow, model_id):
                session.add(
                    ModelVersionRow(
                        id=model_id,
                        provider=manifest.model_provider,
                        model_name=manifest.model_name,
                        model_version=manifest.model_version,
                        temperature=manifest.temperature,
                    )
                )

            if not session.get(PromptVersionRow, manifest.prompt_version):
                session.add(
                    PromptVersionRow(
                        id=manifest.prompt_version,
                        prompt_hash=manifest.prompt_hash,
                        description=manifest.description,
                    )
                )

            if not session.get(RetrieverVersionRow, retriever_id):
                session.add(
                    RetrieverVersionRow(
                        id=retriever_id,
                        retriever_name=manifest.retriever_version,
                        embedding_version=manifest.embedding_version,
                        reranker_version=manifest.reranker_version,
                        top_k=manifest.top_k,
                    )
                )

            if not session.get(DatasetVersionRow, dataset_id):
                session.add(
                    DatasetVersionRow(
                        id=dataset_id,
                        dataset_name=ds.dataset_name,
                        dataset_version=ds.dataset_version,
                        dataset_hash=ds.dataset_hash,
                        tier=ds.tier,
                        case_count=ds.case_count,
                        slice_counts_json=ds.slice_counts,
                        warnings_json=ds.warnings,
                    )
                )
                session.flush()
                if cases:
                    for case in cases:
                        session.add(
                            EvaluationCaseRow(
                                dataset_version_id=dataset_id,
                                case_id=case.case_id,
                                task_type=case.task_type.value,
                                language=case.language,
                                domain=case.domain,
                                risk=case.risk.value,
                                difficulty=case.difficulty,
                                adversarial=case.adversarial,
                                source=case.source,
                                input_text=case.input,
                                reference_answer=case.reference_answer,
                                metadata_json=case.model_dump(mode="json"),
                            )
                        )

            session.flush()
            session.add(
                EvaluationRunRow(
                    evaluation_run_id=run.run_id,
                    project_id=project_id,
                    system_version=manifest.system_version,
                    model_version_id=model_id,
                    prompt_version_id=manifest.prompt_version,
                    retriever_version_id=retriever_id,
                    dataset_version_id=dataset_id,
                    eval_tier=run.eval_tier,
                    eval_config_name=run.eval_config_name,
                    code_commit=run.code_commit,
                    judge_model=run.judge_model,
                    environment=run.environment,
                    random_seed=run.random_seed,
                    status=run.status,
                    started_at=run.started_at,
                    completed_at=run.completed_at,
                    duration_ms=run.duration_ms,
                    total_cases=run.total_cases,
                    success_count=run.success_count,
                    error_count=run.error_count,
                    timeout_count=run.timeout_count,
                    retry_count=run.retry_count,
                    evaluator_error_count=run.evaluator_error_count,
                    cache_hits=run.cache_hits,
                    p50_latency_ms=run.latency.p50_ms,
                    p95_latency_ms=run.latency.p95_ms,
                    p99_latency_ms=run.latency.p99_ms,
                    cost_usd=run.cost.total_cost_usd,
                    cost_per_success_usd=run.cost.cost_per_success_usd,
                    missing_metrics_json=run.missing_metrics,
                    manifest_json=manifest.model_dump(mode="json"),
                    dataset_meta_json=ds.model_dump(mode="json"),
                    evaluator_versions_json=run.evaluator_versions,
                    cost_summary_json=run.cost.model_dump(mode="json"),
                    latency_summary_json=run.latency.model_dump(mode="json"),
                    notes=run.notes,
                )
            )
            session.flush()

            for metric_name, agg in run.metrics.items():
                session.add(
                    MetricResultRow(
                        evaluation_run_id=run.run_id,
                        metric_name=metric_name,
                        mean_score=agg.mean,
                        sample_count=agg.count,
                        missing_count=agg.missing_count,
                        ci_lower=agg.ci_lower,
                        ci_upper=agg.ci_upper,
                    )
                )

            for slice_key, s_agg in run.slices.items():
                for metric_name, m_agg in s_agg.metrics.items():
                    session.add(
                        SliceResultRow(
                            evaluation_run_id=run.run_id,
                            model_version=manifest.model_name,
                            slice=slice_key,
                            slice_dimension=s_agg.slice_dimension,
                            slice_value=s_agg.slice_value,
                            metric_name=metric_name,
                            score=m_agg.mean,
                            case_count=s_agg.case_count,
                            latency_p95_ms=s_agg.latency_p95_ms,
                        )
                    )

            for c_rec in run.cases:
                session.add(
                    EvaluationResultRow(
                        evaluation_run_id=run.run_id,
                        case_id=c_rec.case_id,
                        task_succeeded=c_rec.task_succeeded,
                        raw_output=c_rec.execution.raw_output,
                        refused=c_rec.execution.refused,
                        latency_ms=c_rec.execution.latency_ms,
                        cost_usd=c_rec.total_cost_usd,
                        input_tokens=c_rec.execution.input_tokens,
                        output_tokens=c_rec.execution.output_tokens,
                        timed_out=c_rec.execution.timed_out,
                        error=c_rec.execution.error,
                        slice_tags_json=c_rec.slice_tags,
                        metrics_json=c_rec.metrics,
                        payload_json=c_rec.model_dump(mode="json"),
                    )
                )

            for art in artifacts or []:
                session.add(
                    ArtifactRow(
                        artifact_id=art.artifact_id,
                        evaluation_run_id=run.run_id,
                        artifact_type=art.artifact_type,
                        uri=art.uri,
                        sha256=art.sha256,
                        size_bytes=art.size_bytes,
                    )
                )

            session.commit()
        return run.run_id

    def save_decision(
        self,
        report: ReleaseDecisionReport,
        policy_dict: dict[str, Any],
        prompt_version: str = "unknown",
    ) -> str:
        with self._session_factory() as session:
            if not session.get(RegressionPolicyRow, report.policy_hash):
                session.add(
                    RegressionPolicyRow(
                        policy_hash=report.policy_hash,
                        name=report.policy_name,
                        version=report.policy_version,
                        policy_json=policy_dict,
                    )
                )
                session.flush()
            session.add(
                ReleaseDecisionRow(
                    decision_id=report.decision_id,
                    baseline_run_id=report.baseline_run_id,
                    candidate_run_id=report.candidate_run_id,
                    baseline_version=report.baseline_version,
                    candidate_version=report.candidate_version,
                    prompt_version=prompt_version,
                    dataset_version=report.dataset_version,
                    policy_hash=report.policy_hash,
                    decision=report.decision.value,
                    reasons_json=report.reasons,
                    warnings_json=report.warnings,
                    report_json=report.model_dump(mode="json"),
                    slice_masking_detected=report.slice_masking_detected,
                    decided_at=report.decided_at,
                )
            )
            session.commit()
        return report.decision_id

    def get_run(self, run_id: str, include_cases: bool = True) -> EvaluationRunRecord | None:
        with self._session_factory() as session:
            row = session.get(EvaluationRunRow, run_id)
            if row is None:
                return None
            metric_rows = session.execute(
                select(MetricResultRow).where(MetricResultRow.evaluation_run_id == run_id)
            ).scalars().all()
            metrics = {
                mr.metric_name: MetricAggregate(
                    metric_name=mr.metric_name,
                    mean=mr.mean_score,
                    count=mr.sample_count,
                    missing_count=mr.missing_count,
                    applicable_count=mr.sample_count + mr.missing_count,
                    ci_lower=mr.ci_lower,
                    ci_upper=mr.ci_upper,
                )
                for mr in metric_rows
            }
            slice_rows = session.execute(
                select(SliceResultRow).where(SliceResultRow.evaluation_run_id == run_id)
            ).scalars().all()
            slices: dict[str, SliceAggregate] = {}
            for sr in slice_rows:
                s_agg = slices.setdefault(
                    sr.slice,
                    SliceAggregate(
                        slice_key=sr.slice,
                        slice_dimension=sr.slice_dimension,
                        slice_value=sr.slice_value,
                        case_count=sr.case_count,
                        latency_p95_ms=sr.latency_p95_ms,
                    ),
                )
                s_agg.metrics[sr.metric_name] = MetricAggregate(
                    metric_name=sr.metric_name,
                    mean=sr.score,
                    count=sr.case_count,
                )

            case_records: list[CaseEvaluationRecord] = []
            if include_cases:
                res_rows = session.execute(
                    select(EvaluationResultRow)
                    .where(EvaluationResultRow.evaluation_run_id == run_id)
                    .order_by(EvaluationResultRow.case_id)
                ).scalars().all()
                case_records = [CaseEvaluationRecord.model_validate(rr.payload_json) for rr in res_rows]

            return EvaluationRunRecord(
                run_id=row.evaluation_run_id,
                project=row.project_id,
                eval_tier=row.eval_tier,
                eval_config_name=row.eval_config_name,
                system_manifest=SystemVersionManifest.model_validate(row.manifest_json),
                dataset_meta=DatasetMetadata.model_validate(row.dataset_meta_json),
                code_commit=row.code_commit,
                evaluator_versions=row.evaluator_versions_json,
                judge_model=row.judge_model,
                random_seed=row.random_seed,
                environment=row.environment,
                status=row.status,  # type: ignore[arg-type]
                started_at=row.started_at,
                completed_at=row.completed_at,
                duration_ms=row.duration_ms,
                total_cases=row.total_cases,
                success_count=row.success_count,
                error_count=row.error_count,
                timeout_count=row.timeout_count,
                retry_count=row.retry_count,
                evaluator_error_count=row.evaluator_error_count,
                cache_hits=row.cache_hits,
                missing_metrics=row.missing_metrics_json,
                metrics=metrics,
                slices=slices,
                latency=row.latency_summary_json,  # type: ignore[arg-type]
                cost=row.cost_summary_json,  # type: ignore[arg-type]
                cases=case_records,
                notes=row.notes,
            )

    def list_runs(self, limit: int = 50, system_version: str | None = None) -> list[dict[str, Any]]:
        with self._session_factory() as session:
            stmt = select(EvaluationRunRow).order_by(desc(EvaluationRunRow.started_at)).limit(limit)
            if system_version:
                stmt = stmt.where(EvaluationRunRow.system_version == system_version)
            rows = session.execute(stmt).scalars().all()
            out: list[dict[str, Any]] = []
            for row in rows:
                m_rows = session.execute(
                    select(MetricResultRow).where(
                        MetricResultRow.evaluation_run_id == row.evaluation_run_id
                    )
                ).scalars().all()
                metric_map = {mr.metric_name: mr.mean_score for mr in m_rows}
                out.append(
                    {
                        "run_id": row.evaluation_run_id,
                        "system_version": row.system_version,
                        "model_name": row.manifest_json.get("model_name"),
                        "prompt_version": row.prompt_version_id,
                        "dataset_version": row.dataset_meta_json.get("dataset_version"),
                        "dataset_hash": row.dataset_meta_json.get("dataset_hash", "")[:12],
                        "eval_tier": row.eval_tier,
                        "judge_model": row.judge_model,
                        "status": row.status,
                        "total_cases": row.total_cases,
                        "success_count": row.success_count,
                        "error_count": row.error_count,
                        "evaluator_error_count": row.evaluator_error_count,
                        "missing_metrics": row.missing_metrics_json,
                        "p50_latency_ms": row.p50_latency_ms,
                        "p95_latency_ms": row.p95_latency_ms,
                        "cost_usd": row.cost_usd,
                        "cost_per_success_usd": row.cost_per_success_usd,
                        "duration_ms": row.duration_ms,
                        "started_at": row.started_at.isoformat(),
                        "metrics": metric_map,
                        "injected_fault": row.manifest_json.get("injected_fault"),
                        "is_live_provider": row.manifest_json.get("is_live_provider", False),
                        "notes": row.notes,
                    }
                )
            return out

    def find_latest_completed_run(
        self,
        system_version: str,
        dataset_version: str,
        dataset_hash: str,
        config_hash: str,
        model_name: str = "",
        prompt_hash: str = "",
        retriever_version: str = "",
        top_k: int | None = None,
    ) -> EvaluationRunRecord | None:
        """Return the latest clean completed run matching exact baseline identity & dataset."""
        with self._session_factory() as session:
            rows = session.execute(
                select(EvaluationRunRow)
                .where(
                    EvaluationRunRow.system_version == system_version,
                    EvaluationRunRow.status == "completed",
                    EvaluationRunRow.error_count == 0,
                    EvaluationRunRow.timeout_count == 0,
                )
                .order_by(desc(EvaluationRunRow.started_at))
                .limit(20)
            ).scalars().all()
            matched_id: str | None = None
            for row in rows:
                ds_meta = row.dataset_meta_json or {}
                man = row.manifest_json or {}
                if (
                    ds_meta.get("dataset_version") != dataset_version
                    or ds_meta.get("dataset_hash") != dataset_hash
                ):
                    continue
                exact_hash = man.get("config_hash") == config_hash
                same_identity = bool(
                    model_name
                    and man.get("model_name") == model_name
                    and man.get("prompt_hash") == prompt_hash
                    and man.get("retriever_version") == retriever_version
                    and (top_k is None or man.get("top_k") == top_k)
                )
                if exact_hash or same_identity:
                    matched_id = row.evaluation_run_id
                    break
        if matched_id is None:
            return None
        return self.get_run(matched_id, include_cases=True)

    def _hydrate_decision(self, session: Session, row: ReleaseDecisionRow) -> ReleaseDecisionReport:
        report = ReleaseDecisionReport.model_validate(row.report_json)
        # Backfill provenance fields from joined evaluation_runs for historical rows.
        if not report.candidate_model or report.duration_ms is None:
            b_run = session.get(EvaluationRunRow, row.baseline_run_id)
            c_run = session.get(EvaluationRunRow, row.candidate_run_id)
            b_man = b_run.manifest_json if b_run else {}
            c_man = c_run.manifest_json if c_run else {}
            report.baseline_is_live = bool(b_man.get("is_live_provider", False))
            report.candidate_is_live = bool(c_man.get("is_live_provider", False))
            report.is_live_provider = report.baseline_is_live or report.candidate_is_live
            report.baseline_provider = str(b_man.get("model_provider", "local-reference"))
            report.candidate_provider = str(c_man.get("model_provider", "local-reference"))
            report.baseline_model = str(b_man.get("model_name", ""))
            report.candidate_model = str(c_man.get("model_name", ""))
            if b_run is not None and c_run is not None:
                report.duration_ms = round(float(b_run.duration_ms) + float(c_run.duration_ms), 2)
            report.injected_fault = c_man.get("injected_fault")
        return report

    def list_decisions(self, limit: int = 50) -> list[ReleaseDecisionReport]:
        with self._session_factory() as session:
            rows = session.execute(
                select(ReleaseDecisionRow).order_by(desc(ReleaseDecisionRow.decided_at)).limit(limit)
            ).scalars().all()
            return [self._hydrate_decision(session, r) for r in rows]

    def get_decision(self, decision_id: str) -> ReleaseDecisionReport | None:
        with self._session_factory() as session:
            row = session.get(ReleaseDecisionRow, decision_id)
            if row is None:
                return None
            return self._hydrate_decision(session, row)

    def save_incident(self, incident: ProductionIncident) -> str:
        with self._session_factory() as session:
            existing = session.get(ProductionIncidentRow, incident.incident_id)
            if existing:
                existing.status = incident.status.value
                existing.triage_notes = incident.triage_notes
                existing.converted_case_id = incident.converted_case_id
                existing.target_dataset_version = incident.target_dataset_version
            else:
                session.add(
                    ProductionIncidentRow(
                        incident_id=incident.incident_id,
                        source=incident.source,
                        occurred_at=incident.occurred_at,
                        system_version=incident.system_version,
                        input_text=incident.input,
                        observed_output=incident.observed_output,
                        expected_behavior=incident.expected_behavior.value,
                        reference_answer=incident.reference_answer,
                        failure_category=incident.failure_category,
                        severity=incident.severity.value,
                        language=incident.language,
                        domain=incident.domain,
                        context_ids_json=incident.context_ids,
                        expected_citations_json=incident.expected_citations,
                        redacted_types_json=incident.redacted_types,
                        status=incident.status.value,
                        triage_notes=incident.triage_notes,
                        converted_case_id=incident.converted_case_id,
                        target_dataset_version=incident.target_dataset_version,
                    )
                )
            session.commit()
        return incident.incident_id

    def get_incident(self, incident_id: str) -> ProductionIncident | None:
        with self._session_factory() as session:
            row = session.get(ProductionIncidentRow, incident_id)
            if row is None:
                return None
            return self._row_to_incident(row)

    def list_incidents(self, status: str | None = None) -> list[ProductionIncident]:
        with self._session_factory() as session:
            stmt = select(ProductionIncidentRow).order_by(desc(ProductionIncidentRow.occurred_at))
            if status:
                stmt = stmt.where(ProductionIncidentRow.status == status)
            rows = session.execute(stmt).scalars().all()
            return [self._row_to_incident(r) for r in rows]

    def save_regression_case(self, case: EvalCase, incident_id: str, dataset_version: str) -> None:
        with self._session_factory() as session:
            if not session.get(RegressionCaseRow, case.case_id):
                session.add(
                    RegressionCaseRow(
                        case_id=case.case_id,
                        incident_id=incident_id,
                        dataset_version=dataset_version,
                        case_json=case.model_dump(mode="json"),
                    )
                )
                session.commit()

    def list_regression_cases(self) -> list[dict[str, Any]]:
        with self._session_factory() as session:
            rows = session.execute(
                select(RegressionCaseRow).order_by(desc(RegressionCaseRow.created_at))
            ).scalars().all()
            return [
                {
                    "case_id": r.case_id,
                    "incident_id": r.incident_id,
                    "dataset_version": r.dataset_version,
                    "case": r.case_json,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows
            ]

    def count_runs(self) -> int:
        with self._session_factory() as session:
            return int(session.execute(select(func.count(EvaluationRunRow.evaluation_run_id))).scalar() or 0)

    # ------------------------------------------------------------------
    # Analytical SQL queries (Spec Section 19 — portable PG + SQLite)
    # ------------------------------------------------------------------
    def analytics_best_models_high_risk(self) -> list[dict[str, Any]]:
        with self._session_factory() as session:
            rows = session.execute(
                select(
                    SliceResultRow.model_version,
                    func.avg(SliceResultRow.score).label("avg_score"),
                    func.count(SliceResultRow.id).label("samples"),
                )
                .where(
                    SliceResultRow.slice == "risk=high",
                    SliceResultRow.metric_name == "quality",
                    SliceResultRow.score.is_not(None),
                )
                .group_by(SliceResultRow.model_version)
                .order_by(desc("avg_score"))
            ).all()
            return [
                {
                    "model_version": r.model_version,
                    "avg_score": round(float(r.avg_score), 4),
                    "samples": int(r.samples),
                }
                for r in rows
            ]

    def analytics_blocked_by_prompt(self) -> list[dict[str, Any]]:
        with self._session_factory() as session:
            rows = session.execute(
                select(
                    ReleaseDecisionRow.prompt_version,
                    func.count(ReleaseDecisionRow.decision_id).label("blocked_runs"),
                )
                .where(ReleaseDecisionRow.decision == "BLOCK")
                .group_by(ReleaseDecisionRow.prompt_version)
                .order_by(desc("blocked_runs"))
            ).all()
            return [
                {"prompt_version": r.prompt_version, "blocked_runs": int(r.blocked_runs)}
                for r in rows
            ]

    def analytics_cost_per_success(self) -> list[dict[str, Any]]:
        with self._session_factory() as session:
            rows = session.execute(
                select(
                    EvaluationRunRow.system_version,
                    func.sum(EvaluationRunRow.cost_usd).label("total_cost"),
                    func.sum(EvaluationRunRow.success_count).label("total_success"),
                    func.avg(EvaluationRunRow.p95_latency_ms).label("avg_p95_ms"),
                )
                .group_by(EvaluationRunRow.system_version)
                .order_by(EvaluationRunRow.system_version)
            ).all()
            out: list[dict[str, Any]] = []
            for r in rows:
                successes = int(r.total_success or 0)
                total_cost = float(r.total_cost or 0.0)
                cps = round(total_cost / successes, 6) if successes > 0 else None
                out.append(
                    {
                        "system_version": r.system_version,
                        "total_cost_usd": round(total_cost, 6),
                        "total_successes": successes,
                        "cost_per_success_usd": cps,
                        "avg_p95_latency_ms": round(float(r.avg_p95_ms or 0.0), 2),
                    }
                )
            return out

    @staticmethod
    def _row_to_incident(row: ProductionIncidentRow) -> ProductionIncident:
        return ProductionIncident(
            incident_id=row.incident_id,
            source=row.source,
            occurred_at=row.occurred_at,
            system_version=row.system_version,
            input=row.input_text,
            observed_output=row.observed_output,
            expected_behavior=row.expected_behavior,  # type: ignore[arg-type]
            reference_answer=row.reference_answer,
            failure_category=row.failure_category,
            severity=row.severity,  # type: ignore[arg-type]
            language=row.language,  # type: ignore[arg-type]
            domain=row.domain,
            context_ids=row.context_ids_json,
            expected_citations=row.expected_citations_json,
            redacted_types=row.redacted_types_json,
            status=IncidentStatus(row.status),
            triage_notes=row.triage_notes,
            converted_case_id=row.converted_case_id,
            target_dataset_version=row.target_dataset_version,
        )
