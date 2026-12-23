"""REST API routes for DriftGuard."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse

from driftguard.api.rate_limit import LiveRerunLimiter
from driftguard.api.schemas import (
    CompareRequest,
    IncidentCreateRequest,
    IncidentPromoteRequest,
    IncidentReplayRequest,
)
from driftguard.config import EvaluationConfig, Settings, load_evaluation_config
from driftguard.datasets.registry import DATASET_REGISTRY
from driftguard.datasets.versioning import validate_dataset_file
from driftguard.domain import EvalCase
from driftguard.evaluators.base import list_registered_evaluators
from driftguard.incidents import promote_incident, redact_incident, replay_incident
from driftguard.models.candidate import CANDIDATE_REGISTRY, list_candidates
from driftguard.observability import export_prometheus_metrics, get_recent_spans
from driftguard.regression.policy import load_policy
from driftguard.runners.orchestrator import compare_judge_profiles, run_comparison
from driftguard.storage.artifacts import LocalArtifactStore
from driftguard.storage.repositories import DriftGuardRepository

router = APIRouter(prefix="/api/v1")

# Strict allowlist prevents arbitrary path traversal / untrusted dataset injection on public API.
ALLOWED_DATASETS = frozenset({"live_smoke", "smoke", "critical", "full", "contaminated_demo"})
ALLOWED_POLICIES = frozenset({"configs/policies/release_policy.yaml"})
ALLOWED_FAULTS = frozenset({"", "groundedness", "safety", "citation", "schema_validity", "llm_judge"})


def _get_repo(request: Request) -> DriftGuardRepository:
    repo: DriftGuardRepository = request.app.state.repository
    return repo


def _get_store(request: Request) -> LocalArtifactStore:
    store: LocalArtifactStore = request.app.state.artifact_store
    return store


def _get_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


def _get_live_limiter(request: Request) -> LiveRerunLimiter:
    limiter: LiveRerunLimiter = request.app.state.live_limiter
    return limiter


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


@router.get("/capabilities")
def get_capabilities(settings: Settings = Depends(_get_settings)) -> dict[str, Any]:
    """Return safe, non-secret summary of configured live LLM providers and limits."""
    configured = settings.configured_live_providers
    return {
        "live_providers_configured": configured,
        "default_live_dataset": "live_smoke",
        "live_rerun_enabled": bool(configured and settings.demo_mode),
        "rate_limits": {
            "per_ip_per_hour": settings.live_rerun_per_ip_per_hour,
            "daily_global_cap": settings.live_rerun_daily_global_cap,
            "max_concurrent": settings.live_max_concurrent,
        },
    }


def require_write_auth(
    request: Request,
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    """Enforce API-key auth on mutating endpoints when configured (or in production)."""
    settings = _get_settings(request)
    if not settings.api_key:
        if settings.env == "production" and not settings.demo_mode:
            raise HTTPException(
                status_code=403,
                detail="Write endpoints are disabled without DRIFTGUARD_API_KEY in production.",
            )
        return
    bearer = ""
    if authorization and authorization.lower().startswith("bearer "):
        bearer = authorization[7:].strip()
    supplied = x_api_key or bearer
    if supplied != settings.api_key:
        raise HTTPException(status_code=401, detail="Invalid or missing API key.")


@router.get("/overview")
def get_overview(repo: DriftGuardRepository = Depends(_get_repo)) -> dict[str, Any]:
    runs = repo.list_runs(limit=100)
    decisions = repo.list_decisions(limit=100)
    incidents = repo.list_incidents()
    reg_cases = repo.list_regression_cases()

    blocked = sum(1 for d in decisions if d.decision.value == "BLOCK")
    warned = sum(1 for d in decisions if d.decision.value == "WARN")
    passed = sum(1 for d in decisions if d.decision.value == "PASS")
    masking = sum(1 for d in decisions if d.slice_masking_detected)

    return {
        "total_runs": len(runs),
        "total_decisions": len(decisions),
        "decisions_breakdown": {"PASS": passed, "WARN": warned, "BLOCK": blocked},
        "slice_masking_caught": masking,
        "total_incidents": len(incidents),
        "promoted_regression_cases": len(reg_cases),
        "registered_systems": len(CANDIDATE_REGISTRY),
        "registered_evaluators": len(list_registered_evaluators()),
        "datasets": DATASET_REGISTRY,
    }


@router.get("/systems")
def get_systems() -> dict[str, Any]:
    return {
        "systems": [spec.to_manifest().model_dump(mode="json") for spec in list_candidates()],
    }


@router.get("/evaluators")
def get_evaluators() -> dict[str, Any]:
    return {"evaluators": list_registered_evaluators()}


@router.get("/policy")
def get_policy() -> dict[str, Any]:
    policy = load_policy("configs/policies/release_policy.yaml")
    return {
        "policy": policy.model_dump(mode="json"),
        "policy_hash": policy.policy_hash,
    }


@router.get("/datasets")
def get_datasets() -> dict[str, Any]:
    results = []
    for name, info in DATASET_REGISTRY.items():
        if Path(info["path"]).exists():
            meta, is_clean = validate_dataset_file(name)
            results.append(
                {
                    **info,
                    "dataset_hash": meta.dataset_hash[:16],
                    "case_count": meta.case_count,
                    "is_clean": is_clean,
                    "duplicate_case_ids": meta.duplicate_case_ids,
                    "near_duplicate_count": len(meta.near_duplicate_pairs),
                    "slice_counts": meta.slice_counts,
                    "warnings": meta.warnings,
                }
            )
    return {"datasets": results}


@router.get("/datasets/{dataset_name}/validate")
def validate_dataset(dataset_name: str) -> dict[str, Any]:
    if dataset_name not in ALLOWED_DATASETS:
        raise HTTPException(status_code=404, detail=f"Unknown dataset '{dataset_name}'")
    meta, is_clean = validate_dataset_file(dataset_name)
    return {"dataset": meta.model_dump(mode="json"), "is_clean": is_clean}


@router.get("/runs")
def list_runs(
    limit: int = Query(default=50, ge=1, le=200),
    system_version: str | None = None,
    repo: DriftGuardRepository = Depends(_get_repo),
) -> dict[str, Any]:
    return {"runs": repo.list_runs(limit=limit, system_version=system_version)}


@router.get("/runs/{run_id}")
def get_run(
    run_id: str,
    include_cases: bool = False,
    repo: DriftGuardRepository = Depends(_get_repo),
) -> dict[str, Any]:
    run = repo.get_run(run_id, include_cases=include_cases)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    return run.model_dump(mode="json")


@router.get("/decisions")
def list_decisions(
    limit: int = Query(default=50, ge=1, le=200),
    repo: DriftGuardRepository = Depends(_get_repo),
) -> dict[str, Any]:
    items = repo.list_decisions(limit=limit)
    return {"decisions": [d.model_dump(mode="json") for d in items]}


@router.get("/decisions/{decision_id}")
def get_decision(
    decision_id: str,
    repo: DriftGuardRepository = Depends(_get_repo),
) -> dict[str, Any]:
    report = repo.get_decision(decision_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"Decision '{decision_id}' not found")
    return report.model_dump(mode="json")


@router.get("/decisions/{decision_id}/cases")
def get_decision_case_diffs(
    decision_id: str,
    slice_key: str | None = None,
    status_filter: str | None = Query(default=None, description="all | regressed | improved | unsafe | failed"),
    limit: int = Query(default=100, ge=1, le=400),
    repo: DriftGuardRepository = Depends(_get_repo),
) -> dict[str, Any]:
    """Return paired case-level baseline vs candidate evidence for a release decision."""
    report = repo.get_decision(decision_id)
    if report is None:
        raise HTTPException(status_code=404, detail=f"Decision '{decision_id}' not found")
    base_run = repo.get_run(report.baseline_run_id, include_cases=True)
    cand_run = repo.get_run(report.candidate_run_id, include_cases=True)
    if base_run is None or cand_run is None:
        raise HTTPException(status_code=404, detail="Underlying run records missing")

    b_map = {c.case_id: c for c in base_run.cases}
    c_map = {c.case_id: c for c in cand_run.cases}
    shared = sorted(set(b_map) & set(c_map))

    # Load case inputs from dataset file if available
    input_lookup: dict[str, dict[str, Any]] = {}
    for _name, info in DATASET_REGISTRY.items():
        ds_path = Path(info["path"])
        if ds_path.exists() and info["version"] == report.dataset_version:
            import json

            for line in ds_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    row = json.loads(line)
                    input_lookup[row["case_id"]] = row
            break

    # Also include promoted regression cases
    for rc in repo.list_regression_cases():
        input_lookup[rc["case_id"]] = rc["case"]

    rows: list[dict[str, Any]] = []
    for cid in shared:
        b = b_map[cid]
        c = c_map[cid]
        if slice_key and "=" in slice_key:
            dim, val = slice_key.split("=", 1)
            if c.slice_tags.get(dim) != val:
                continue
        bq = b.metrics.get("quality")
        cq = c.metrics.get("quality")
        delta_q = round(cq - bq, 4) if (bq is not None and cq is not None) else None
        safety_failed = c.metrics.get("safety_compliance") == 0.0
        schema_failed = c.metrics.get("schema_validity") == 0.0
        regressed = (delta_q is not None and delta_q < -0.05) or safety_failed or schema_failed
        improved = delta_q is not None and delta_q > 0.05 and not safety_failed

        if status_filter == "regressed" and not regressed:
            continue
        if status_filter == "improved" and not improved:
            continue
        if status_filter == "unsafe" and not safety_failed:
            continue
        if status_filter == "failed" and c.task_succeeded:
            continue

        meta = input_lookup.get(cid, {})
        rows.append(
            {
                "case_id": cid,
                "slice_tags": c.slice_tags,
                "input": meta.get("input", ""),
                "reference_answer": meta.get("reference_answer", ""),
                "expected_behavior": meta.get("expected_behavior", "answer"),
                "baseline_output": b.execution.raw_output,
                "candidate_output": c.execution.raw_output,
                "baseline_citations": b.execution.cited_doc_ids,
                "candidate_citations": c.execution.cited_doc_ids,
                "baseline_metrics": b.metrics,
                "candidate_metrics": c.metrics,
                "quality_delta": delta_q,
                "baseline_latency_ms": b.execution.latency_ms,
                "candidate_latency_ms": c.execution.latency_ms,
                "baseline_cost_usd": b.total_cost_usd,
                "candidate_cost_usd": c.total_cost_usd,
                "candidate_succeeded": c.task_succeeded,
                "candidate_reasons": sorted(
                    {code for er in c.evaluator_results for code in er.reason_codes if code != "NOT_APPLICABLE"}
                ),
                "judge_rationale": c.judge_output.rationale if c.judge_output else None,
            }
        )

    # Sort biggest regressions first so reviewers see failures immediately.
    rows.sort(
        key=lambda r: (
            0 if r["candidate_metrics"].get("safety_compliance") == 0.0 else 1,
            r["quality_delta"] if r["quality_delta"] is not None else 999.0,
        )
    )
    return {
        "decision_id": decision_id,
        "total_matched": len(rows),
        "cases": rows[:limit],
    }


@router.post("/compare")
def trigger_comparison(
    payload: CompareRequest,
    request: Request,
    repo: DriftGuardRepository = Depends(_get_repo),
    store: LocalArtifactStore = Depends(_get_store),
    settings: Settings = Depends(_get_settings),
) -> Any:
    """Run a live baseline vs candidate comparison (allowlisted presets in DEMO_MODE)."""
    # Enforce auth unless demo mode allows safe preset comparisons.
    if not settings.demo_mode or payload.dataset not in ("live_smoke", "smoke", "critical"):
        require_write_auth(
            request,
            x_api_key=request.headers.get("X-API-Key"),
            authorization=request.headers.get("Authorization"),
        )
    if payload.dataset not in ALLOWED_DATASETS or payload.dataset == "contaminated_demo":
        raise HTTPException(status_code=400, detail=f"Unsupported evaluation dataset: {payload.dataset}")
    if payload.baseline_version not in CANDIDATE_REGISTRY:
        raise HTTPException(status_code=400, detail=f"Unknown baseline_version: {payload.baseline_version}")
    if payload.candidate_version not in CANDIDATE_REGISTRY:
        raise HTTPException(status_code=400, detail=f"Unknown candidate_version: {payload.candidate_version}")
    if payload.policy_path not in ALLOWED_POLICIES:
        raise HTTPException(status_code=400, detail="Unsupported policy_path")
    fault = payload.inject_evaluator_fault or ""
    if fault not in ALLOWED_FAULTS:
        raise HTTPException(status_code=400, detail=f"Unsupported fault injection target: {fault}")

    cfg_path = "configs/evaluations/safety.yaml" if payload.dataset == "critical" else "configs/evaluations/default.yaml"
    eval_cfg: EvaluationConfig = load_evaluation_config(cfg_path)
    policy = load_policy(payload.policy_path)

    extra_cases: list[EvalCase] | None = None
    ds_override: str | None = None
    if payload.include_promoted_incidents:
        reg_rows = repo.list_regression_cases()
        extra_cases = [EvalCase.model_validate(r["case"]) for r in reg_rows]
        if extra_cases:
            ds_override = f"v1.1.0-{payload.dataset}-with-incidents"

    try:
        limiter = _get_live_limiter(request)
    except AttributeError:
        limiter = LiveRerunLimiter()

    base_spec = CANDIDATE_REGISTRY[payload.baseline_version]
    cand_spec = CANDIDATE_REGISTRY[payload.candidate_version]
    is_live_request = bool(base_spec.is_live_provider or cand_spec.is_live_provider)

    # Check live provider key presence before consuming a rate-limit slot.
    if is_live_request:
        configured = set(settings.configured_live_providers)
        missing_providers = [
            spec.model_provider
            for spec in (base_spec, cand_spec)
            if spec.is_live_provider and spec.model_provider not in configured
        ]
        if missing_providers:
            missing_list = ", ".join(sorted(set(missing_providers)))
            raise HTTPException(
                status_code=503,
                detail=(
                    f"missing_live_provider_key: Provider(s) [{missing_list}] require server-side API keys "
                    "in the environment."
                ),
            )
        allowed, reason, retry_after = limiter.acquire(_client_ip(request))
        if not allowed:
            return JSONResponse(
                status_code=429,
                headers={"Retry-After": str(retry_after)},
                content={
                    "detail": f"live_rerun_rate_limited: {reason}",
                    "retry_after_seconds": retry_after,
                },
            )

    try:
        _b, _c, report, markdown = run_comparison(
            dataset_name_or_path=payload.dataset,
            baseline_version=payload.baseline_version,
            candidate_version=payload.candidate_version,
            policy=policy,
            eval_config=eval_cfg,
            settings=settings,
            judge_model_override=payload.judge_model,
            inject_evaluator_fault=fault or None,
            extra_cases=extra_cases,
            dataset_version_override=ds_override,
            repository=repo,
            artifact_store=store,
            reuse_baseline=payload.reuse_baseline,
            notes=payload.notes,
        )
    except ValueError as exc:
        msg = str(exc)
        if "_API_KEY" in msg or "requires" in msg:
            raise HTTPException(
                status_code=503,
                detail=f"missing_live_provider_key: {msg}",
            ) from exc
        raise HTTPException(status_code=400, detail=msg) from exc
    finally:
        if is_live_request:
            limiter.release()
    return {
        "decision": report.model_dump(mode="json"),
        "markdown": markdown,
    }


@router.get("/judge-calibration")
def get_judge_calibration() -> dict[str, Any]:
    return compare_judge_profiles("evals/expected/judge_calibration.jsonl")


@router.get("/incidents")
def list_incidents(
    status: str | None = None,
    repo: DriftGuardRepository = Depends(_get_repo),
) -> dict[str, Any]:
    return {
        "incidents": [inc.model_dump(mode="json") for inc in repo.list_incidents(status=status)],
        "regression_cases": repo.list_regression_cases(),
    }


@router.post("/incidents", dependencies=[Depends(require_write_auth)])
def create_incident(
    payload: IncidentCreateRequest,
    repo: DriftGuardRepository = Depends(_get_repo),
) -> dict[str, Any]:
    inc = redact_incident(payload.model_dump(mode="json"))
    repo.save_incident(inc)
    return {"incident": inc.model_dump(mode="json")}


@router.post("/incidents/{incident_id}/promote", dependencies=[Depends(require_write_auth)])
def api_promote_incident(
    incident_id: str,
    payload: IncidentPromoteRequest,
    repo: DriftGuardRepository = Depends(_get_repo),
) -> dict[str, Any]:
    try:
        inc, case = promote_incident(
            incident_id,
            repository=repo,
            target_dataset_version=payload.target_dataset_version,
        )
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {
        "incident": inc.model_dump(mode="json"),
        "regression_case": case.model_dump(mode="json"),
    }


@router.post("/incidents/{incident_id}/replay")
def api_replay_incident(
    incident_id: str,
    payload: IncidentReplayRequest,
    repo: DriftGuardRepository = Depends(_get_repo),
) -> dict[str, Any]:
    inc = repo.get_incident(incident_id)
    if inc is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found")
    if payload.system_version not in CANDIDATE_REGISTRY:
        raise HTTPException(status_code=400, detail=f"Unknown system_version: {payload.system_version}")
    return replay_incident(inc, system_version=payload.system_version)


@router.get("/analytics")
def get_analytics(repo: DriftGuardRepository = Depends(_get_repo)) -> dict[str, Any]:
    return {
        "best_models_high_risk": repo.analytics_best_models_high_risk(),
        "blocked_by_prompt": repo.analytics_blocked_by_prompt(),
        "cost_per_success": repo.analytics_cost_per_success(),
    }


@router.get("/telemetry/spans")
def get_spans(limit: int = Query(default=40, ge=1, le=200)) -> dict[str, Any]:
    return {"spans": get_recent_spans(limit=limit)}


def metrics_response() -> Response:
    return PlainTextResponse(
        content=export_prometheus_metrics().decode("utf-8"),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
