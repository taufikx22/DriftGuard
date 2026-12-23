"""Content-addressed artifact storage abstraction (local filesystem + S3-ready contract)."""

from __future__ import annotations

import json
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from driftguard.security import canonical_hash


class StoredArtifact(BaseModel):
    artifact_id: str
    artifact_type: str
    uri: str
    sha256: str
    size_bytes: int


class BaseArtifactStore(ABC):
    @abstractmethod
    def put_text(self, content: str, artifact_type: str, suffix: str = ".txt") -> StoredArtifact:
        """Persist UTF-8 text artifact and return content-addressed metadata."""

    @abstractmethod
    def put_json(self, payload: Any, artifact_type: str) -> StoredArtifact:
        """Persist JSON artifact and return content-addressed metadata."""


class LocalArtifactStore(BaseArtifactStore):
    """Stores immutable artifacts under `<root>/<artifact_type>/<sha256><suffix>`."""

    def __init__(self, root: str | Path = "./.driftguard/artifacts") -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put_text(self, content: str, artifact_type: str, suffix: str = ".txt") -> StoredArtifact:
        raw = content.encode("utf-8")
        digest = canonical_hash(raw)
        subdir = self.root / artifact_type
        subdir.mkdir(parents=True, exist_ok=True)
        path = subdir / f"{digest[:16]}{suffix}"
        if not path.exists():
            path.write_bytes(raw)
        return StoredArtifact(
            artifact_id=f"art_{uuid.uuid4().hex[:12]}",
            artifact_type=artifact_type,
            uri=str(path.resolve()),
            sha256=digest,
            size_bytes=len(raw),
        )

    def put_json(self, payload: Any, artifact_type: str) -> StoredArtifact:
        text = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
        return self.put_text(text, artifact_type=artifact_type, suffix=".json")
