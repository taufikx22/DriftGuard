"""Deterministic retrieval quality evaluator (Recall@k and Hit Rate@k)."""

from __future__ import annotations

import time

from driftguard.domain import EvalCase, EvaluatorResult, ModelExecutionOutput
from driftguard.evaluators.base import BaseEvaluator, EvaluatorContext, register_evaluator


@register_evaluator("retrieval")
class RetrievalEvaluator(BaseEvaluator):
    name = "retrieval"
    version = "1.0.0"
    metric_name = "retrieval_recall"

    def evaluate(
        self,
        case: EvalCase,
        output: ModelExecutionOutput,
        context: EvaluatorContext,
    ) -> EvaluatorResult:
        start = time.perf_counter()
        if not case.context_ids or case.simulate_retrieval_failure:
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

        expected = set(case.context_ids)
        retrieved = set(output.retrieved_doc_ids)
        hits = expected & retrieved
        recall = len(hits) / len(expected)
        hit_rate = 1.0 if hits else 0.0
        # Reciprocal rank of first relevant hit
        rr = 0.0
        for rank, doc_id in enumerate(output.retrieved_doc_ids, start=1):
            if doc_id in expected:
                rr = 1.0 / rank
                break

        reasons = ["FULL_RECALL"] if recall == 1.0 else (["PARTIAL_RECALL"] if recall > 0 else ["RETRIEVAL_MISS"])
        return EvaluatorResult(
            evaluator_name=self.name,
            evaluator_version=self.version,
            metric_name=self.metric_name,
            score=round(recall, 4),
            passed=recall >= 1.0,
            reason_codes=reasons,
            details={"hit_rate": hit_rate, "mrr": round(rr, 4), "missing": sorted(expected - retrieved)},
            latency_ms=round((time.perf_counter() - start) * 1000.0, 3),
        )
