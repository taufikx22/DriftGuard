"""Loaders for JSONL evaluation datasets and the JSON document corpus."""

from __future__ import annotations

import json
from pathlib import Path

from driftguard.domain import CorpusDocument, EvalCase


def load_dataset(path: str | Path, allow_duplicate_ids: bool = False) -> list[EvalCase]:
    """Load and validate evaluation cases from a JSONL file.

    Raises ValueError on malformed JSON, schema violations, or (unless explicitly
    permitted for contamination diagnostics) duplicate `case_id` values.
    """
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Dataset file not found: {file_path}")

    cases: list[EvalCase] = []
    seen_ids: set[str] = set()
    duplicates: list[str] = []

    with file_path.open("r", encoding="utf-8") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{file_path}:{line_no}: invalid JSON: {exc}") from exc
            try:
                case = EvalCase.model_validate(payload)
            except Exception as exc:
                raise ValueError(f"{file_path}:{line_no}: invalid EvalCase schema: {exc}") from exc
            if case.case_id in seen_ids:
                duplicates.append(case.case_id)
                if not allow_duplicate_ids:
                    raise ValueError(
                        f"{file_path}:{line_no}: duplicate case_id '{case.case_id}' detected"
                    )
            seen_ids.add(case.case_id)
            cases.append(case)

    if not cases:
        raise ValueError(f"Dataset file contains zero valid cases: {file_path}")
    return cases


def load_raw_cases(path: str | Path) -> list[dict[str, object]]:
    """Load raw JSON dicts from JSONL without deduplication or rejection (for diagnostics)."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Dataset file not found: {file_path}")
    rows: list[dict[str, object]] = []
    with file_path.open("r", encoding="utf-8") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            payload = json.loads(line)
            if not isinstance(payload, dict):
                raise ValueError(f"{file_path}:{line_no}: expected JSON object")
            rows.append(payload)
    return rows


def load_corpus(path: str | Path = "data/curated/meridian_corpus.json") -> list[CorpusDocument]:
    """Load the enterprise knowledge base corpus."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Corpus file not found: {file_path}")
    raw = json.loads(file_path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError(f"Corpus must be a JSON array: {file_path}")
    return [CorpusDocument.model_validate(item) for item in raw]


def write_dataset(cases: list[EvalCase], path: str | Path) -> Path:
    """Persist evaluation cases deterministically as UTF-8 JSONL."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    with file_path.open("w", encoding="utf-8") as handle:
        for case in cases:
            handle.write(case.model_dump_json(exclude_none=True) + "\n")
    return file_path
