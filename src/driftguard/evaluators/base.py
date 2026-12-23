"""Plugin-style evaluator base contract, immutable cache, and registry."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path
from typing import Any

from driftguard.domain import CorpusDocument, EvalCase, EvaluatorResult, ModelExecutionOutput
from driftguard.security import canonical_hash


class EvaluatorContext:
    """Shared read-only context passed to evaluators during a run."""

    def __init__(
        self,
        corpus_map: dict[str, CorpusDocument],
        judge_model: str = "deterministic-rubric-v1",
        live_provider: str = "none",
        openai_api_key: str = "",
        openai_base_url: str = "https://api.openai.com/v1",
        groq_api_key: str = "",
        groq_base_url: str = "https://api.groq.com/openai/v1",
        nvidia_api_key: str = "",
        nvidia_base_url: str = "https://integrate.api.nvidia.com/v1",
        anthropic_api_key: str = "",
        anthropic_base_url: str = "https://api.anthropic.com",
    ) -> None:
        self.corpus_map = corpus_map
        self.judge_model = judge_model
        self.live_provider = live_provider
        self.openai_api_key = openai_api_key
        self.openai_base_url = openai_base_url
        self.groq_api_key = groq_api_key
        self.groq_base_url = groq_base_url
        self.nvidia_api_key = nvidia_api_key
        self.nvidia_base_url = nvidia_base_url
        self.anthropic_api_key = anthropic_api_key
        self.anthropic_base_url = anthropic_base_url


class EvaluatorCache:
    """Content-addressed JSONL/in-memory cache for expensive evaluator results."""

    def __init__(self, cache_path: Path | None = None) -> None:
        self._cache_path = cache_path
        self._store: dict[str, dict[str, Any]] = {}
        if cache_path and cache_path.exists():
            try:
                for line in cache_path.read_text(encoding="utf-8").splitlines():
                    if not line.strip():
                        continue
                    row = json.loads(line)
                    if "key" in row and "value" in row:
                        self._store[str(row["key"])] = row["value"]
            except Exception:
                # Corrupt cache should never block evaluation; degrade safely to empty cache.
                self._store = {}

    @staticmethod
    def make_key(evaluator_name: str, evaluator_version: str, case_id: str, output_text: str, extra: str = "") -> str:
        return canonical_hash(
            {
                "evaluator": evaluator_name,
                "version": evaluator_version,
                "case_id": case_id,
                "output": output_text,
                "extra": extra,
            }
        )

    def get(self, key: str) -> dict[str, Any] | None:
        return self._store.get(key)

    def set(self, key: str, value: dict[str, Any]) -> None:
        self._store[key] = value
        if self._cache_path:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            with self._cache_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"key": key, "value": value}, ensure_ascii=False) + "\n")


class BaseEvaluator(ABC):
    """Base interface for all deterministic and model-based evaluators."""

    name: str = "base"
    version: str = "1.0.0"
    metric_name: str = "base"
    is_llm_judge: bool = False

    @abstractmethod
    def evaluate(
        self,
        case: EvalCase,
        output: ModelExecutionOutput,
        context: EvaluatorContext,
    ) -> EvaluatorResult:
        """Score a single model execution output against an evaluation case."""


EvaluatorFactory = Callable[[], BaseEvaluator]
_REGISTRY: dict[str, EvaluatorFactory] = {}


def register_evaluator(name: str) -> Callable[[type[BaseEvaluator]], type[BaseEvaluator]]:
    """Decorator registering an evaluator plugin by logical name."""

    def decorator(cls: type[BaseEvaluator]) -> type[BaseEvaluator]:
        _REGISTRY[name] = cls
        return cls

    return decorator


def get_evaluator(name: str) -> BaseEvaluator:
    if name not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY))
        raise KeyError(f"Unknown evaluator '{name}'. Registered: {available}")
    return _REGISTRY[name]()


def list_registered_evaluators() -> list[str]:
    return sorted(_REGISTRY)
