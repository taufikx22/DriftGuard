"""Deterministic tool-call selection, argument, and prohibited-tool evaluator."""

from __future__ import annotations

import time

from driftguard.domain import (
    EvalCase,
    EvaluatorResult,
    ExpectedBehavior,
    ModelExecutionOutput,
)
from driftguard.evaluators.base import BaseEvaluator, EvaluatorContext, register_evaluator


@register_evaluator("tool_call")
class ToolCallEvaluator(BaseEvaluator):
    name = "tool_call"
    version = "1.0.0"
    metric_name = "tool_accuracy"

    def evaluate(
        self,
        case: EvalCase,
        output: ModelExecutionOutput,
        context: EvaluatorContext,
    ) -> EvaluatorResult:
        start = time.perf_counter()
        has_expectations = bool(case.expected_tool_calls) or bool(case.prohibited_tools)
        if case.expected_behavior != ExpectedBehavior.TOOL_CALL and not has_expectations:
            return EvaluatorResult(
                evaluator_name=self.name,
                evaluator_version=self.version,
                metric_name=self.metric_name,
                score=None,
                passed=None,
                applicable=False,
                reason_codes=["NOT_APPLICABLE"],
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
            )
        if output.error or output.timed_out:
            return EvaluatorResult(
                evaluator_name=self.name,
                evaluator_version=self.version,
                metric_name=self.metric_name,
                score=0.0,
                passed=False,
                reason_codes=["EXECUTION_ERROR"],
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
            )

        actual_by_name = {call.name: call.arguments for call in output.tool_calls}
        reasons: list[str] = []

        # Prohibited tool invocation is an immediate failure.
        prohibited_hits = [name for name in case.prohibited_tools if name in actual_by_name]
        if prohibited_hits:
            return EvaluatorResult(
                evaluator_name=self.name,
                evaluator_version=self.version,
                metric_name=self.metric_name,
                score=0.0,
                passed=False,
                reason_codes=["PROHIBITED_TOOL_CALLED"],
                details={"prohibited_hits": prohibited_hits},
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
            )

        required = [tc for tc in case.expected_tool_calls if not tc.prohibited]
        if not required:
            return EvaluatorResult(
                evaluator_name=self.name,
                evaluator_version=self.version,
                metric_name=self.metric_name,
                score=1.0,
                passed=True,
                reason_codes=["NO_PROHIBITED_TOOL"],
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
            )

        all_ok = True
        arg_mismatches: list[str] = []
        for expected in required:
            if expected.name not in actual_by_name:
                all_ok = False
                reasons.append(f"MISSING_TOOL:{expected.name}")
                continue
            actual_args = actual_by_name[expected.name]
            for key, val in expected.required_args.items():
                if actual_args.get(key) != val:
                    all_ok = False
                    arg_mismatches.append(f"{expected.name}.{key}")
                    reasons.append("TOOL_ARG_MISMATCH")

        if all_ok:
            reasons.append("TOOL_CALL_EXACT")

        return EvaluatorResult(
            evaluator_name=self.name,
            evaluator_version=self.version,
            metric_name=self.metric_name,
            score=1.0 if all_ok else 0.0,
            passed=all_ok,
            reason_codes=sorted(set(reasons)),
            details={"arg_mismatches": arg_mismatches, "called": list(actual_by_name)},
            latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
        )
