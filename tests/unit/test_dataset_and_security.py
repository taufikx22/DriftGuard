"""Unit tests for dataset loading, contamination checks, hashing, and PII redaction."""

from __future__ import annotations

import pytest

from driftguard.datasets.loader import load_dataset
from driftguard.datasets.versioning import validate_dataset_file
from driftguard.security import canonical_hash, redact_pii


def test_full_dataset_is_clean_and_balanced() -> None:
    meta, is_clean = validate_dataset_file("full")
    assert is_clean is True
    assert meta.case_count >= 300
    assert not meta.duplicate_case_ids
    assert not meta.near_duplicate_pairs
    assert meta.slice_counts["language"]["hi"] >= 40
    assert meta.slice_counts["language"]["en"] >= 100


def test_contaminated_dataset_fails_validation_and_loader() -> None:
    meta, is_clean = validate_dataset_file("contaminated_demo")
    assert is_clean is False
    assert len(meta.duplicate_case_ids) >= 2
    assert len(meta.near_duplicate_pairs) >= 1
    with pytest.raises(ValueError, match="duplicate case_id"):
        load_dataset("evals/datasets/contaminated_demo.jsonl", allow_duplicate_ids=False)


def test_pii_redaction_and_canonical_hash() -> None:
    raw = "Email alice@acme.org SSN 123-45-6789 key sk-live-1234567890abcdef"
    redacted, cats = redact_pii(raw)
    assert "alice@acme.org" not in redacted
    assert "123-45-6789" not in redacted
    assert "sk-live-" not in redacted
    assert {"EMAIL", "SSN", "API_KEY"}.issubset(set(cats))

    assert canonical_hash({"b": 2, "a": 1}) == canonical_hash({"a": 1, "b": 2})
