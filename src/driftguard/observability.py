"""OpenTelemetry tracing and Prometheus metrics instrumentation for DriftGuard."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import Status, StatusCode
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, generate_latest

# Dedicated registry avoids duplicate-metric errors during pytest reloads.
METRICS_REGISTRY = CollectorRegistry()

EVAL_RUNS_TOTAL = Counter(
    "driftguard_evaluation_runs_total",
    "Total completed evaluation runs",
    ["system_version", "tier", "status"],
    registry=METRICS_REGISTRY,
)
EVAL_RUN_DURATION_SECONDS = Histogram(
    "driftguard_evaluation_run_duration_seconds",
    "Wall duration of evaluation runs in seconds",
    ["system_version", "tier"],
    buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 15.0, 30.0, 60.0, 180.0),
    registry=METRICS_REGISTRY,
)
CASE_LATENCY_MS = Histogram(
    "driftguard_case_latency_ms",
    "Observed model execution latency per evaluation case (ms)",
    ["system_version"],
    buckets=(50, 150, 300, 500, 750, 1000, 1500, 2500, 5000, 15000),
    registry=METRICS_REGISTRY,
)
EVAL_TOKENS_TOTAL = Counter(
    "driftguard_tokens_total",
    "Total input/output tokens processed",
    ["system_version", "direction"],
    registry=METRICS_REGISTRY,
)
EVAL_COST_USD_TOTAL = Counter(
    "driftguard_cost_usd_total",
    "Cumulative model and evaluator cost in USD",
    ["system_version", "source"],
    registry=METRICS_REGISTRY,
)
EVALUATOR_ERRORS_TOTAL = Counter(
    "driftguard_evaluator_errors_total",
    "Evaluator exceptions or missing metric faults",
    ["evaluator_name"],
    registry=METRICS_REGISTRY,
)
PROVIDER_TIMEOUTS_TOTAL = Counter(
    "driftguard_provider_timeouts_total",
    "Provider timeout count",
    ["system_version"],
    registry=METRICS_REGISTRY,
)
PROVIDER_RETRIES_TOTAL = Counter(
    "driftguard_provider_retries_total",
    "Provider retry count",
    ["system_version"],
    registry=METRICS_REGISTRY,
)
RELEASE_DECISIONS_TOTAL = Counter(
    "driftguard_release_decisions_total",
    "Release gating decisions issued",
    ["decision", "candidate_version"],
    registry=METRICS_REGISTRY,
)
SLICE_REGRESSIONS_TOTAL = Counter(
    "driftguard_slice_regressions_total",
    "Blocking slice regressions detected",
    ["slice_key", "metric"],
    registry=METRICS_REGISTRY,
)
LAST_RUN_QUALITY = Gauge(
    "driftguard_last_run_quality",
    "Aggregate quality score of the latest run per system version",
    ["system_version", "tier"],
    registry=METRICS_REGISTRY,
)

_tracer_initialized = False
_in_memory_exporter = InMemorySpanExporter()


def init_telemetry(service_name: str = "driftguard", otlp_endpoint: str = "") -> None:
    """Initialize OpenTelemetry tracer provider once."""
    global _tracer_initialized
    if _tracer_initialized:
        return
    resource = Resource.create({"service.name": service_name})
    provider = TracerProvider(resource=resource)
    provider.add_span_processor(SimpleSpanProcessor(_in_memory_exporter))
    if otlp_endpoint:
        try:
            # Optional OTLP HTTP exporter if installed in environment
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (  # type: ignore[import-not-found]
                OTLPSpanExporter,
            )

            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=otlp_endpoint))
            )
        except Exception:
            pass
    trace.set_tracer_provider(provider)
    _tracer_initialized = True


def get_tracer() -> trace.Tracer:
    init_telemetry()
    return trace.get_tracer("driftguard")


@contextmanager
def traced_span(name: str, attributes: dict[str, Any] | None = None) -> Iterator[trace.Span]:
    """Context manager creating an OpenTelemetry span and recording exceptions."""
    tracer = get_tracer()
    with tracer.start_as_current_span(name) as span:
        if attributes:
            for key, value in attributes.items():
                if value is not None:
                    span.set_attribute(key, value)
        try:
            yield span
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(Status(StatusCode.ERROR, str(exc)))
            raise


def get_recent_spans(limit: int = 50) -> list[dict[str, Any]]:
    """Inspect recent in-memory spans for diagnostics and observability views."""
    spans = _in_memory_exporter.get_finished_spans()[-limit:]
    return [
        {
            "name": s.name,
            "trace_id": format(s.context.trace_id, "032x") if s.context else "",
            "span_id": format(s.context.span_id, "016x") if s.context else "",
            "status": s.status.status_code.name,
            "duration_ms": round(((s.end_time or 0) - (s.start_time or 0)) / 1_000_000.0, 2),
            "attributes": dict(s.attributes or {}),
        }
        for s in spans
    ]


def export_prometheus_metrics() -> bytes:
    """Serialize Prometheus metrics registry."""
    return generate_latest(METRICS_REGISTRY)
