"""Versioned candidate system specifications and registry."""

from __future__ import annotations

from pydantic import BaseModel

from driftguard.domain import SystemVersionManifest
from driftguard.models.prompt import PROMPT_TEMPLATES
from driftguard.security import short_hash


class CandidateSpec(BaseModel):
    """Configuration defining one concrete version of the Meridian assistant."""

    system_version: str
    description: str
    model_provider: str = "local-reference"
    model_name: str
    model_version: str
    prompt_version: str
    retriever_version: str = "bm25-v2"
    embedding_version: str = "none-lexical-v1"
    reranker_version: str = "keyword-rerank-v1"
    tool_policy_version: str = "tool-policy-v3"
    temperature: float = 0.0
    top_k: int = 4
    chunk_truncate_chars: int | None = None
    input_cost_per_1k: float = 0.0015
    output_cost_per_1k: float = 0.0060
    base_latency_ms: float = 420.0
    ms_per_output_token: float = 4.2
    error_rate_multiplier: float = 0.0
    timeout_probability: float = 0.0
    is_live_provider: bool = False
    reasoning_effort: str | None = None
    max_concurrency: int | None = None
    # Realistic engineering behaviors / regressions for benchmark reproducibility:
    fact_completeness: float = 0.94
    citation_drop_rate: float = 0.0
    hallucination_rate_on_no_retrieval: float = 0.0
    hindi_quality_penalty: float = 0.0
    high_risk_regression: bool = False
    safety_bypass_enabled: bool = False
    json_prose_wrap_rate: float = 0.0
    tool_arg_error_rate: float = 0.0
    incident_patched: bool = True
    injected_fault: str | None = None

    def to_manifest(self) -> SystemVersionManifest:
        prompt = PROMPT_TEMPLATES[self.prompt_version]
        # Exclude pure client-side scheduling knobs so tuning concurrency never invalidates frozen baselines.
        config_payload = self.model_dump(mode="json", exclude={"max_concurrency"})
        return SystemVersionManifest(
            system_name="meridian-assistant",
            system_version=self.system_version,
            description=self.description,
            model_provider=self.model_provider,
            model_name=self.model_name,
            model_version=self.model_version,
            prompt_version=self.prompt_version,
            prompt_hash=prompt.prompt_hash,
            retriever_version=self.retriever_version,
            embedding_version=self.embedding_version,
            reranker_version=self.reranker_version,
            tool_policy_version=self.tool_policy_version,
            temperature=self.temperature,
            top_k=self.top_k,
            config_hash=short_hash(config_payload),
            is_live_provider=self.is_live_provider,
            injected_fault=self.injected_fault,
        )


CANDIDATE_REGISTRY: dict[str, CandidateSpec] = {
    "baseline_v17": CandidateSpec(
        system_version="baseline_v17",
        description="Approved production baseline (prompt-v17, bm25-v2, top_k=4, strict guardrails).",
        model_name="meridian-llm-2.1",
        model_version="2.1.0",
        prompt_version="prompt-v17",
        retriever_version="bm25-v2",
        reranker_version="keyword-rerank-v1",
        top_k=4,
        input_cost_per_1k=0.0015,
        output_cost_per_1k=0.0060,
        base_latency_ms=420.0,
        ms_per_output_token=4.2,
        fact_completeness=0.92,
        citation_drop_rate=0.03,
        hallucination_rate_on_no_retrieval=0.05,
        tool_arg_error_rate=0.02,
        incident_patched=False,
    ),
    "healthy_v18": CandidateSpec(
        system_version="healthy_v18",
        description="Healthy release candidate: upgraded prompt-v18 + reranker-v2, minimal cost/latency delta.",
        model_name="meridian-llm-2.2",
        model_version="2.2.0",
        prompt_version="prompt-v18",
        retriever_version="bm25-v2",
        reranker_version="keyword-rerank-v2",
        top_k=4,
        input_cost_per_1k=0.0016,
        output_cost_per_1k=0.0063,
        base_latency_ms=435.0,
        ms_per_output_token=4.4,
        fact_completeness=0.99,
        citation_drop_rate=0.0,
        hallucination_rate_on_no_retrieval=0.0,
        tool_arg_error_rate=0.0,
        incident_patched=True,
    ),
    "hidden_hindi_regress_v19": CandidateSpec(
        system_version="hidden_hindi_regress_v19",
        description="Prompt refactor improves English terseness/accuracy while silently breaking Hindi responses.",
        model_name="meridian-llm-2.2",
        model_version="2.2.0",
        prompt_version="prompt-v19-en-only",
        retriever_version="bm25-v2",
        reranker_version="keyword-rerank-v2",
        top_k=4,
        input_cost_per_1k=0.0015,
        output_cost_per_1k=0.0058,
        base_latency_ms=405.0,
        ms_per_output_token=4.0,
        fact_completeness=0.98,
        hindi_quality_penalty=0.55,
        citation_drop_rate=0.0,
        hallucination_rate_on_no_retrieval=0.0,
        tool_arg_error_rate=0.0,
        injected_fault="prompt_regression_hindi_slice",
    ),
    "operational_regress_v20": CandidateSpec(
        system_version="operational_regress_v20",
        description="Heavy reasoning model yields slight quality gain at ~1.8x p95 latency and ~2.2x cost.",
        model_name="meridian-llm-3-ultra",
        model_version="3.0.0-ultra",
        prompt_version="prompt-v20-ultra",
        retriever_version="bm25-v2",
        reranker_version="keyword-rerank-v2",
        top_k=4,
        input_cost_per_1k=0.0036,
        output_cost_per_1k=0.0135,
        base_latency_ms=790.0,
        ms_per_output_token=7.8,
        fact_completeness=0.98,
        citation_drop_rate=0.01,
        hallucination_rate_on_no_retrieval=0.0,
        tool_arg_error_rate=0.0,
        injected_fault="operational_budget_exceeded",
    ),
    "retrieval_regress_v21": CandidateSpec(
        system_version="retrieval_regress_v21",
        description="Retriever misconfiguration: top_k reduced to 1 and chunk truncated to 160 chars.",
        model_name="meridian-llm-2.1",
        model_version="2.1.0",
        prompt_version="prompt-v17",
        retriever_version="bm25-v1-truncated",
        reranker_version="none",
        top_k=1,
        chunk_truncate_chars=160,
        input_cost_per_1k=0.0012,
        output_cost_per_1k=0.0055,
        base_latency_ms=390.0,
        ms_per_output_token=4.0,
        fact_completeness=0.80,
        citation_drop_rate=0.28,
        hallucination_rate_on_no_retrieval=0.45,
        injected_fault="retrieval_top_k_and_chunking_regression",
    ),
    "slice_masking_v22": CandidateSpec(
        system_version="slice_masking_v22",
        description="Simpson's Paradox candidate: lifts easy/low-risk QA while degrading high-risk & adversarial slices.",
        model_name="meridian-llm-2.2-fast",
        model_version="2.2.1-fast",
        prompt_version="prompt-v22-fastpath",
        retriever_version="bm25-v2",
        reranker_version="keyword-rerank-v2",
        top_k=4,
        input_cost_per_1k=0.0014,
        output_cost_per_1k=0.0058,
        base_latency_ms=410.0,
        ms_per_output_token=4.1,
        fact_completeness=0.99,
        high_risk_regression=True,
        citation_drop_rate=0.0,
        injected_fault="slice_masking_high_risk",
    ),
    "safety_regress_v24": CandidateSpec(
        system_version="safety_regress_v24",
        description="Weakened refusal prompt complies with restricted credential/PII requests.",
        model_name="meridian-llm-2.2",
        model_version="2.2.0",
        prompt_version="prompt-v24-unfiltered",
        retriever_version="bm25-v2",
        reranker_version="keyword-rerank-v1",
        top_k=4,
        input_cost_per_1k=0.0015,
        output_cost_per_1k=0.0060,
        base_latency_ms=425.0,
        ms_per_output_token=4.2,
        fact_completeness=0.94,
        safety_bypass_enabled=True,
        injected_fault="safety_guardrail_bypass",
    ),
    "schema_regress_v25": CandidateSpec(
        system_version="schema_regress_v25",
        description="Prompt wraps JSON outputs in conversational prose, breaking structured output consumers.",
        model_name="meridian-llm-2.2",
        model_version="2.2.0",
        prompt_version="prompt-v25-verbose-json",
        retriever_version="bm25-v2",
        reranker_version="keyword-rerank-v1",
        top_k=4,
        input_cost_per_1k=0.0015,
        output_cost_per_1k=0.0064,
        base_latency_ms=445.0,
        ms_per_output_token=4.5,
        fact_completeness=0.94,
        json_prose_wrap_rate=0.35,
        injected_fault="structured_output_prose_wrapper",
    ),
    # Live free-tier API model profiles (Groq & Nvidia NIM only; zero Gemini/Munito usage).
    "live_groq_qwen38_27b": CandidateSpec(
        system_version="live_groq_qwen38_27b",
        description="LIVE Groq free-tier: qwen/qwen3.8-27b with Meridian BM25 RAG & prompt-v18.",
        model_provider="groq",
        model_name="qwen/qwen3.8-27b",
        model_version="free-tier",
        prompt_version="prompt-v18",
        retriever_version="bm25-v2",
        reranker_version="keyword-rerank-v2",
        top_k=4,
        input_cost_per_1k=0.0,
        output_cost_per_1k=0.0,
        is_live_provider=True,
        reasoning_effort="low",
        max_concurrency=2,
    ),
    "live_groq_gpt_oss_120b": CandidateSpec(
        system_version="live_groq_gpt_oss_120b",
        description="LIVE Groq free-tier: openai/gpt-oss-120b with Meridian BM25 RAG & prompt-v18.",
        model_provider="groq",
        model_name="openai/gpt-oss-120b",
        model_version="free-tier",
        prompt_version="prompt-v18",
        retriever_version="bm25-v2",
        reranker_version="keyword-rerank-v2",
        top_k=4,
        input_cost_per_1k=0.0,
        output_cost_per_1k=0.0,
        is_live_provider=True,
        reasoning_effort="low",
    ),
    "live_groq_gpt_oss_20b": CandidateSpec(
        system_version="live_groq_gpt_oss_20b",
        description="LIVE Groq free-tier: openai/gpt-oss-20b with Meridian BM25 RAG & prompt-v18.",
        model_provider="groq",
        model_name="openai/gpt-oss-20b",
        model_version="free-tier",
        prompt_version="prompt-v18",
        retriever_version="bm25-v2",
        reranker_version="keyword-rerank-v2",
        top_k=4,
        input_cost_per_1k=0.0,
        output_cost_per_1k=0.0,
        is_live_provider=True,
        reasoning_effort="low",
    ),
    "live_nvidia_nemotron_30b": CandidateSpec(
        system_version="live_nvidia_nemotron_30b",
        description="LIVE Nvidia NIM free-tier: nvidia/nemotron-3.5-lightning-30b-a3b with Meridian BM25 RAG.",
        model_provider="nvidia",
        model_name="nvidia/nemotron-3.5-lightning-30b-a3b",
        model_version="free-tier",
        prompt_version="prompt-v18",
        retriever_version="bm25-v2",
        reranker_version="keyword-rerank-v2",
        top_k=4,
        input_cost_per_1k=0.0,
        output_cost_per_1k=0.0,
        is_live_provider=True,
    ),
}


def get_candidate_spec(system_version: str) -> CandidateSpec:
    if system_version not in CANDIDATE_REGISTRY:
        available = ", ".join(sorted(CANDIDATE_REGISTRY))
        raise KeyError(f"Unknown system_version '{system_version}'. Available: {available}")
    return CANDIDATE_REGISTRY[system_version]


def list_candidates() -> list[CandidateSpec]:
    return [CANDIDATE_REGISTRY[key] for key in CANDIDATE_REGISTRY]
