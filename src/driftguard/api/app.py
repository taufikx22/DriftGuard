"""FastAPI application factory wiring storage, telemetry, security headers, and SPA static files."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from driftguard import __version__
from driftguard.api.rate_limit import LiveRerunLimiter
from driftguard.api.routes import metrics_response, router
from driftguard.config import Settings, get_settings, resolve_repo_root
from driftguard.logging import configure_logging
from driftguard.observability import init_telemetry
from driftguard.storage.artifacts import LocalArtifactStore
from driftguard.storage.db import create_db_engine, init_db, make_session_factory
from driftguard.storage.repositories import DriftGuardRepository


def resolve_frontend_dist() -> Path | None:
    """Locate the built frontend dist directory containing index.html."""
    candidates: list[Path] = []
    env_dist = os.getenv("DRIFTGUARD_FRONTEND_DIST", "").strip()
    if env_dist:
        candidates.append(Path(env_dist))
    candidates.append(Path.cwd() / "frontend" / "dist")
    candidates.append(Path("/app/frontend/dist"))
    file_parents = Path(__file__).resolve().parents
    if len(file_parents) > 3:
        candidates.append(file_parents[3] / "frontend" / "dist")
    for candidate in candidates:
        if (candidate / "index.html").is_file():
            return candidate.resolve()
    return None


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or get_settings()
    configure_logging(cfg.log_level, json_format=cfg.env == "production")
    init_telemetry(cfg.otel_service_name, cfg.otel_exporter_otlp_endpoint)

    engine = create_db_engine(cfg.database_url)
    init_db(engine)
    session_factory = make_session_factory(engine)
    repo = DriftGuardRepository(session_factory)
    store = LocalArtifactStore(cfg.artifact_root)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        if cfg.auto_seed:
            import sys

            repo_root = str(resolve_repo_root())
            if repo_root not in sys.path:
                sys.path.insert(0, repo_root)
            from scripts.seed_db import seed_database

            seed_database(settings=cfg, repository=repo, artifact_store=store)
        yield
        engine.dispose()

    app = FastAPI(
        title="DriftGuard API",
        description="Production AI model regression detection and release-gating platform.",
        version=__version__,
        lifespan=lifespan,
    )
    app.state.settings = cfg
    app.state.engine = engine
    app.state.repository = repo
    app.state.artifact_store = store
    app.state.live_limiter = LiveRerunLimiter(
        per_ip_per_hour=cfg.live_rerun_per_ip_per_hour,
        daily_global_cap=cfg.live_rerun_daily_global_cap,
        max_concurrent=cfg.live_max_concurrent,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-API-Key", "Authorization"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next: object) -> Response:
        response: Response = await call_next(request)  # type: ignore[operator]
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__, "env": cfg.env}

    @app.get("/ready")
    def ready() -> JSONResponse:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return JSONResponse({"status": "ready", "database": "ok"})
        except Exception as exc:
            return JSONResponse(
                {"status": "not_ready", "error": str(exc)},
                status_code=503,
            )

    @app.get("/metrics")
    def metrics() -> Response:
        return metrics_response()

    app.include_router(router)

    # Serve pre-built React dashboard from frontend/dist when present (single-container deploy).
    frontend_dist = resolve_frontend_dist()
    if frontend_dist is not None and (frontend_dist / "index.html").is_file():
        assets_dir = frontend_dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str) -> Response:
            if full_path.startswith("api/"):
                return JSONResponse({"detail": "Not found"}, status_code=404)
            candidate = (frontend_dist / full_path).resolve()
            if (
                full_path
                and candidate.is_file()
                and frontend_dist.resolve() in candidate.parents
            ):
                return FileResponse(candidate)
            return FileResponse(frontend_dist / "index.html")
    else:

        @app.get("/")
        def root_status() -> dict[str, object]:
            return {
                "service": "DriftGuard",
                "status": "ok",
                "version": __version__,
                "docs": "/docs",
                "health": "/health",
                "ui_built": False,
            }

    return app
