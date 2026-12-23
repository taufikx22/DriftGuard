"""Versioned evaluation dataset loading, registry, and integrity checks."""

from __future__ import annotations

from driftguard.datasets.loader import load_corpus, load_dataset
from driftguard.datasets.registry import DATASET_REGISTRY, resolve_dataset_path
from driftguard.datasets.versioning import inspect_dataset, validate_dataset_file

__all__ = [
    "DATASET_REGISTRY",
    "inspect_dataset",
    "load_corpus",
    "load_dataset",
    "resolve_dataset_path",
    "validate_dataset_file",
]
