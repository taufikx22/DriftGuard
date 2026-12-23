# Deployment Guide

DriftGuard ships as a **single multi-stage Docker container** bundling the FastAPI API and the compiled Swiss Editorial React/Vite console — zero CORS setup required on Render, Railway, Fly.io, or Cloud Run.

## 1. One-Click Render Blueprint Deployment (Recommended)

1. Review your changes locally (`git status`), commit, and push to GitHub.
2. In the Render Dashboard, choose **New → Blueprint** and select your `DriftGuard` repository.
3. Render reads [`render.yaml`](../render.yaml) and provisions:
   - Managed PostgreSQL database (`driftguard-db`)
   - Docker web service (`driftguard`, `healthCheckPath: /health`, auto-linked `DATABASE_URL`)
   - Generated `DRIFTGUARD_API_KEY` (write-locks admin incident endpoints while keeping `live_smoke` reruns publicly rate-limited)
4. When prompted in the Render environment setup, paste your **secret API keys** (`sync: false` in `render.yaml`, never committed to git):
   - `GROQ_API_KEY` — enables fast live Groq evaluations (`~2.5s` warm rerun)
   - `NVIDIA_API_KEY` — enables live NVIDIA NIM evaluations (`~75s` cold)
5. Production defaults pre-configured in `render.yaml`:
   - `DRIFTGUARD_ENV=production`
   - `DRIFTGUARD_AUTO_SEED=true` *(idempotently seeds [`data/curated/live_reference_snapshot.json`](../data/curated/live_reference_snapshot.json) + 7/7 offline fault suite + sample incidents on first boot!)*
   - `DRIFTGUARD_DEMO_MODE=true`
   - `DRIFTGUARD_LIVE_CONCURRENCY=8`
   - `DRIFTGUARD_LIVE_RERUN_PER_IP_PER_HOUR=6`
   - `DRIFTGUARD_LIVE_RERUN_DAILY_GLOBAL_CAP=60`
   - `DRIFTGUARD_LIVE_MAX_CONCURRENT=2`
   - `DATABASE_URL` automatically normalizes Render's `postgres://` or `postgresql://` URLs to `postgresql+psycopg://` via `normalize_database_url()` with `pool_pre_ping=True`.

### Post-Deploy Verification Checklist

After Render reports **Live**, verify these 4 URLs on `https://<your-render-url>`:

1. `GET /health` → `200 OK` (`{"status":"ok", ...}`)
2. `GET /ready` → `200 OK` (`{"status":"ready","database":"ok"}`)
3. `GET /api/v1/capabilities` → `200 OK` showing `live_providers_configured: ["groq", "nvidia"]` (zero key values or prefixes)
4. Open `/` in a browser:
   - First-visit Reviewer Brief modal appears
   - Dismissing opens directly onto **`live_groq_qwen38_27b → live_groq_gpt_oss_120b`** (`LIVE API`)
   - Left CI rail shows **`LIVE LLM RUNS`** expanded and **`OFFLINE FAULT SUITE (REF)`** collapsed
   - Clicking **`Re-run Evaluation`** displays the Execution Trace Strip and completes in **`~2.5s`** with **`LIVE API VERIFIED`**, **`Baseline frozen (reused) · Candidate live`**, and **`Live Run Variance`**

*(Note: on Render's free PostgreSQL tier, cold starts after spin-down take ~20–40s on the first request; subsequent boot-time seeding is a fast no-op because `scripts/seed_db.py` is fully idempotent.)*

---

## 2. Local Full Stack (Docker Compose: PostgreSQL 16 + API/UI + Prometheus + Grafana)

```bash
cp .env.example .env
# Optional: add GROQ_API_KEY and NVIDIA_API_KEY to .env for live reruns
docker compose up --build -d
```

- **DriftGuard UI & API:** http://localhost:8000 (`/docs` for OpenAPI, `/metrics` for Prometheus)
- **Prometheus:** http://localhost:9090
- **Grafana (5 pre-provisioned dashboards):** http://localhost:3000 (`admin` / `driftguard`)

`api` waits on Postgres with `condition: service_healthy` and runs idempotent seeding automatically on boot.

---

## 3. Security Hygiene Checklist

- Never commit `.env`, `.driftguard/`, or real customer traces (`.gitignore` and `.dockerignore` exclude all three).
- Never expose `GROQ_API_KEY`, `NVIDIA_API_KEY`, or `DRIFTGUARD_API_KEY` to `frontend/`.
- Restrict `DRIFTGUARD_CORS_ORIGINS` to your exact deployed domain once assigned.
- Public live reruns stay protected by per-IP hourly (`6`), daily global (`60`), and concurrency (`2`) caps returning HTTP `429` with `Retry-After`.
