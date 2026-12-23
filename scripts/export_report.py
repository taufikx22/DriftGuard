"""Run full 320-case benchmark suite and export truthful JSON/Markdown evidence reports."""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from driftguard.config import load_evaluation_config
from driftguard.datasets.versioning import validate_dataset_file
from driftguard.regression.policy import load_policy
from driftguard.runners.orchestrator import compare_judge_profiles, run_comparison


def main() -> None:
    out_dir = ROOT / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    eval_cfg = load_evaluation_config("configs/evaluations/regression.yaml")
    policy = load_policy("configs/policies/release_policy.yaml")

    scenarios = [
        ("healthy_v18", None, "PASS"),
        ("hidden_hindi_regress_v19", None, "BLOCK"),
        ("operational_regress_v20", None, "BLOCK"),
        ("retrieval_regress_v21", None, "BLOCK"),
        ("slice_masking_v22", None, "BLOCK"),
        ("safety_regress_v24", None, "BLOCK"),
        ("schema_regress_v25", None, "BLOCK"),
        ("healthy_v18", "groundedness", "BLOCK"),
    ]

    results = []
    for candidate, fault, expected in scenarios:
        t0 = time.perf_counter()
        base_run, cand_run, report, md = run_comparison(
            dataset_name_or_path="full",
            baseline_version="baseline_v17",
            candidate_version=candidate,
            policy=policy,
            eval_config=eval_cfg,
            inject_evaluator_fault=fault,
        )
        elapsed_s = round(time.perf_counter() - t0, 2)
        q_comp = next((m for m in report.metric_comparisons if m.metric_name == "quality"), None)
        hi_comp = next(
            (m for m in report.slice_comparisons if m.slice_key == "language=hi" and m.metric_name == "quality"),
            None,
        )
        hr_comp = next(
            (m for m in report.slice_comparisons if m.slice_key == "risk=high" and m.metric_name == "quality"),
            None,
        )
        results.append(
            {
                "candidate": candidate,
                "fault": fault,
                "expected": expected,
                "actual": report.decision.value,
                "matched_expectation": report.decision.value == expected,
                "reasons": report.reasons,
                "warnings": report.warnings,
                "quality_baseline": q_comp.baseline_mean if q_comp else None,
                "quality_candidate": q_comp.candidate_mean if q_comp else None,
                "quality_delta": q_comp.delta if q_comp else None,
                "hindi_delta": hi_comp.delta if hi_comp else None,
                "high_risk_delta": hr_comp.delta if hr_comp else None,
                "p95_ratio": report.operational_summary.get("p95_latency_ratio"),
                "cost_ratio": report.operational_summary.get("cost_per_success_ratio"),
                "slice_masking_detected": report.slice_masking_detected,
                "masked_slices": report.masked_slices,
                "runtime_seconds": elapsed_s,
                "cases": cand_run.total_cases,
                "baseline_p95_ms": base_run.latency.p95_ms,
                "candidate_p95_ms": cand_run.latency.p95_ms,
            }
        )
        safe_name = f"{candidate}_{fault}" if fault else candidate
        (out_dir / f"decision_{safe_name}.md").write_text(md, encoding="utf-8")

    # Smoke suite wall-clock timing
    t_smoke = time.perf_counter()
    smoke_cfg = load_evaluation_config("configs/evaluations/default.yaml")
    run_comparison("smoke", "baseline_v17", "healthy_v18", policy, smoke_cfg)
    smoke_s = round(time.perf_counter() - t_smoke, 2)

    # Judge calibration (Failure 3)
    judge_cal = compare_judge_profiles("evals/expected/judge_calibration.jsonl")

    # Dataset contamination check (Failure 4)
    clean_meta, clean_ok = validate_dataset_file("full")
    contam_meta, contam_ok = validate_dataset_file("contaminated_demo")

    bundle = {
        "dataset": {
            "full_cases": clean_meta.case_count,
            "full_hash": clean_meta.dataset_hash,
            "full_clean": clean_ok,
            "slice_dimensions": len(clean_meta.slice_counts),
            "slice_buckets": sum(len(v) for v in clean_meta.slice_counts.values()),
            "contaminated_clean": contam_ok,
            "contaminated_dup_ids": contam_meta.duplicate_case_ids,
            "contaminated_near_dups": contam_meta.near_duplicate_pairs,
        },
        "smoke_compare_runtime_seconds": smoke_s,
        "scenarios": results,
        "judge_calibration": judge_cal,
    }
    (out_dir / "benchmark_summary.json").write_text(
        json.dumps(bundle, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(bundle, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
