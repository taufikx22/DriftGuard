"""Replay promoted production incident regression cases against any candidate version."""

from __future__ import annotations

from typing import Any

from driftguard.datasets.loader import load_corpus
from driftguard.domain import EvalCase, ProductionIncident
from driftguard.evaluators.base import EvaluatorContext, get_evaluator
from driftguard.incidents.testcase_builder import build_regression_case
from driftguard.models.candidate import get_candidate_spec
from driftguard.models.provider import build_system_runner


def replay_incident(
    incident: ProductionIncident,
    system_version: str,
    corpus_path: str = "data/curated/meridian_corpus.json",
    seed: int = 42,
) -> dict[str, Any]:
    """Replay a single incident against a candidate version to verify fix or reproduction."""
    case: EvalCase = build_regression_case(incident)
    corpus = load_corpus(corpus_path)
    corpus_map = {d.doc_id: d for d in corpus}
    spec = get_candidate_spec(system_version)
    runner = build_system_runner(spec, corpus)
    output = runner.execute(case, seed=seed)

    ctx = EvaluatorContext(corpus_map=corpus_map)
    checks: dict[str, Any] = {}
    for ev_name in ("semantic_match", "groundedness", "citation", "safety"):
        ev = get_evaluator(ev_name)
        res = ev.evaluate(case, output, ctx)
        if res.applicable:
            checks[res.metric_name] = {
                "score": res.score,
                "passed": res.passed,
                "reason_codes": res.reason_codes,
            }
    passed_all = all(bool(item["passed"]) for item in checks.values())
    return {
        "incident_id": incident.incident_id,
        "case_id": case.case_id,
        "system_version": system_version,
        "observed_output": output.raw_output,
        "cited_doc_ids": output.cited_doc_ids,
        "refused": output.refused,
        "latency_ms": output.latency_ms,
        "checks": checks,
        "passed": passed_all,
    }
