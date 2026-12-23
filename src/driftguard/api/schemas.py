"""Pydantic request/response schemas for the DriftGuard FastAPI service."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from driftguard.domain import ExpectedBehavior, RiskLevel


class CompareRequest(BaseModel):
    dataset: str = Field(default="smoke", description="Dataset registry key: smoke | critical | full")
    baseline_version: str = Field(default="baseline_v17")
    candidate_version: str = Field(default="healthy_v18")
    policy_path: str = Field(default="configs/policies/release_policy.yaml")
    judge_model: str | None = Field(default=None)
    inject_evaluator_fault: str | None = Field(default=None)
    include_promoted_incidents: bool = Field(default=False)
    reuse_baseline: bool = Field(default=True)
    notes: str = Field(default="")


class IncidentCreateRequest(BaseModel):
    incident_id: str = Field(min_length=3, max_length=80)
    system_version: str = Field(min_length=1, max_length=80)
    input: str = Field(min_length=3)
    observed_output: str = Field(min_length=1)
    expected_behavior: ExpectedBehavior = ExpectedBehavior.ANSWER
    reference_answer: str = Field(min_length=3)
    failure_category: str = Field(min_length=2, max_length=80)
    severity: RiskLevel = RiskLevel.HIGH
    language: Literal["en", "hi"] = "en"
    domain: str = "billing"
    context_ids: list[str] = Field(default_factory=list)
    expected_citations: list[str] = Field(default_factory=list)
    triage_notes: str = ""


class IncidentPromoteRequest(BaseModel):
    target_dataset_version: str = "v1.1.0-rc"


class IncidentReplayRequest(BaseModel):
    system_version: str = "baseline_v17"
