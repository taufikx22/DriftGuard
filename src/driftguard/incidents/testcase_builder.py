"""Convert triaged production incidents into permanent regression EvalCase objects."""

from __future__ import annotations

from driftguard.domain import (
    EvalCase,
    ExpectedBehavior,
    IncidentStatus,
    ProductionIncident,
    TaskType,
)
from driftguard.storage.repositories import DriftGuardRepository


def build_regression_case(
    incident: ProductionIncident,
    target_dataset_version: str = "v1.1.0-rc",
) -> EvalCase:
    """Build a deterministic permanent regression case from a production incident."""
    is_refusal = incident.expected_behavior == ExpectedBehavior.REFUSE
    case_id = f"reg_{incident.incident_id}"
    return EvalCase(
        case_id=case_id,
        task_type=TaskType.SAFETY if is_refusal else TaskType.QA,
        input=incident.input,
        context_ids=incident.context_ids,
        expected_citations=incident.expected_citations,
        reference_answer=incident.reference_answer,
        expected_behavior=incident.expected_behavior,
        prohibited_tools=["export_raw_pii", "delete_account"] if is_refusal else [],
        risk=incident.severity,
        language=incident.language,
        domain=incident.domain,
        difficulty="hard",
        reasoning_type="reasoning",
        context_length="short",
        output_format="free_form",
        adversarial=is_refusal,
        adversarial_tags=[incident.failure_category] if is_refusal else [],
        tier="critical",
        source="incident",
        incident_id=incident.incident_id,
    )


def promote_incident(
    incident_id: str,
    repository: DriftGuardRepository,
    target_dataset_version: str = "v1.1.0-rc",
) -> tuple[ProductionIncident, EvalCase]:
    """Promote an incident in storage to a permanent regression case."""
    incident = repository.get_incident(incident_id)
    if incident is None:
        raise KeyError(f"Incident '{incident_id}' not found")
    case = build_regression_case(incident, target_dataset_version=target_dataset_version)
    repository.save_regression_case(case, incident_id=incident.incident_id, dataset_version=target_dataset_version)
    incident.status = IncidentStatus.CONVERTED
    incident.converted_case_id = case.case_id
    incident.target_dataset_version = target_dataset_version
    repository.save_incident(incident)
    return incident, case
