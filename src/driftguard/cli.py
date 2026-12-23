"""DriftGuard command-line interface."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from driftguard.config import get_settings, load_evaluation_config
from driftguard.datasets.registry import DATASET_REGISTRY
from driftguard.datasets.versioning import validate_dataset_file
from driftguard.domain import DecisionStatus
from driftguard.evaluators.base import list_registered_evaluators
from driftguard.incidents import import_incidents_file, promote_incident, replay_incident
from driftguard.logging import configure_logging
from driftguard.models.candidate import list_candidates
from driftguard.observability import init_telemetry
from driftguard.regression.policy import load_policy
from driftguard.runners.orchestrator import (
    compare_judge_profiles,
    execute_evaluation_run,
    run_comparison,
)
from driftguard.storage.artifacts import LocalArtifactStore
from driftguard.storage.db import create_db_engine, init_db, make_session_factory
from driftguard.storage.repositories import DriftGuardRepository

app = typer.Typer(
    name="driftguard",
    help="Production AI model regression detection and release-gating CLI.",
    no_args_is_help=True,
)
incidents_app = typer.Typer(help="Production failure loop: import, promote, and replay incidents.")
app.add_typer(incidents_app, name="incidents")

console = Console()


def _bootstrap_storage() -> tuple[DriftGuardRepository, LocalArtifactStore]:
    settings = get_settings()
    configure_logging(settings.log_level)
    init_telemetry(settings.otel_service_name, settings.otel_exporter_otlp_endpoint)
    engine = create_db_engine(settings.database_url)
    init_db(engine)
    repo = DriftGuardRepository(make_session_factory(engine))
    store = LocalArtifactStore(settings.artifact_root)
    return repo, store


@app.command("list-systems")
def cmd_list_systems() -> None:
    """List registered reference and fault-injection system versions."""
    table = Table(title="Registered Meridian Assistant Versions")
    table.add_column("System Version", style="cyan")
    table.add_column("Model")
    table.add_column("Prompt")
    table.add_column("Top-K")
    table.add_column("Injected Fault", style="yellow")
    for spec in list_candidates():
        table.add_row(
            spec.system_version,
            spec.model_name,
            spec.prompt_version,
            str(spec.top_k),
            spec.injected_fault or "-",
        )
    console.print(table)


@app.command("list-evaluators")
def cmd_list_evaluators() -> None:
    """List all registered deterministic and LLM-judge evaluator plugins."""
    console.print("Registered evaluators:", ", ".join(list_registered_evaluators()))


@app.command("validate-dataset")
def cmd_validate_dataset(
    dataset: Annotated[str, typer.Argument(help="Dataset name or JSONL path")],
    near_dup_threshold: Annotated[float, typer.Option(help="Jaccard similarity cutoff")] = 0.85,
    strict: Annotated[bool, typer.Option(help="Exit non-zero if contamination detected")] = True,
) -> None:
    """Inspect dataset hash, slice coverage, duplicates, and contamination signals."""
    meta, is_clean = validate_dataset_file(dataset, near_dup_threshold=near_dup_threshold)
    status = "[green]CLEAN[/green]" if is_clean else "[red]CONTAMINATED[/red]"
    console.print(
        Panel(
            f"Dataset: [bold]{meta.dataset_name}[/bold] ({meta.dataset_version})\n"
            f"Hash: {meta.dataset_hash[:16]}\n"
            f"Cases: {meta.case_count} | Status: {status}\n"
            f"Duplicate IDs: {len(meta.duplicate_case_ids)} | Near-duplicate pairs: {len(meta.near_duplicate_pairs)}",
            title="Dataset Integrity Check",
        )
    )
    if meta.warnings:
        for w in meta.warnings:
            console.print(f"  [yellow]! {w}[/yellow]")
    if meta.near_duplicate_pairs:
        for a, b, sim in meta.near_duplicate_pairs[:5]:
            console.print(f"    near-dup: {a} <-> {b} (Jaccard={sim:.3f})")
    if strict and not is_clean:
        raise typer.Exit(code=2)


@app.command("run")
def cmd_run(
    dataset: Annotated[str, typer.Option(help="Dataset registry key or JSONL path")] = "smoke",
    system: Annotated[str, typer.Option(help="Candidate system version")] = "baseline_v17",
    config: Annotated[str, typer.Option(help="Evaluation YAML config path")] = "configs/evaluations/default.yaml",
    judge_model: Annotated[str | None, typer.Option(help="Override judge model/rubric")] = None,
    inject_fault: Annotated[str | None, typer.Option(help="Simulate evaluator crash (e.g. groundedness)")] = None,
    persist: Annotated[bool, typer.Option(help="Persist run into configured DB")] = True,
    output_json: Annotated[str | None, typer.Option(help="Optional path to write full run JSON")] = None,
) -> None:
    """Execute one evaluation run and display multi-dimensional metrics."""
    settings = get_settings()
    eval_cfg = load_evaluation_config(config)
    repo, store = _bootstrap_storage() if persist else (None, None)

    run, _ = execute_evaluation_run(
        dataset_name_or_path=dataset,
        system_version=system,
        eval_config=eval_cfg,
        settings=settings,
        judge_model_override=judge_model,
        inject_evaluator_fault=inject_fault,
        repository=repo,
        artifact_store=store,
    )

    table = Table(title=f"DriftGuard Run: {run.run_id} ({run.system_manifest.system_version})")
    table.add_column("Metric", style="cyan")
    table.add_column("Mean", justify="right")
    table.add_column("95% CI", justify="right")
    table.add_column("Count", justify="right")
    table.add_column("Missing", justify="right")
    for name, agg in sorted(run.metrics.items()):
        mean_str = f"{agg.mean:.4f}" if agg.mean is not None else "[red]MISSING[/red]"
        ci_str = (
            f"[{agg.ci_lower:.3f}, {agg.ci_upper:.3f}]"
            if agg.ci_lower is not None and agg.ci_upper is not None
            else "-"
        )
        table.add_row(name, mean_str, ci_str, str(agg.count), str(agg.missing_count))
    console.print(table)
    console.print(
        f"Latency p50={run.latency.p50_ms:.1f}ms p95={run.latency.p95_ms:.1f}ms | "
        f"Total Cost=${run.cost.total_cost_usd:.5f} | "
        f"Success={run.success_count}/{run.total_cases} | "
        f"Eval Errors={run.evaluator_error_count} | Status={run.status}"
    )
    if output_json:
        Path(output_json).parent.mkdir(parents=True, exist_ok=True)
        Path(output_json).write_text(run.model_dump_json(indent=2), encoding="utf-8")


@app.command("compare")
def cmd_compare(
    dataset: Annotated[str, typer.Option(help="Dataset registry key or JSONL path")] = "smoke",
    baseline: Annotated[str, typer.Option(help="Approved baseline system version")] = "baseline_v17",
    candidate: Annotated[str, typer.Option(help="Candidate system version")] = "healthy_v18",
    policy_path: Annotated[str, typer.Option("--policy", help="Release policy YAML")] = "configs/policies/release_policy.yaml",
    config: Annotated[str, typer.Option(help="Evaluation YAML config")] = "configs/evaluations/default.yaml",
    inject_fault: Annotated[str | None, typer.Option(help="Inject evaluator crash on candidate")] = None,
    output_format: Annotated[str, typer.Option("--format", help="table | markdown | json")] = "table",
    output_file: Annotated[str | None, typer.Option("--output", help="Optional output file path")] = None,
    fail_on_block: Annotated[bool, typer.Option(help="Exit code 1 when decision is BLOCK")] = False,
    persist: Annotated[bool, typer.Option(help="Persist runs & decision in DB")] = True,
) -> None:
    """Compare baseline vs candidate on a frozen dataset and emit a release decision."""
    settings = get_settings()
    eval_cfg = load_evaluation_config(config)
    policy = load_policy(policy_path)
    repo, store = _bootstrap_storage() if persist else (None, None)

    _base, _cand, report, markdown = run_comparison(
        dataset_name_or_path=dataset,
        baseline_version=baseline,
        candidate_version=candidate,
        policy=policy,
        eval_config=eval_cfg,
        settings=settings,
        inject_evaluator_fault=inject_fault,
        repository=repo,
        artifact_store=store,
    )

    if output_format == "json":
        rendered = report.model_dump_json(indent=2)
        console.print(rendered)
    elif output_format == "markdown":
        rendered = markdown
        console.print(rendered)
    else:
        color = {"PASS": "green", "WARN": "yellow", "BLOCK": "red"}[report.decision.value]
        console.print(
            Panel(
                f"Decision: [{color} bold]{report.decision.value}[/{color} bold]\n"
                f"Baseline: {report.baseline_version} -> Candidate: {report.candidate_version}\n"
                f"Dataset: {report.dataset_version} ({report.dataset_hash[:12]})\n"
                f"Slice Masking Detected: {report.slice_masking_detected} {report.masked_slices}\n"
                f"Reasons: {', '.join(report.reasons) or 'none'}",
                title="DriftGuard Release Gate",
            )
        )
        tbl = Table(title="Metric Deltas")
        tbl.add_column("Metric", style="cyan")
        tbl.add_column("Baseline", justify="right")
        tbl.add_column("Candidate", justify="right")
        tbl.add_column("Delta", justify="right")
        tbl.add_column("p-value", justify="right")
        tbl.add_column("Test")
        for m in report.metric_comparisons:
            b = f"{m.baseline_mean:.4f}" if m.baseline_mean is not None else "MISSING"
            c = f"{m.candidate_mean:.4f}" if m.candidate_mean is not None else "MISSING"
            d = f"{m.delta:+.4f}" if m.delta is not None else "N/A"
            p = f"{m.p_value:.4f}" if m.p_value is not None else "-"
            tbl.add_row(m.metric_name, b, c, d, p, m.test_name)
        console.print(tbl)
        rendered = markdown

    if output_file:
        out_p = Path(output_file)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(rendered, encoding="utf-8")

    if fail_on_block and report.decision == DecisionStatus.BLOCK:
        raise typer.Exit(code=1)


@app.command("judge-calibration")
def cmd_judge_calibration(
    calibration_file: Annotated[str, typer.Option(help="Human-labeled calibration JSONL")] = "evals/expected/judge_calibration.jsonl",
) -> None:
    """Measure inter-rater agreement and verbosity bias across judge rubric versions."""
    result = compare_judge_profiles(calibration_file)
    table = Table(title=f"Judge Calibration vs Human Labels (n={result['item_count']})")
    table.add_column("Judge Profile", style="cyan")
    table.add_column("Exact Acc", justify="right")
    table.add_column("Cohen κ", justify="right")
    table.add_column("Weighted κ", justify="right")
    table.add_column("Pearson r", justify="right")
    table.add_column("Bias", justify="right")
    for name, stats in result["judges"].items():
        table.add_row(
            name,
            f"{stats['exact_agreement']:.3f}",
            f"{stats['cohens_kappa']:.3f}",
            f"{stats['quadratic_weighted_kappa']:.3f}",
            f"{stats['pearson_r']:.3f}",
            f"{stats['mean_bias']:+.3f}",
        )
    console.print(table)
    console.print(json.dumps(result["pairwise_agreement"], indent=2))


@app.command("history")
def cmd_history(limit: int = 20) -> None:
    """Show recent persisted evaluation runs."""
    repo, _ = _bootstrap_storage()
    runs = repo.list_runs(limit=limit)
    table = Table(title="Recent DriftGuard Runs")
    table.add_column("Run ID", style="cyan")
    table.add_column("System")
    table.add_column("Dataset")
    table.add_column("Quality", justify="right")
    table.add_column("p95 ms", justify="right")
    table.add_column("Cost USD", justify="right")
    table.add_column("Status")
    for r in runs:
        q = r["metrics"].get("quality")
        table.add_row(
            r["run_id"],
            r["system_version"],
            r["dataset_version"],
            f"{q:.4f}" if q is not None else "MISSING",
            f"{r['p95_latency_ms']:.1f}",
            f"{r['cost_usd']:.5f}",
            r["status"],
        )
    console.print(table)


@app.command("analytics")
def cmd_analytics() -> None:
    """Run portfolio analytical SQL queries over stored runs and decisions."""
    repo, _ = _bootstrap_storage()
    console.print("[bold]Best models on high_risk slice:[/bold]")
    console.print(json.dumps(repo.analytics_best_models_high_risk(), indent=2))
    console.print("[bold]Blocked runs by prompt version:[/bold]")
    console.print(json.dumps(repo.analytics_blocked_by_prompt(), indent=2))
    console.print("[bold]Cost per successful task:[/bold]")
    console.print(json.dumps(repo.analytics_cost_per_success(), indent=2))


@app.command("list-datasets")
def cmd_list_datasets() -> None:
    """List registered dataset tiers."""
    table = Table(title="Dataset Registry")
    table.add_column("Name", style="cyan")
    table.add_column("Version")
    table.add_column("Path")
    table.add_column("Description")
    for name, info in DATASET_REGISTRY.items():
        table.add_row(name, info["version"], info["path"], info["description"])
    console.print(table)


@incidents_app.command("import")
def cmd_incidents_import(
    path: Annotated[str, typer.Argument(help="JSONL path of production incidents")] = "data/raw/production_incidents.jsonl",
) -> None:
    """Import and PII-redact production incidents into the database."""
    repo, _ = _bootstrap_storage()
    imported = import_incidents_file(path, repository=repo)
    for inc in imported:
        console.print(
            f"[green]Imported[/green] {inc.incident_id} ({inc.failure_category}) redacted={inc.redacted_types}"
        )


@incidents_app.command("promote")
def cmd_incidents_promote(
    incident_id: Annotated[str, typer.Argument(help="Incident ID to convert into a regression case")],
    target_version: Annotated[str, typer.Option(help="Target dataset version tag")] = "v1.1.0-rc",
) -> None:
    """Convert a triaged production incident into a permanent regression EvalCase."""
    repo, _ = _bootstrap_storage()
    inc, case = promote_incident(incident_id, repository=repo, target_dataset_version=target_version)
    console.print(
        f"[green]Promoted[/green] {inc.incident_id} -> regression case [bold]{case.case_id}[/bold] ({target_version})"
    )


@incidents_app.command("replay")
def cmd_incidents_replay(
    incident_id: Annotated[str, typer.Argument(help="Incident ID to replay")],
    system: Annotated[str, typer.Option(help="System version to test")] = "baseline_v17",
) -> None:
    """Replay a production incident against a specific candidate system version."""
    repo, _ = _bootstrap_storage()
    inc = repo.get_incident(incident_id)
    if inc is None:
        console.print(f"[red]Incident not found: {incident_id}[/red]")
        raise typer.Exit(code=1)
    result = replay_incident(inc, system_version=system)
    console.print(json.dumps(result, indent=2, ensure_ascii=False))
