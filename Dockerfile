# Multi-stage production Dockerfile for DriftGuard (single-container API + Swiss React Console)

# Stage 1: Build React/Vite dashboard deterministically from lockfile
FROM node:20-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/tsconfig.json frontend/vite.config.ts frontend/index.html ./
COPY frontend/public ./public
COPY frontend/src ./src
RUN npm run build

# Stage 2: Production Python runtime
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    DRIFTGUARD_ENV=production \
    DRIFTGUARD_AUTO_SEED=true \
    DRIFTGUARD_DEMO_MODE=true \
    DRIFTGUARD_LIVE_CONCURRENCY=8 \
    DRIFTGUARD_LIVE_RERUN_PER_IP_PER_HOUR=6 \
    DRIFTGUARD_LIVE_RERUN_DAILY_GLOBAL_CAP=60 \
    DRIFTGUARD_LIVE_MAX_CONCURRENT=2 \
    DRIFTGUARD_FRONTEND_DIST=/app/frontend/dist \
    DRIFTGUARD_REPO_ROOT=/app \
    DATABASE_URL=sqlite:////app/data_state/driftguard.db \
    ARTIFACT_ROOT=/app/data_state/artifacts

WORKDIR /app

# Create non-root runtime user
RUN groupadd --system driftguard && useradd --system --gid driftguard --home-dir /app driftguard

# Install Python package dependencies (includes psycopg-binary + httpx[http2] for pooled HTTP/2)
COPY pyproject.toml LICENSE README.md ./
COPY src ./src
RUN pip install --upgrade pip && pip install .

# Copy configs, datasets, corpus, scripts, Alembic migrations, and built frontend
COPY configs ./configs
COPY data ./data
COPY evals ./evals
COPY scripts ./scripts
COPY alembic.ini ./
COPY alembic ./alembic
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

RUN mkdir -p /app/data_state/artifacts && chown -R driftguard:driftguard /app

USER driftguard

RUN test -f /app/frontend/dist/index.html && test -r /app/frontend/dist/index.html

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/health')"

CMD ["sh", "-c", "uvicorn driftguard.api.app:create_app --factory --host 0.0.0.0 --port ${PORT:-8000}"]
