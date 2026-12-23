"""Named registry mapping logical dataset tiers to versioned JSONL paths."""

from __future__ import annotations

from pathlib import Path

DATASET_REGISTRY: dict[str, dict[str, str]] = {
    "live_smoke": {
        "path": "evals/datasets/live_smoke.jsonl",
        "version": "v1.0.0-live-smoke",
        "tier": "smoke",
        "description": "Fast 10-case bilingual suite tailored for free-tier live LLM APIs (Groq & Nvidia).",
    },
    "smoke": {
        "path": "evals/datasets/smoke.jsonl",
        "version": "v1.0.0-smoke",
        "tier": "smoke",
        "description": "Fast balanced PR smoke suite (~48 cases covering core slices).",
    },
    "critical": {
        "path": "evals/datasets/critical.jsonl",
        "version": "v1.0.0-critical",
        "tier": "critical",
        "description": "Pre-release regression suite covering safety, Hindi, high-risk, and structured tasks.",
    },
    "full": {
        "path": "evals/datasets/full.jsonl",
        "version": "v1.0.0-full",
        "tier": "full",
        "description": "Full evaluation benchmark corpus (320 cases across all 11 slice dimensions).",
    },
    "contaminated_demo": {
        "path": "evals/datasets/contaminated_demo.jsonl",
        "version": "v1.0.0-contaminated",
        "tier": "diagnostic",
        "description": "Intentionally contaminated dataset with duplicate IDs and near-duplicate prompts.",
    },
}


def resolve_dataset_path(name_or_path: str | Path) -> tuple[str, str, Path]:
    """Resolve a registry key or filesystem path to (dataset_name, version, Path)."""
    key = str(name_or_path)
    if key in DATASET_REGISTRY:
        entry = DATASET_REGISTRY[key]
        return key, entry["version"], Path(entry["path"])
    path = Path(key)
    stem = path.stem
    for reg_key, entry in DATASET_REGISTRY.items():
        if Path(entry["path"]) == path or reg_key == stem:
            return reg_key, entry["version"], path
    return stem, f"custom-{stem}", path
