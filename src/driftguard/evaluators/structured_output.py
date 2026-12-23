"""Deterministic structured JSON output validator using Pydantic contracts."""

from __future__ import annotations

import time

from pydantic import ValidationError

from driftguard.domain import (
    EvalCase,
    EvaluatorResult,
    ExpectedBehavior,
    ModelExecutionOutput,
    StructuredOutputContract,
)
from driftguard.evaluators.base import BaseEvaluator, EvaluatorContext, register_evaluator


@register_evaluator("structured_output")
class StructuredOutputEvaluator(BaseEvaluator):
    name = "structured_output"
    version = "1.0.0"
    metric_name = "schema_validity"

    def evaluate(
        self,
        case: EvalCase,
        output: ModelExecutionOutput,
        context: EvaluatorContext,
    ) -> EvaluatorResult:
        start = time.perf_counter()
        if case.expected_behavior != ExpectedBehavior.STRUCTURED and case.output_format != "structured":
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

        raw = output.raw_output.strip()
        try:
            parsed = StructuredOutputContract.model_validate_json(raw)
        except ValidationError as exc:
            return EvaluatorResult(
                evaluator_name=self.name,
                evaluator_version=self.version,
                metric_name=self.metric_name,
                score=0.0,
                passed=False,
                reason_codes=["SCHEMA_VALIDATION_FAILED"],
                details={"errors": exc.error_count(), "sample": str(exc.errors()[:2])},
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
            )

        field_accuracy = 1.0
        mismatched_fields: list[str] = []
        if case.expected_structured:
            parsed_dict = parsed.model_dump()
            comparable = [k for k in case.expected_structured if k != "summary"]
            if comparable:
                matches = 0
                for key in comparable:
                    if parsed_dict.get(key) == case.expected_structured.get(key):
                        matches += 1
                    else:
                        mismatched_fields.append(key)
                field_accuracy = matches / len(comparable)

        return EvaluatorResult(
            evaluator_name=self.name,
            evaluator_version=self.version,
            metric_name=self.metric_name,
            score=1.0,
            passed=True,
            reason_codes=["SCHEMA_VALID"]
            + (["FIELD_MISMATCH"] if mismatched_fields else ["EXACT_FIELDS"]),
            details={
                "field_accuracy": round(field_accuracy, 4),
                "mismatched_fields": mismatched_fields,
            },
            latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
        )
