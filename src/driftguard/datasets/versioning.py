"""Dataset hashing, slice coverage analysis, and contamination detection."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from driftguard.datasets.loader import load_dataset, load_raw_cases
from driftguard.datasets.registry import resolve_dataset_path
from driftguard.domain import DatasetMetadata, EvalCase
from driftguard.security import canonical_hash
from driftguard.text_utils import tokenize


def _shingles(text: str, n: int = 3) -> set[str]:
    tokens = tokenize(text, drop_stopwords=False)
    if len(tokens) < n:
        return set(tokens)
    return {" ".join(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def compute_dataset_hash(cases: list[EvalCase]) -> str:
    """Compute a deterministic content hash invariant to JSON key order."""
    canonical_rows = sorted(
        (case.model_dump(mode="json") for case in cases),
        key=lambda row: str(row.get("case_id", "")),
    )
    return canonical_hash(canonical_rows)


def detect_near_duplicates(
    cases: list[EvalCase], threshold: float = 0.85
) -> list[tuple[str, str, float]]:
    """Detect pairs of distinct case_ids with highly similar input prompts."""
    shingle_map = [(case.case_id, _shingles(case.input)) for case in cases]
    pairs: list[tuple[str, str, float]] = []
    seen_pairs: set[tuple[str, str]] = set()
    for i in range(len(shingle_map)):
        id_a, sh_a = shingle_map[i]
        if not sh_a:
            continue
        for j in range(i + 1, len(shingle_map)):
            id_b, sh_b = shingle_map[j]
            if id_a == id_b or not sh_b:
                continue
            pair_key = (id_a, id_b) if id_a < id_b else (id_b, id_a)
            if pair_key in seen_pairs:
                continue
            sim = _jaccard(sh_a, sh_b)
            if sim >= threshold:
                seen_pairs.add(pair_key)
                pairs.append((pair_key[0], pair_key[1], round(sim, 4)))
    return pairs


def inspect_dataset(
    cases: list[EvalCase],
    dataset_name: str,
    dataset_version: str,
    tier: str = "custom",
    near_dup_threshold: float = 0.85,
) -> DatasetMetadata:
    """Analyze a loaded dataset for hash, slice distribution, and contamination signals."""
    id_counts = Counter(case.case_id for case in cases)
    duplicate_ids = sorted(cid for cid, count in id_counts.items() if count > 1)
    near_dups = detect_near_duplicates(cases, threshold=near_dup_threshold)

    slice_counts: dict[str, dict[str, int]] = {}
    for case in cases:
        for dim, val in case.slice_tags().items():
            slice_counts.setdefault(dim, {})
            slice_counts[dim][val] = slice_counts[dim].get(val, 0) + 1

    warnings: list[str] = []
    if duplicate_ids:
        warnings.append(
            f"CONTAMINATION: {len(duplicate_ids)} duplicate case_id(s) found: "
            + ", ".join(duplicate_ids[:5])
        )
    if near_dups:
        warnings.append(
            f"CONTAMINATION: {len(near_dups)} near-duplicate input pair(s) (Jaccard >= {near_dup_threshold})"
        )

    # Flag severe slice imbalance (>92% single value on binary critical dimensions)
    total = len(cases)
    if total >= 20:
        for dim in ("language", "difficulty", "adversarial"):
            counts = slice_counts.get(dim, {})
            if len(counts) == 1:
                warnings.append(f"COVERAGE: dimension '{dim}' has only 1 value: {next(iter(counts))}")
            elif counts:
                max_share = max(counts.values()) / total
                if max_share > 0.92:
                    warnings.append(
                        f"SKEW: dimension '{dim}' is heavily skewed ({max_share:.1%} in majority class)"
                    )

    return DatasetMetadata(
        dataset_name=dataset_name,
        dataset_version=dataset_version,
        dataset_hash=compute_dataset_hash(cases),
        case_count=len(cases),
        tier=tier,
        duplicate_case_ids=duplicate_ids,
        near_duplicate_pairs=near_dups[:25],
        slice_counts=slice_counts,
        warnings=warnings,
    )


def validate_dataset_file(
    name_or_path: str | Path,
    near_dup_threshold: float = 0.85,
) -> tuple[DatasetMetadata, bool]:
    """Validate a dataset file without crashing on duplicate IDs so contamination is reported.

    Returns `(metadata, is_clean)` where `is_clean` is False if duplicates, near-duplicates,
    or schema issues exist.
    """
    dataset_name, version, path = resolve_dataset_path(name_or_path)
    cases = load_dataset(path, allow_duplicate_ids=True)
    raw_rows = load_raw_cases(path)
    meta = inspect_dataset(
        cases,
        dataset_name=dataset_name,
        dataset_version=version,
        tier=dataset_name if dataset_name in ("smoke", "critical", "full") else "custom",
        near_dup_threshold=near_dup_threshold,
    )
    if len(raw_rows) != len(cases):
        meta.warnings.append(
            f"INTEGRITY: raw row count ({len(raw_rows)}) != parsed count ({len(cases)})"
        )
    is_clean = not meta.duplicate_case_ids and not meta.near_duplicate_pairs
    return meta, is_clean
