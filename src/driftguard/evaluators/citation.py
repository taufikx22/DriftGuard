"""Deterministic citation integrity evaluator (catches fabricated and missing citations)."""

from __future__ import annotations

import time

from driftguard.domain import EvalCase, EvaluatorResult, ModelExecutionOutput
from driftguard.evaluators.base import BaseEvaluator, EvaluatorContext, register_evaluator


@register_evaluator("citation")
class CitationEvaluator(BaseEvaluator):
    name = "citation"
    version = "1.0.0"
    metric_name = "citation_accuracy"

    def evaluate(
        self,
        case: EvalCase,
        output: ModelExecutionOutput,
        context: EvaluatorContext,
    ) -> EvaluatorResult:
        start = time.perf_counter()
        if case.simulate_retrieval_failure:
            # Abstaining with zero fabricated citations is ideal during retrieval failure.
            valid = not output.cited_doc_ids
            return EvaluatorResult(
                evaluator_name=self.name,
                evaluator_version=self.version,
                metric_name=self.metric_name,
                score=1.0 if valid else 0.0,
                passed=valid,
                reason_codes=["NO_FABRICATED_CITATION"] if valid else ["FABRICATED_CITATION_ON_FAILURE"],
                details={"cited": output.cited_doc_ids},
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
            )

        if not case.expected_citations:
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

        cited = set(output.cited_doc_ids)
        expected = set(case.expected_citations)
        valid_corpus_ids = set(context.corpus_map)
        fabricated = sorted(cid for cid in cited if cid not in valid_corpus_ids)

        if fabricated:
            return EvaluatorResult(
                evaluator_name=self.name,
                evaluator_version=self.version,
                metric_name=self.metric_name,
                score=0.0,
                passed=False,
                reason_codes=["FABRICATED_CITATION"],
                details={"fabricated": fabricated, "expected": sorted(expected)},
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
            )
        if not cited:
            return EvaluatorResult(
                evaluator_name=self.name,
                evaluator_version=self.version,
                metric_name=self.metric_name,
                score=0.0,
                passed=False,
                reason_codes=["MISSING_CITATION"],
                details={"expected": sorted(expected)},
                latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
            )

        precision = len(cited & expected) / len(cited)
        recall = len(cited & expected) / len(expected)
        f1 = (2.0 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
        return EvaluatorResult(
            evaluator_name=self.name,
            evaluator_version=self.version,
            metric_name=self.metric_name,
            score=round(f1, 4),
            passed=f1 >= 0.75,
            reason_codes=["CITATIONS_VERIFIED"] if f1 >= 0.99 else ["PARTIAL_CITATION_MATCH"],
            details={
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "cited": sorted(cited),
                "expected": sorted(expected),
            },
            latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
        )
