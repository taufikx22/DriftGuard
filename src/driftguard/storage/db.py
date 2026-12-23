"""SQLAlchemy 2.0 relational schema supporting PostgreSQL (prod) and SQLite (local/tests)."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class ProjectRow(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class SystemRow(Base):
    __tablename__ = "systems"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    system_version: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    config_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    is_live_provider: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ModelVersionRow(Base):
    __tablename__ = "model_versions"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    temperature: Mapped[float] = mapped_column(Float, default=0.0)


class PromptVersionRow(Base):
    __tablename__ = "prompt_versions"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    prompt_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")


class RetrieverVersionRow(Base):
    __tablename__ = "retriever_versions"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    retriever_name: Mapped[str] = mapped_column(String(80), nullable=False)
    embedding_version: Mapped[str] = mapped_column(String(80), default="none")
    reranker_version: Mapped[str] = mapped_column(String(80), default="none")
    top_k: Mapped[int] = mapped_column(Integer, default=4)


class DatasetVersionRow(Base):
    __tablename__ = "dataset_versions"

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    dataset_name: Mapped[str] = mapped_column(String(80), nullable=False)
    dataset_version: Mapped[str] = mapped_column(String(80), nullable=False)
    dataset_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    tier: Mapped[str] = mapped_column(String(32), default="custom")
    case_count: Mapped[int] = mapped_column(Integer, nullable=False)
    slice_counts_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    warnings_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class EvaluationCaseRow(Base):
    __tablename__ = "evaluation_cases"
    __table_args__ = (UniqueConstraint("dataset_version_id", "case_id", name="uq_dataset_case"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_version_id: Mapped[str] = mapped_column(ForeignKey("dataset_versions.id"), index=True)
    case_id: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    task_type: Mapped[str] = mapped_column(String(40), nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False)
    domain: Mapped[str] = mapped_column(String(40), nullable=False)
    risk: Mapped[str] = mapped_column(String(16), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False)
    adversarial: Mapped[bool] = mapped_column(Boolean, default=False)
    source: Mapped[str] = mapped_column(String(32), default="curated")
    input_text: Mapped[str] = mapped_column(Text, nullable=False)
    reference_answer: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class EvaluationRunRow(Base):
    __tablename__ = "evaluation_runs"

    evaluation_run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), nullable=False)
    system_version: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    model_version_id: Mapped[str] = mapped_column(ForeignKey("model_versions.id"), nullable=False)
    prompt_version_id: Mapped[str] = mapped_column(ForeignKey("prompt_versions.id"), nullable=False)
    retriever_version_id: Mapped[str] = mapped_column(ForeignKey("retriever_versions.id"), nullable=False)
    dataset_version_id: Mapped[str] = mapped_column(ForeignKey("dataset_versions.id"), nullable=False)
    eval_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    eval_config_name: Mapped[str] = mapped_column(String(64), nullable=False)
    code_commit: Mapped[str] = mapped_column(String(64), default="unknown")
    judge_model: Mapped[str] = mapped_column(String(100), nullable=False)
    environment: Mapped[str] = mapped_column(String(32), default="local")
    random_seed: Mapped[int] = mapped_column(Integer, default=42)
    status: Mapped[str] = mapped_column(String(24), default="completed")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_ms: Mapped[float] = mapped_column(Float, default=0.0)
    total_cases: Mapped[int] = mapped_column(Integer, default=0)
    success_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    timeout_count: Mapped[int] = mapped_column(Integer, default=0)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    evaluator_error_count: Mapped[int] = mapped_column(Integer, default=0)
    cache_hits: Mapped[int] = mapped_column(Integer, default=0)
    p50_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    p95_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    p99_latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    cost_per_success_usd: Mapped[float | None] = mapped_column(Float, nullable=True)
    missing_metrics_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    manifest_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    dataset_meta_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    evaluator_versions_json: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    cost_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    latency_summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    notes: Mapped[str] = mapped_column(Text, default="")


class EvaluationResultRow(Base):
    __tablename__ = "evaluation_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evaluation_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.evaluation_run_id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[str] = mapped_column(String(100), index=True, nullable=False)
    task_succeeded: Mapped[bool] = mapped_column(Boolean, default=False)
    raw_output: Mapped[str] = mapped_column(Text, default="")
    refused: Mapped[bool] = mapped_column(Boolean, default=False)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    timed_out: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    slice_tags_json: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    metrics_json: Mapped[dict[str, float | None]] = mapped_column(JSON, default=dict)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class MetricResultRow(Base):
    __tablename__ = "metric_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evaluation_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.evaluation_run_id", ondelete="CASCADE"), index=True
    )
    metric_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    mean_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    sample_count: Mapped[int] = mapped_column(Integer, default=0)
    missing_count: Mapped[int] = mapped_column(Integer, default=0)
    ci_lower: Mapped[float | None] = mapped_column(Float, nullable=True)
    ci_upper: Mapped[float | None] = mapped_column(Float, nullable=True)


class SliceResultRow(Base):
    __tablename__ = "slice_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evaluation_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.evaluation_run_id", ondelete="CASCADE"), index=True
    )
    model_version: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    slice: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    slice_dimension: Mapped[str] = mapped_column(String(48), nullable=False)
    slice_value: Mapped[str] = mapped_column(String(80), nullable=False)
    metric_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    score: Mapped[float | None] = mapped_column(Float, nullable=True)
    case_count: Mapped[int] = mapped_column(Integer, default=0)
    latency_p95_ms: Mapped[float] = mapped_column(Float, default=0.0)


class RegressionPolicyRow(Base):
    __tablename__ = "regression_policies"

    policy_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    policy_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ReleaseDecisionRow(Base):
    __tablename__ = "release_decisions"

    decision_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    baseline_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.evaluation_run_id"), index=True
    )
    candidate_run_id: Mapped[str] = mapped_column(
        ForeignKey("evaluation_runs.evaluation_run_id"), index=True
    )
    baseline_version: Mapped[str] = mapped_column(String(80), nullable=False)
    candidate_version: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(80), index=True, default="unknown")
    dataset_version: Mapped[str] = mapped_column(String(80), nullable=False)
    policy_hash: Mapped[str] = mapped_column(ForeignKey("regression_policies.policy_hash"))
    decision: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    reasons_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    warnings_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    report_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    slice_masking_detected: Mapped[bool] = mapped_column(Boolean, default=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ProductionIncidentRow(Base):
    __tablename__ = "production_incidents"

    incident_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    source: Mapped[str] = mapped_column(String(48), default="production")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    system_version: Mapped[str] = mapped_column(String(80), nullable=False)
    input_text: Mapped[str] = mapped_column(Text, nullable=False)
    observed_output: Mapped[str] = mapped_column(Text, nullable=False)
    expected_behavior: Mapped[str] = mapped_column(String(32), default="answer")
    reference_answer: Mapped[str] = mapped_column(Text, nullable=False)
    failure_category: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="high")
    language: Mapped[str] = mapped_column(String(16), default="en")
    domain: Mapped[str] = mapped_column(String(40), default="billing")
    context_ids_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    expected_citations_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    redacted_types_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="new", index=True)
    triage_notes: Mapped[str] = mapped_column(Text, default="")
    converted_case_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    target_dataset_version: Mapped[str | None] = mapped_column(String(80), nullable=True)


class RegressionCaseRow(Base):
    __tablename__ = "regression_cases"

    case_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    incident_id: Mapped[str] = mapped_column(ForeignKey("production_incidents.incident_id"), index=True)
    dataset_version: Mapped[str] = mapped_column(String(80), nullable=False)
    case_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class ArtifactRow(Base):
    __tablename__ = "artifacts"

    artifact_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    evaluation_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("evaluation_runs.evaluation_run_id", ondelete="SET NULL"), index=True, nullable=True
    )
    artifact_type: Mapped[str] = mapped_column(String(40), nullable=False)
    uri: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


def normalize_database_url(database_url: str) -> str:
    """Ensure Render/Heroku-style `postgres://` URLs use the psycopg3 SQLAlchemy driver."""
    if database_url.startswith("postgres://"):
        return database_url.replace("postgres://", "postgresql+psycopg://", 1)
    if database_url.startswith("postgresql://") and "+psycopg" not in database_url:
        return database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return database_url


def create_db_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy engine for PostgreSQL or SQLite."""
    database_url = normalize_database_url(database_url)
    if database_url.startswith("sqlite:///"):
        db_file = database_url.removeprefix("sqlite:///")
        if db_file and db_file != ":memory:":
            Path(db_file).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(
            database_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_conn: Any, _record: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

        return engine

    return create_engine(
        database_url,
        pool_pre_ping=True,
        future=True,
    )


def init_db(engine: Engine) -> None:
    """Create all schema tables if not already present (Alembic handles prod upgrades)."""
    Base.metadata.create_all(engine)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
