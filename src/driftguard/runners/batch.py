"""Sequential batch case executor."""

from __future__ import annotations

from collections.abc import Callable

from driftguard.domain import EvalCase, ModelExecutionOutput
from driftguard.models.provider import BaseSystemRunner
from driftguard.runners.retry import execute_with_retry


def run_batch(
    runner: BaseSystemRunner,
    cases: list[EvalCase],
    seed: int = 42,
    max_retries: int = 2,
    on_case_done: Callable[[EvalCase, ModelExecutionOutput], None] | None = None,
) -> list[tuple[EvalCase, ModelExecutionOutput]]:
    """Execute evaluation cases sequentially with bounded retry."""
    outputs: list[tuple[EvalCase, ModelExecutionOutput]] = []
    for case in cases:
        def _invoke(c: EvalCase = case) -> ModelExecutionOutput:
            return runner.execute(c, seed=seed)

        try:
            result, retries = execute_with_retry(_invoke, max_retries=max_retries)
            result.retries = retries
        except Exception as exc:
            result = ModelExecutionOutput(
                case_id=case.case_id,
                raw_output="",
                error=f"{type(exc).__name__}: {exc}",
                retries=max_retries,
            )
        outputs.append((case, result))
        if on_case_done:
            on_case_done(case, result)
    return outputs
