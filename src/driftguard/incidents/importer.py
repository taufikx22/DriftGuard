"""Production failure trace importer with automatic PII redaction."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from driftguard.domain import ProductionIncident
from driftguard.security import redact_pii
from driftguard.storage.repositories import DriftGuardRepository


def redact_incident(raw: dict[str, Any]) -> ProductionIncident:
    """Redact PII/secrets from incident input and observed output before persistence."""
    safe_input, in_types = redact_pii(str(raw["input"]))
    safe_output, out_types = redact_pii(str(raw["observed_output"]))
    redacted_types = sorted(set(in_types) | set(out_types))
    payload = dict(raw)
    payload["input"] = safe_input
    payload["observed_output"] = safe_output
    payload["redacted_types"] = redacted_types
    return ProductionIncident.model_validate(payload)


def import_incidents_file(
    path: str | Path,
    repository: DriftGuardRepository | None = None,
) -> list[ProductionIncident]:
    """Load synthetic/redacted production incidents from JSONL and optionally persist."""
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"Incidents file not found: {file_path}")
    incidents: list[ProductionIncident] = []
    for line_no, raw_line in enumerate(file_path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        raw = json.loads(line)
        try:
            inc = redact_incident(raw)
        except Exception as exc:
            raise ValueError(f"{file_path}:{line_no}: invalid incident record: {exc}") from exc
        incidents.append(inc)
        if repository is not None:
            repository.save_incident(inc)
    return incidents
