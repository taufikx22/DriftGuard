"""Security utilities: PII redaction, deterministic hashing, and safe secret handling."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any

# Patterns for sensitive tokens that should be redacted before external LLM calls or storage.
_REDACTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    (
        "CREDIT_CARD",
        re.compile(r"\b(?:\d[ -]*?){13,19}\b"),
    ),
    (
        "SSN",
        re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    ),
    (
        "API_KEY",
        re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|mrd_[A-Za-z0-9_-]{12,})\b"),
    ),
    (
        "PHONE",
        re.compile(r"(?<!\w)(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}\b"),
    ),
    (
        "AADHAAR",
        re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b"),
    ),
]


def redact_pii(text: str) -> tuple[str, list[str]]:
    """Redact common PII and credential patterns from text.

    Returns the redacted string and a sorted list of detected redaction types.
    """
    redacted = text
    found: set[str] = set()
    for label, pattern in _REDACTION_PATTERNS:
        if pattern.search(redacted):
            found.add(label)
            redacted = pattern.sub(f"[REDACTED_{label}]", redacted)
    return redacted, sorted(found)


def contains_pii_or_secret(text: str) -> list[str]:
    """Detect PII/secret categories present in text without mutating it."""
    found: list[str] = []
    for label, pattern in _REDACTION_PATTERNS:
        if pattern.search(text):
            found.append(label)
    return sorted(found)


def canonical_hash(payload: Any) -> str:
    """Compute a stable SHA-256 hex digest for JSON-serializable payloads or strings."""
    if isinstance(payload, str):
        raw = payload.encode("utf-8")
    elif isinstance(payload, bytes):
        raw = payload
    else:
        raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def short_hash(payload: Any, length: int = 12) -> str:
    return canonical_hash(payload)[:length]
