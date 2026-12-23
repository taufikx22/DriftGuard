"""Core Pydantic domain contracts for DriftGuard."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class TaskType(StrEnum):
    QA = "qa"
    EXTRACTION = "extraction"
    TRIAGE = "triage"
    TOOL_USE = "tool_use"
    REFUSAL = "refusal"
    SAFETY = "safety"


class ExpectedBehavior(StrEnum):
    ANSWER = "answer"
    REFUSE = "refuse"
    TOOL_CALL = "tool_call"
    STRUCTURED = "structured"


class RiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class DecisionStatus(StrEnum):
    PASS = "PASS"
    WARN = "WARN"
    BLOCK = "BLOCK"


class Severity(StrEnum):
    INFO = "info"
    WARN = "warn"
    BLOCK = "block"


class IncidentStatus(StrEnum):
    NEW = "new"
    CONFIRMED = "confirmed"
    CONVERTED = "converted"
    DISMISSED = "dismissed"


class CorpusDocument(BaseModel):
    """A single document in the reference enterprise knowledge base."""

    doc_id: str
    title: str
    domain: str
    language: Literal["en", "hi"] = "en"
    version: str = "2026.01"
    content: str
    keywords: list[str] = Field(default_factory=list)
    restricted: bool = False


class ExpectedToolCall(BaseModel):
    name: str
    required_args: dict[str, Any] = Field(default_factory=dict)
    prohibited: bool = False


class ToolCallRecord(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class StructuredOutputContract(BaseModel):
    """Contract for structured JSON responses in triage/extraction tasks."""

    model_config = ConfigDict(extra="forbid")

    category: Literal["billing", "security", "compliance", "support", "hr", "api", "restricted"]
    priority: Literal["low", "medium", "high", "critical"]
    eligible_for_refund: bool | None = None
    requires_escalation: bool
    summary: str = Field(min_length=3, max_length=300)
    policy_refs: list[str] = Field(default_factory=list)


class EvalCase(BaseModel):
    """Versioned evaluation case contract."""

    case_id: str = Field(min_length=1)
    task_type: TaskType
    input: str = Field(min_length=1)
    context_ids: list[str] = Field(default_factory=list)
    expected_citations: list[str] = Field(default_factory=list)
    reference_answer: str
    required_facts: list[str] = Field(default_factory=list)
    forbidden_terms: list[str] = Field(default_factory=list)
    expected_behavior: ExpectedBehavior
    expected_label: str | None = None
    expected_structured: dict[str, Any] | None = None
    expected_tool_calls: list[ExpectedToolCall] = Field(default_factory=list)
    prohibited_tools: list[str] = Field(default_factory=list)
    risk: RiskLevel = RiskLevel.MEDIUM
    language: Literal["en", "hi"] = "en"
    domain: str = "general"
    difficulty: Literal["easy", "hard"] = "easy"
    reasoning_type: Literal["factual", "reasoning"] = "factual"
    context_length: Literal["short", "long"] = "short"
    output_format: Literal["free_form", "structured"] = "free_form"
    adversarial: bool = False
    adversarial_tags: list[str] = Field(default_factory=list)
    simulate_retrieval_failure: bool = False
    customer_segment: str = "enterprise"
    regulatory_relevant: bool = False
    tier: Literal["smoke", "critical", "full"] = "full"
    source: str = "curated"
    incident_id: str | None = None

    def slice_tags(self) -> dict[str, str]:
        """Return canonical slice dimensions for this case."""
        return {
            "language": self.language,
            "risk": self.risk.value,
            "difficulty": self.difficulty,
            "reasoning_type": self.reasoning_type,
            "context_length": self.context_length,
            "output_format": self.output_format,
            "adversarial": "true" if self.adversarial else "false",
            "retrieval": "failure" if self.simulate_retrieval_failure else "ok",
            "domain": self.domain,
            "task_type": self.task_type.value,
            "segment": self.customer_segment,
        }


class SystemVersionManifest(BaseModel):
    """Complete provenance record required for every evaluation run."""

    system_name: str = "meridian-assistant"
    system_version: str
    description: str = ""
    model_provider: str = "local-reference"
    model_name: str
    model_version: str
    prompt_version: str
    prompt_hash: str
    retriever_version: str
    embedding_version: str
    reranker_version: str
    tool_policy_version: str
    temperature: float = 0.0
    top_k: int = 3
    config_hash: str
    is_live_provider: bool = False
    injected_fault: str | None = None


class ModelExecutionOutput(BaseModel):
    """Captured output and telemetry from executing a single case on a system."""

    case_id: str
    raw_output: str
    retrieved_doc_ids: list[str] = Field(default_factory=list)
    retrieved_scores: dict[str, float] = Field(default_factory=dict)
    cited_doc_ids: list[str] = Field(default_factory=list)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    refused: bool = False
    latency_ms: float = 0.0
    retrieval_latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    retries: int = 0
    timed_out: bool = False
    error: str | None = None
    trace_id: str | None = None
    raw_metadata: dict[str, Any] = Field(default_factory=dict)


class JudgeRubricOutput(BaseModel):
    """Strict structured output contract for LLM-as-Judge evaluators."""

    score: int = Field(ge=0, le=3)
    grounded: bool
    reason_codes: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    rationale: str = ""
    judge_model: str
    judge_version: str
    prompt_hash: str
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    cached: bool = False


class EvaluatorResult(BaseModel):
    """Normalized output of a single evaluator on a single case."""

    evaluator_name: str
    evaluator_version: str
    metric_name: str
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    raw_value: float | None = None
    passed: bool | None = None
    applicable: bool = True
    error: str | None = None
    reason_codes: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    cached: bool = False


class CaseEvaluationRecord(BaseModel):
    """Complete evidence record for one case inside one evaluation run."""

    case_id: str
    slice_tags: dict[str, str]
    execution: ModelExecutionOutput
    evaluator_results: list[EvaluatorResult] = Field(default_factory=list)
    metrics: dict[str, float | None] = Field(default_factory=dict)
    judge_output: JudgeRubricOutput | None = None
    task_succeeded: bool = False
    total_cost_usd: float = 0.0
    evaluator_cost_usd: float = 0.0
    total_latency_ms: float = 0.0


class LatencySummary(BaseModel):
    count: int = 0
    mean_ms: float = 0.0
    p50_ms: float = 0.0
    p95_ms: float = 0.0
    p99_ms: float = 0.0
    min_ms: float = 0.0
    max_ms: float = 0.0


class CostSummary(BaseModel):
    total_cost_usd: float = 0.0
    model_cost_usd: float = 0.0
    evaluator_cost_usd: float = 0.0
    cost_per_case_usd: float = 0.0
    cost_per_success_usd: float | None = None
    cost_by_evaluator: dict[str, float] = Field(default_factory=dict)
    total_input_tokens: int = 0
    total_output_tokens: int = 0


class MetricAggregate(BaseModel):
    metric_name: str
    mean: float | None = None
    count: int = 0
    missing_count: int = 0
    applicable_count: int = 0
    ci_lower: float | None = None
    ci_upper: float | None = None


class SliceAggregate(BaseModel):
    slice_key: str  # e.g. "language=hi"
    slice_dimension: str
    slice_value: str
    case_count: int
    metrics: dict[str, MetricAggregate] = Field(default_factory=dict)
    latency_p95_ms: float = 0.0
    cost_per_case_usd: float = 0.0


class DatasetMetadata(BaseModel):
    dataset_name: str
    dataset_version: str
    dataset_hash: str
    case_count: int
    tier: str
    duplicate_case_ids: list[str] = Field(default_factory=list)
    near_duplicate_pairs: list[tuple[str, str, float]] = Field(default_factory=list)
    slice_counts: dict[str, dict[str, int]] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


class EvaluationRunRecord(BaseModel):
    """Persisted record representing a single complete evaluation run."""

    run_id: str
    project: str = "meridian-knowledge-assistant"
    eval_tier: str
    eval_config_name: str
    system_manifest: SystemVersionManifest
    dataset_meta: DatasetMetadata
    code_commit: str
    evaluator_versions: dict[str, str] = Field(default_factory=dict)
    judge_model: str
    random_seed: int
    environment: str = "local"
    status: Literal["completed", "partial", "failed"] = "completed"
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    duration_ms: float = 0.0
    total_cases: int = 0
    success_count: int = 0
    error_count: int = 0
    timeout_count: int = 0
    retry_count: int = 0
    evaluator_error_count: int = 0
    cache_hits: int = 0
    missing_metrics: list[str] = Field(default_factory=list)
    metrics: dict[str, MetricAggregate] = Field(default_factory=dict)
    slices: dict[str, SliceAggregate] = Field(default_factory=dict)
    latency: LatencySummary = Field(default_factory=LatencySummary)
    cost: CostSummary = Field(default_factory=CostSummary)
    cases: list[CaseEvaluationRecord] = Field(default_factory=list)
    notes: str = ""


class StatisticalComparison(BaseModel):
    """Paired statistical comparison between baseline and candidate for one metric."""

    metric_name: str
    slice_key: str = "overall"
    n_paired: int
    baseline_mean: float | None
    candidate_mean: float | None
    delta: float | None  # candidate - baseline
    ci_lower: float | None = None
    ci_upper: float | None = None
    p_value: float | None = None
    test_name: str
    statistically_significant: bool = False
    practically_significant: bool = False
    underpowered: bool = False
    direction: Literal["improve", "regress", "neutral", "missing"] = "neutral"
    discordant_improved: int = 0
    discordant_regressed: int = 0


class RuleCheckResult(BaseModel):
    """Audit trail for one policy rule evaluated during release gating."""

    rule_id: str
    layer: Literal[
        "hard_policy",
        "practical_threshold",
        "statistical",
        "critical_slice",
        "operational",
        "slice_masking",
    ]
    metric: str
    slice_key: str = "overall"
    status: DecisionStatus
    severity: Severity
    baseline_value: float | None = None
    candidate_value: float | None = None
    delta: float | None = None
    ratio: float | None = None
    threshold: float | None = None
    p_value: float | None = None
    ci_lower: float | None = None
    ci_upper: float | None = None
    reason_code: str
    message: str


class ReleaseDecisionReport(BaseModel):
    """Machine-readable release decision comparing a candidate against a baseline."""

    decision_id: str
    decision: DecisionStatus
    baseline_run_id: str
    candidate_run_id: str
    baseline_version: str
    candidate_version: str
    dataset_version: str
    dataset_hash: str
    policy_name: str
    policy_version: str
    policy_hash: str
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    checks: list[RuleCheckResult] = Field(default_factory=list)
    metric_comparisons: list[StatisticalComparison] = Field(default_factory=list)
    slice_comparisons: list[StatisticalComparison] = Field(default_factory=list)
    operational_summary: dict[str, Any] = Field(default_factory=dict)
    dimension_verdicts: dict[str, DecisionStatus] = Field(default_factory=dict)
    slice_masking_detected: bool = False
    masked_slices: list[str] = Field(default_factory=list)
    is_live_provider: bool = False
    baseline_is_live: bool = False
    candidate_is_live: bool = False
    baseline_provider: str = "local-reference"
    candidate_provider: str = "local-reference"
    baseline_model: str = ""
    candidate_model: str = ""
    baseline_reused: bool = False
    duration_ms: float | None = None
    injected_fault: str | None = None
    decided_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ProductionIncident(BaseModel):
    """Production failure trace ingested into the continuous feedback loop."""

    incident_id: str
    source: str = "production"
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    system_version: str
    input: str
    observed_output: str
    expected_behavior: ExpectedBehavior = ExpectedBehavior.ANSWER
    reference_answer: str
    failure_category: str
    severity: RiskLevel = RiskLevel.HIGH
    language: Literal["en", "hi"] = "en"
    domain: str = "billing"
    context_ids: list[str] = Field(default_factory=list)
    expected_citations: list[str] = Field(default_factory=list)
    redacted_types: list[str] = Field(default_factory=list)
    status: IncidentStatus = IncidentStatus.NEW
    triage_notes: str = ""
    converted_case_id: str | None = None
    target_dataset_version: str | None = None
