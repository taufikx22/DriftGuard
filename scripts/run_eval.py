"""Convenience script to run a benchmark comparison and print the Markdown decision."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from driftguard.config import load_evaluation_config
from driftguard.regression.policy import load_policy
from driftguard.runners.orchestrator import run_comparison


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a DriftGuard comparison.")
    parser.add_argument("--dataset", default="full")
    parser.add_argument("--baseline", default="baseline_v17")
    parser.add_argument("--candidate", default="healthy_v18")
    parser.add_argument("--policy", default="configs/policies/release_policy.yaml")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    cfg_map = {
        "smoke": "configs/evaluations/default.yaml",
        "critical": "configs/evaluations/safety.yaml",
        "full": "configs/evaluations/regression.yaml",
    }
    eval_cfg = load_evaluation_config(cfg_map.get(args.dataset, "configs/evaluations/default.yaml"))
    policy = load_policy(args.policy)
    _b, _c, report, md = run_comparison(
        dataset_name_or_path=args.dataset,
        baseline_version=args.baseline,
        candidate_version=args.candidate,
        policy=policy,
        eval_config=eval_cfg,
    )
    print(md)
    if args.output:
        Path(args.output).parent.mkdir(parents=True, exist_ok=True)
        Path(args.output).write_text(md, encoding="utf-8")
    if report.decision.value == "BLOCK":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
