"""Cost engineering metrics rollups."""

from __future__ import annotations

from driftguard.domain import CaseEvaluationRecord, CostSummary


def summarize_cost(cases: list[CaseEvaluationRecord]) -> CostSummary:
    if not cases:
        return CostSummary()
    model_cost = sum(c.execution.cost_usd for c in cases)
    eval_cost = 0.0
    by_evaluator: dict[str, float] = {}
    in_tok = 0
    out_tok = 0
    success_count = 0

    for case in cases:
        in_tok += case.execution.input_tokens
        out_tok += case.execution.output_tokens
        if case.task_succeeded:
            success_count += 1
        for res in case.evaluator_results:
            if res.cost_usd > 0:
                eval_cost += res.cost_usd
                by_evaluator[res.evaluator_name] = (
                    by_evaluator.get(res.evaluator_name, 0.0) + res.cost_usd
                )

    total_cost = model_cost + eval_cost
    cost_per_case = total_cost / len(cases)
    cost_per_success = (total_cost / success_count) if success_count > 0 else None

    return CostSummary(
        total_cost_usd=round(total_cost, 6),
        model_cost_usd=round(model_cost, 6),
        evaluator_cost_usd=round(eval_cost, 6),
        cost_per_case_usd=round(cost_per_case, 6),
        cost_per_success_usd=round(cost_per_success, 6) if cost_per_success is not None else None,
        cost_by_evaluator={k: round(v, 6) for k, v in sorted(by_evaluator.items())},
        total_input_tokens=in_tok,
        total_output_tokens=out_tok,
    )
