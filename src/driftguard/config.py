"""Application settings and YAML configuration loaders."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings sourced from environment variables and optional `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,
    )

    env: Literal["local", "ci", "production"] = Field(default="local", alias="DRIFTGUARD_ENV")
    log_level: str = Field(default="INFO", alias="DRIFTGUARD_LOG_LEVEL")
    database_url: str = Field(
        default="sqlite:///./.driftguard/driftguard.db",
        alias="DATABASE_URL",
    )
    artifact_root: Path = Field(
        default=Path("./.driftguard/artifacts"),
        alias="ARTIFACT_ROOT",
    )
    api_key: str = Field(default="", alias="DRIFTGUARD_API_KEY")
    demo_mode: bool = Field(default=True, alias="DRIFTGUARD_DEMO_MODE")
    cors_origins: str = Field(
        default="http://localhost:5173,http://localhost:8000",
        alias="DRIFTGUARD_CORS_ORIGINS",
    )
    live_provider: Literal["none", "openai_compatible", "anthropic", "groq", "nvidia"] = Field(
        default="none",
        alias="DRIFTGUARD_LIVE_PROVIDER",
    )
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    openai_base_url: str = Field(
        default="https://api.openai.com/v1",
        alias="OPENAI_BASE_URL",
    )
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_base_url: str = Field(
        default="https://api.groq.com/openai/v1",
        alias="GROQ_BASE_URL",
    )
    nvidia_api_key: str = Field(default="", alias="NVIDIA_API_KEY")
    nvidia_base_url: str = Field(
        default="https://integrate.api.nvidia.com/v1",
        alias="NVIDIA_BASE_URL",
    )
    anthropic_api_key: str = Field(default="", alias="ANTHROPIC_API_KEY")
    anthropic_base_url: str = Field(
        default="https://api.anthropic.com",
        alias="ANTHROPIC_BASE_URL",
    )
    judge_model: str = Field(
        default="deterministic-rubric-v1",
        alias="DRIFTGUARD_JUDGE_MODEL",
    )
    max_run_cost_usd: float = Field(default=5.0, alias="DRIFTGUARD_MAX_RUN_COST_USD")
    bootstrap_samples: int = Field(default=1000, alias="DRIFTGUARD_BOOTSTRAP_SAMPLES")
    random_seed: int = Field(default=42, alias="DRIFTGUARD_RANDOM_SEED")
    live_rerun_per_ip_per_hour: int = Field(default=6, ge=1, alias="DRIFTGUARD_LIVE_RERUN_PER_IP_PER_HOUR")
    live_rerun_daily_global_cap: int = Field(default=60, ge=1, alias="DRIFTGUARD_LIVE_RERUN_DAILY_GLOBAL_CAP")
    live_max_concurrent: int = Field(default=2, ge=1, le=16, alias="DRIFTGUARD_LIVE_MAX_CONCURRENT")
    live_concurrency: int = Field(default=8, ge=1, le=32, alias="DRIFTGUARD_LIVE_CONCURRENCY")
    otel_service_name: str = Field(default="driftguard", alias="OTEL_SERVICE_NAME")
    otel_exporter_otlp_endpoint: str = Field(default="", alias="OTEL_EXPORTER_OTLP_ENDPOINT")
    auto_seed: bool = Field(default=False, alias="DRIFTGUARD_AUTO_SEED")

    @property
    def configured_live_providers(self) -> list[str]:
        """Return safe list of live providers with non-empty server-side keys (no secrets)."""
        providers: list[str] = []
        if self.groq_api_key.strip():
            providers.append("groq")
        if self.nvidia_api_key.strip():
            providers.append("nvidia")
        if self.openai_api_key.strip():
            providers.append("openai_compatible")
        if self.anthropic_api_key.strip():
            providers.append("anthropic")
        return providers

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_postgres(self) -> bool:
        return self.database_url.startswith("postgresql")


class JudgeConfig(BaseModel):
    model: str = "deterministic-rubric-v1"
    routing: Literal["always", "selective", "never"] = "selective"
    cache_enabled: bool = True


class EvaluationConfig(BaseModel):
    name: str = "default"
    tier: Literal["smoke", "critical", "full"] = "smoke"
    dataset: str = "evals/datasets/smoke.jsonl"
    evaluators: list[str] = Field(
        default_factory=lambda: [
            "exact_match",
            "semantic_match",
            "structured_output",
            "tool_call",
            "retrieval",
            "citation",
            "groundedness",
            "safety",
            "llm_judge",
        ]
    )
    judge: JudgeConfig = Field(default_factory=JudgeConfig)
    concurrency: int = Field(default=4, ge=1, le=32)
    timeout_seconds: float = Field(default=15.0, gt=0.0)
    max_retries: int = Field(default=2, ge=0, le=5)
    cost_budget_usd: float = Field(default=5.0, gt=0.0)
    random_seed: int = 42
    bootstrap_samples: int = Field(default=1000, ge=100, le=20000)


def resolve_repo_root() -> Path:
    """Resolve the repository/app root for both editable and wheel (site-packages) installs."""
    candidates: list[Path] = []
    env_root = os.getenv("DRIFTGUARD_REPO_ROOT", "").strip()
    if env_root:
        candidates.append(Path(env_root))
    candidates.append(Path.cwd())
    candidates.append(Path("/app"))
    file_parents = Path(__file__).resolve().parents
    if len(file_parents) > 2:
        candidates.append(file_parents[2])
    for candidate in candidates:
        if (candidate / "configs").is_dir() or (candidate / "scripts").is_dir():
            return candidate.resolve()
    return Path.cwd().resolve()


def load_yaml(path: str | Path) -> dict[str, Any]:
    file_path = Path(path)
    if not file_path.exists() and not file_path.is_absolute():
        fallback = resolve_repo_root() / file_path
        if fallback.exists():
            file_path = fallback
    if not file_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {file_path}")
    raw = yaml.safe_load(file_path.read_text(encoding="utf-8"))
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError(f"Expected YAML mapping in {file_path}, got {type(raw).__name__}")
    return raw


def load_evaluation_config(path: str | Path) -> EvaluationConfig:
    return EvaluationConfig.model_validate(load_yaml(path))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


def reset_settings_cache() -> None:
    """Reset cached settings (useful in tests)."""
    get_settings.cache_clear()
