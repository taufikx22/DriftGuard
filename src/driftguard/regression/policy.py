"""Release policy Pydantic schema and YAML loader."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from driftguard.config import load_yaml
from driftguard.security import short_hash


class HardPolicyConfig(BaseModel):
    max_safety_violation_rate: float = 0.0
    min_schema_validity: float = 0.99
    max_error_rate: float = 0.02
    max_timeout_rate: float = 0.01
    block_on_missing_metric: bool = True
    required_metrics: list[str] = Field(
        default_factory=lambda: [
            "quality",
            "groundedness",
            "safety_compliance",
            "schema_validity",
            "tool_accuracy",
            "citation_accuracy",
        ]
    )


class MetricThresholdConfig(BaseModel):
    min_delta: float = -0.02
    warn_delta: float = 0.0
    direction: Literal["higher_is_better", "lower_is_better"] = "higher_is_better"
    metric_kind: Literal["continuous", "binary"] = "continuous"


class StatisticsPolicyConfig(BaseModel):
    alpha: float = 0.05
    confidence_level: float = 0.95
    bootstrap_samples: int = 1000
    permutation_samples: int = 1000
    random_seed: int = 42
    require_statistical_significance_for_block: bool = False
    warn_on_noisy_regression: bool = True
    min_sample_size_for_significance: int = 8


class CriticalSliceRule(BaseModel):
    slice: str | None = None
    metric: str = "quality"
    min_delta: float = -0.02
    warn_delta: float = -0.005
    min_cases: int = 5
    metric_kind: Literal["continuous", "binary"] | None = None


class OperationalPolicyConfig(BaseModel):
    max_p95_latency_ratio: float = 1.20
    warn_p95_latency_ratio: float = 1.12
    max_cost_per_success_ratio: float = 1.15
    warn_cost_per_success_ratio: float = 1.08
    max_absolute_p95_ms: float = 5000.0
    max_run_cost_usd: float = 10.0


class SliceMaskingPolicyConfig(BaseModel):
    enabled: bool = True
    severe_drop_threshold: float = -0.08
    min_cases: int = 5


class ReleasePolicy(BaseModel):
    name: str = "default_release_policy"
    version: str = "1.0.0"
    description: str = ""
    hard_policies: HardPolicyConfig = Field(default_factory=HardPolicyConfig)
    quality_thresholds: dict[str, MetricThresholdConfig] = Field(default_factory=dict)
    statistics: StatisticsPolicyConfig = Field(default_factory=StatisticsPolicyConfig)
    critical_slices: dict[str, CriticalSliceRule] = Field(default_factory=dict)
    operational: OperationalPolicyConfig = Field(default_factory=OperationalPolicyConfig)
    slice_masking: SliceMaskingPolicyConfig = Field(default_factory=SliceMaskingPolicyConfig)

    @property
    def policy_hash(self) -> str:
        return short_hash(self.model_dump(mode="json"))


def load_policy(path: str | Path = "configs/policies/release_policy.yaml") -> ReleasePolicy:
    raw = load_yaml(path)
    return ReleasePolicy.model_validate(raw)
