"""Bounded concurrent evaluation case runner using a thread pool."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from driftguard.domain import EvalCase, ModelExecutionOutput
from driftguard.models.provider import BaseSystemRunner
from driftguard.runners.retry import execute_with_retry


def run_parallel(
    runner: BaseSystemRunner,
    cases: list[EvalCase],
    max_workers: int = 4,
    seed: int = 42,
    max_retries: int = 2,
) -> list[tuple[EvalCase, ModelExecutionOutput]]:
    """Execute cases concurrently while preserving original dataset order."""
    if max_workers <= 1 or len(cases) <= 1:
        from driftguard.runners.batch import run_batch

        return run_batch(runner, cases, seed=seed, max_retries=max_retries)

    results_by_id: dict[str, tuple[EvalCase, ModelExecutionOutput]] = {}

    def _run_one(case: EvalCase) -> tuple[EvalCase, ModelExecutionOutput]:
        try:
            out, retries = execute_with_retry(
                lambda: runner.execute(case, seed=seed),
                max_retries=max_retries,
            )
            out.retries = retries
        except Exception as exc:
            out = ModelExecutionOutput(
                case_id=case.case_id,
                raw_output="",
                error=f"{type(exc).__name__}: {exc}",
                retries=max_retries,
            )
        return case, out

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = [pool.submit(_run_one, case) for case in cases]
        for fut in as_completed(futures):
            case, out = fut.result()
            results_by_id[case.case_id] = (case, out)

    return [results_by_id[case.case_id] for case in cases]
