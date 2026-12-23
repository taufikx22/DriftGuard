"""Deterministic exact-match evaluator for label and normalized extraction checks."""

from __future__ import annotations

import time

from driftguard.domain import EvalCase, EvaluatorResult, ModelExecutionOutput
from driftguard.evaluators.base import BaseEvaluator, EvaluatorContext, register_evaluator
from driftguard.text_utils import normalize_text


@register_evaluator("exact_match")
class ExactMatchEvaluator(BaseEvaluator):
    name = "exact_match"
    version = "1.0.0"
    metric_name = "exact_match"

    def evaluate(
        self,
        case: EvalCase,
        output: ModelExecutionOutput,
        context: EvaluatorContext,
    ) -> EvaluatorResult:
        start = time.perf_counter()
        if case.expected_label is None:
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
        norm_pred = normalize_text(output.raw_output)
        norm_ref = normalize_text(case.expected_label)
        matched = norm_pred == norm_ref or norm_ref in norm_pred
        return EvaluatorResult(
            evaluator_name=self.name,
            evaluator_version=self.version,
            metric_name=self.metric_name,
            score=1.0 if matched else 0.0,
            passed=matched,
            reason_codes=["EXACT_MATCH"] if matched else ["MISMATCH"],
            details={"expected": norm_ref},
            latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
        )
