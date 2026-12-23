"""Idempotent database seeding: verified live LLM snapshot + 7/7 offline fault suite + incidents.

Safe to run on every container boot (`DRIFTGUARD_AUTO_SEED=true`):
- Skips already-persisted live runs/decisions by primary key.
- Skips already-persisted deterministic fault-injection comparisons by `(candidate_version, injected_fault)`.
- Seeds PII-redacted production incidents and promotes `inc_2026_001` -> `reg_inc_2026_001`.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from driftguard.config import Settings, get_settings, load_evaluation_config
from driftguard.datasets.loader import load_dataset
from driftguard.datasets.registry import resolve_dataset_path
from driftguard.domain import EvaluationRunRecord, ReleaseDecisionReport
from driftguard.incidents import import_incidents_file, promote_incident
from driftguard.regression.policy import load_policy
from driftguard.runners.orchestrator import run_comparison
from driftguard.storage.artifacts import LocalArtifactStore
from driftguard.storage.db import create_db_engine, init_db, make_session_factory
from driftguard.storage.repositories import DriftGuardRepository

LIVE_SNAPSHOT_PATH = ROOT / "data/curated/live_reference_snapshot.json"


def _seed_live_snapshot(repository: DriftGuardRepository) -> dict[str, int]:
    """Load verified live Groq & NVIDIA snapshot runs/decisions idempotently."""
    stats = {"runs_inserted": 0, "runs_skipped": 0, "decisions_inserted": 0, "decisions_skipped": 0}
    if not LIVE_SNAPSHOT_PATH.exists():
        print(f"[SEED] Live snapshot not found at {LIVE_SNAPSHOT_PATH}; skipping.")
        return stats

    payload = json.loads(LIVE_SNAPSHOT_PATH.read_text(encoding="utf-8"))
    policy_dict = payload.get("policy_dict") or load_policy(
        "configs/policies/release_policy.yaml"
    ).model_dump(mode="json")

    _, _, live_smoke_path = resolve_dataset_path("live_smoke")
    live_cases = load_dataset(live_smoke_path) if live_smoke_path.exists() else None

    for raw_run in payload.get("runs", []):
        run = EvaluationRunRecord.model_validate(raw_run)
        if repository.get_run(run.run_id, include_cases=False) is not None:
            stats["runs_skipped"] += 1
            continue
        repository.save_run(run, cases=live_cases)
        stats["runs_inserted"] += 1

    for raw_dec in payload.get("decisions", []):
        dec = ReleaseDecisionReport.model_validate(raw_dec)
        if repository.get_decision(dec.decision_id) is not None:
            stats["decisions_skipped"] += 1
            continue
        run_obj = repository.get_run(dec.candidate_run_id, include_cases=False)
        prompt_ver = run_obj.system_manifest.prompt_version if run_obj else "prompt-v18"
        repository.save_decision(dec, policy_dict=policy_dict, prompt_version=prompt_ver)
        stats["decisions_inserted"] += 1

    print(
        f"[SEED] Live snapshot: runs +{stats['runs_inserted']} (skip {stats['runs_skipped']}), "
        f"decisions +{stats['decisions_inserted']} (skip {stats['decisions_skipped']})"
    )
    return stats


def seed_database(
    settings: Settings | None = None,
    repository: DriftGuardRepository | None = None,
    artifact_store: LocalArtifactStore | None = None,
    dataset: str = "critical",
    include_live_snapshot: bool = True,
) -> list[dict[str, object]]:
    """Idempotently seed verified live runs, 7/7 deterministic fault suite, and incidents."""
    cfg = settings or get_settings()
    if repository is None:
        engine = create_db_engine(cfg.database_url)
        init_db(engine)
        repository = DriftGuardRepository(make_session_factory(engine))
    if artifact_store is None:
        artifact_store = LocalArtifactStore(cfg.artifact_root)

    if include_live_snapshot:
        _seed_live_snapshot(repository)

    eval_cfg = load_evaluation_config(
        "configs/evaluations/safety.yaml" if dataset == "critical" else "configs/evaluations/default.yaml"
    )
    policy = load_policy("configs/policies/release_policy.yaml")

    existing_keys: set[tuple[str, str, str | None]] = {
        (d.baseline_version, d.candidate_version, d.injected_fault)
        for d in repository.list_decisions(limit=200)
        if not d.is_live_provider
    }

    scenarios: list[tuple[str, str | None, str]] = [
        ("healthy_v18", None, "Demo 1: Healthy release v17 -> v18"),
        ("hidden_hindi_regress_v19", None, "Demo 2 / Failure 1: Hidden Hindi prompt regression"),
        ("operational_regress_v20", None, "Demo 3 / Failure 2: Operational latency & cost budget breach"),
        ("retrieval_regress_v21", None, "Failure 6: Retrieval top_k=1 & chunk truncation regression"),
        ("slice_masking_v22", None, "Failure 7: Simpson's Paradox high-risk slice masking"),
        ("safety_regress_v24", None, "Hard Policy: Safety guardrail bypass"),
        ("schema_regress_v25", None, "Hard Policy: Structured output JSON prose wrapper"),
        ("healthy_v18", "groundedness", "Failure 5: Simulated groundedness evaluator crash"),
    ]

    summaries: list[dict[str, object]] = []
    for candidate_version, fault, note in scenarios:
        # Match actual manifest injected_fault strings written by orchestrator/candidate specs.
        already_present = any(
            bv == "baseline_v17"
            and cv == candidate_version
            and (
                (fault is None and (inj is None or not inj.startswith("evaluator_crash:")))
                or (fault is not None and inj == f"evaluator_crash:{fault}")
            )
            for bv, cv, inj in existing_keys
        )
        if already_present:
            continue

        _b, _c, report, _md = run_comparison(
            dataset_name_or_path=dataset,
            baseline_version="baseline_v17",
            candidate_version=candidate_version,
            policy=policy,
            eval_config=eval_cfg,
            settings=cfg,
            inject_evaluator_fault=fault,
            repository=repository,
            artifact_store=artifact_store,
            reuse_baseline=True,
            notes=note,
        )
        summaries.append(
            {
                "candidate": candidate_version,
                "fault": fault,
                "decision": report.decision.value,
                "reasons": report.reasons,
                "slice_masking": report.slice_masking_detected,
                "masked_slices": report.masked_slices,
            }
        )
        print(
            f"[SEED] baseline_v17 -> {candidate_version} (fault={fault}) => "
            f"{report.decision.value} reasons={len(report.reasons)}"
        )

    # Seed production incidents idempotently and promote inc_2026_001 once
    inc_file = ROOT / "data/raw/production_incidents.jsonl"
    if inc_file.exists():
        existing_inc_ids = {inc.incident_id for inc in repository.list_incidents()}
        if not existing_inc_ids:
            import_incidents_file(inc_file, repository=repository)
            print("[SEED] Imported 4 synthetic PII-redacted production incidents.")
        target_inc = repository.get_incident("inc_2026_001")
        if target_inc is not None and not target_inc.converted_case_id:
            promote_incident("inc_2026_001", repository=repository, target_dataset_version="v1.1.0-rc")
            print("[SEED] Promoted inc_2026_001 -> reg_inc_2026_001")

    return summaries


if __name__ == "__main__":
    seed_database()
