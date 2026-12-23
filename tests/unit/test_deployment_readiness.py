"""Unit tests for deployment helpers: DB URL normalization and idempotent seeding."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from driftguard.api.app import create_app
from driftguard.config import Settings, resolve_repo_root
from driftguard.storage.artifacts import LocalArtifactStore
from driftguard.storage.db import (
    create_db_engine,
    init_db,
    make_session_factory,
    normalize_database_url,
)
from driftguard.storage.repositories import DriftGuardRepository


def test_normalize_database_url_for_render_postgres() -> None:
    assert (
        normalize_database_url("postgres://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert (
        normalize_database_url("postgresql+psycopg://user:pass@host:5432/db")
        == "postgresql+psycopg://user:pass@host:5432/db"
    )
    assert normalize_database_url("sqlite:///./local.db") == "sqlite:///./local.db"


def test_seed_database_is_idempotent_and_loads_live_snapshot(tmp_path: Path) -> None:
    import sys

    root = str(Path(__file__).resolve().parents[2])
    if root not in sys.path:
        sys.path.insert(0, root)
    from scripts.seed_db import seed_database

    db_url = f"sqlite:///{tmp_path / 'seed_test.db'}"
    cfg = Settings(
        DRIFTGUARD_ENV="local",
        DATABASE_URL=db_url,
        ARTIFACT_ROOT=tmp_path / "artifacts",
    )
    engine = create_db_engine(db_url)
    init_db(engine)
    repo = DriftGuardRepository(make_session_factory(engine))
    store = LocalArtifactStore(cfg.artifact_root)

    # First seed populates live snapshot + 8 offline REF comparisons + incidents
    seed_database(settings=cfg, repository=repo, artifact_store=store, dataset="smoke")
    runs_first = repo.count_runs()
    decs_first = len(repo.list_decisions(limit=100))
    incs_first = len(repo.list_incidents())
    assert runs_first >= 5
    assert decs_first == 10  # 2 verified live + 8 offline fault suite
    assert incs_first == 4

    # Frozen live baseline is immediately discoverable for warm ~2.5s reruns
    seeded_base = repo.get_run("run_20261223_080945_76c0a1", include_cases=False)
    assert seeded_base is not None
    live_base = repo.find_latest_completed_run(
        system_version="live_groq_qwen38_27b",
        dataset_version=seeded_base.dataset_meta.dataset_version,
        dataset_hash=seeded_base.dataset_meta.dataset_hash,
        config_hash=seeded_base.system_manifest.config_hash,
        model_name=seeded_base.system_manifest.model_name,
        prompt_hash=seeded_base.system_manifest.prompt_hash,
        retriever_version=seeded_base.system_manifest.retriever_version,
        top_k=seeded_base.system_manifest.top_k,
    )
    assert live_base is not None
    assert live_base.run_id == "run_20261223_080945_76c0a1"
    assert live_base.error_count == 0
    assert live_base.timeout_count == 0

    # Second seed must be a complete no-op
    seed_database(settings=cfg, repository=repo, artifact_store=store, dataset="smoke")
    assert repo.count_runs() == runs_first
    assert len(repo.list_decisions(limit=100)) == decs_first
    assert len(repo.list_incidents()) == incs_first


def test_create_app_serves_spa_from_env_frontend_dist(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text(
        "<!doctype html><html><title>DriftGuard Env SPA</title></html>",
        encoding="utf-8",
    )
    (assets_dir / "app.js").write_text("console.log('ok');", encoding="utf-8")

    monkeypatch.setenv("DRIFTGUARD_FRONTEND_DIST", str(dist_dir))
    cfg = Settings(
        DRIFTGUARD_ENV="production",
        DATABASE_URL=f"sqlite:///{tmp_path / 'spa_env.db'}",
        ARTIFACT_ROOT=tmp_path / "artifacts",
        DRIFTGUARD_DEMO_MODE=True,
    )
    client = TestClient(create_app(cfg))
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "DriftGuard Env SPA" in resp.text
    asset_resp = client.get("/assets/app.js")
    assert asset_resp.status_code == 200
    assert "console.log('ok');" in asset_resp.text


def test_resolve_repo_root_prefers_env(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "configs").mkdir()
    monkeypatch.setenv("DRIFTGUARD_REPO_ROOT", str(tmp_path))
    assert resolve_repo_root() == tmp_path.resolve()
